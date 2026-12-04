"""HTTP API for the orchestrator."""

import asyncio
import secrets
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from agent_delegator import result
from agent_delegator.runners import RUNNERS
from agent_delegator.server import workspace
from agent_delegator.server.scheduler import Scheduler
from agent_delegator.server.task_store import TaskStore, now

MAX_WAIT_SECONDS = 300
DeliveryState = Literal["none", "pending", "delivered", "held", "unavailable"]


class Origin(BaseModel):
    harness: str | None = None
    sessionId: str | None = None
    host: str | None = None


class TaskRequest(BaseModel):
    runtime: str
    instruction: str
    cwd: str
    model: str | None = None
    effort: str | None = Field(default=None, min_length=1)
    isolation: Literal["worktree", "none"] | None = None
    permissions: Literal["read-only", "workspace-write", "full"] = "workspace-write"
    returnMode: Literal["wait", "notify"] = "notify"
    origin: Origin = Origin()


class MessageRequest(BaseModel):
    text: str
    returnMode: Literal["wait", "notify"] | None = None


class DeliveryUpdate(BaseModel):
    state: DeliveryState
    turn: int | None = None
    detail: str | None = None
    attempts: int | None = None
    retryAt: float | None = None
    expect: list[DeliveryState] | None = None


def create_app(home: Path, token: str) -> FastAPI:
    """Build the orchestrator app.

    Args:
        home (Path): State directory for the database, logs, and worktrees.
        token (str): Bearer token every API call must present.

    Returns:
        (FastAPI): The application.
    """
    store = TaskStore(home / "tasks.db")
    scheduler = Scheduler(store, home)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        scheduler.recover()
        yield

    def authorize(authorization: str = Header(default="")) -> None:
        if not secrets.compare_digest(authorization, f"Bearer {token}"):
            raise HTTPException(401, "missing or wrong bearer token")

    def find(task_id: str) -> dict:
        try:
            return store.get(task_id)
        except KeyError:
            raise HTTPException(404, f"no task {task_id}") from None

    app = FastAPI(title="agent-delegator", lifespan=lifespan)
    api = APIRouter(dependencies=[Depends(authorize)])

    @app.exception_handler(workspace.WorkspaceError)
    async def workspace_error(request: Request, exc: workspace.WorkspaceError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.get("/health")
    async def health() -> dict:
        return {"ok": True}

    @api.get("/runtimes")
    async def runtimes() -> list[dict]:
        return [
            {
                "runtime": name,
                "installed": shutil.which(name) is not None,
                "permissions": list(runner.PERMISSIONS),
                "osSandboxed": sorted(runner.OS_SANDBOXED),
            }
            for name, runner in RUNNERS.items()
        ]

    @api.post("/tasks")
    async def create_task(request: TaskRequest) -> dict:
        if request.runtime not in RUNNERS:
            raise HTTPException(422, f"unknown runtime {request.runtime!r}; known: {', '.join(RUNNERS)}")
        if request.runtime == "claude" and request.effort and request.effort not in RUNNERS["claude"].EFFORTS:
            raise HTTPException(
                422, f"claude --effort must be one of: {', '.join(RUNNERS['claude'].EFFORTS)}"
            )
        if request.runtime == "opencode" and request.effort and (not request.model or "#" in request.model):
            raise HTTPException(
                422, "opencode sets effort as a model variant; pass --model provider/model without a #variant"
            )
        task_id = f"task-{uuid.uuid4().hex[:8]}"
        prepared = await asyncio.to_thread(
            workspace.prepare, Path(request.cwd), task_id, request.isolation, home / "worktrees"
        )
        task = store.put(
            {
                "taskId": task_id,
                "runtime": request.runtime,
                "model": request.model,
                "effort": request.effort,
                "instruction": request.instruction,
                "permissions": request.permissions,
                "returnMode": request.returnMode,
                "origin": request.origin.model_dump(),
                "workspace": prepared,
                "status": "running",
                "turn": 1,
                "childSessionId": None,
                "progress": None,
                **result.EMPTY_RESULT,
                "artifacts": {},
                "error": None,
                "canResume": False,
                "delivery": {"state": "none"},
                "logPath": str(home / "tasks" / task_id / "output.log"),
                "createdAt": now(),
            }
        )
        scheduler.start(task_id, result.build_prompt(request.instruction, request.origin.harness))
        return task

    @api.get("/tasks")
    async def list_tasks(delivery: Annotated[list[DeliveryState] | None, Query()] = None, limit: int = 50) -> list[dict]:
        tasks = [task for task in store.list() if not delivery or task["delivery"]["state"] in delivery]
        return tasks[:limit]

    @api.get("/tasks/{task_id}")
    async def get_task(task_id: str, wait: float = 0) -> dict:
        """Return a task, first waiting up to `wait` seconds for its running turn to end."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + min(wait, MAX_WAIT_SECONDS)
        while (task := find(task_id))["status"] == "running" and loop.time() < deadline:
            await asyncio.sleep(0.5)
        return task

    @api.post("/tasks/{task_id}/messages")
    async def send_message(task_id: str, request: MessageRequest) -> dict:
        task = find(task_id)
        if task["status"] == "running":
            raise HTTPException(409, f"{task_id} is still running; wait for it or cancel it first")
        if not task["childSessionId"]:
            raise HTTPException(409, f"{task_id} has no child session to continue")
        task = store.update(
            task_id,
            status="running",
            turn=task["turn"] + 1,
            returnMode=request.returnMode or task["returnMode"],
            progress=None,
            error=None,
            delivery={"state": "none"},
            **result.EMPTY_RESULT,
        )
        scheduler.start(task_id, result.build_followup(request.text))
        return task

    @api.post("/tasks/{task_id}/cancel")
    async def cancel_task(task_id: str) -> dict:
        find(task_id)
        try:
            scheduler.cancel(task_id)
        except KeyError:
            raise HTTPException(409, f"{task_id} has no running turn") from None
        return find(task_id)

    @api.post("/tasks/{task_id}/delivery")
    async def update_delivery(task_id: str, update: DeliveryUpdate) -> dict:
        """Record a delivery attempt; `expect` makes it a compare-and-set on the current state."""
        task = find(task_id)
        if update.turn is not None and update.turn != task["turn"]:
            raise HTTPException(409, f"{task_id} has already moved on from turn {update.turn}")
        delivery = task["delivery"]
        if update.expect and delivery["state"] not in update.expect:
            raise HTTPException(409, f"delivery is {delivery['state']}, not {' or '.join(update.expect)}")
        changes = update.model_dump(exclude={"expect", "turn"}, exclude_unset=True)
        return store.update(task_id, delivery=delivery | changes | {"updatedAt": now()})

    app.include_router(api)
    return app
