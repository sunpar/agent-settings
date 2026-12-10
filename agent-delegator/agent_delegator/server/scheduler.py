"""Run delegated turns as child processes and record what they report."""

import asyncio
import json
import os
import signal
import subprocess
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_delegator import result
from agent_delegator.runners import RUNNERS
from agent_delegator.server import workspace
from agent_delegator.server.task_store import TaskStore

# Identity of whichever session started the orchestrator. A child that inherited these would present
# itself as that session, both to the harness and to agentctl if it delegates further.
PARENT_SESSION_VARS = frozenset(
    {
        "CLAUDECODE",
        "CLAUDE_CODE_SESSION_ID",
        "CLAUDE_CODE_CHILD_SESSION",
        "CLAUDE_CODE_ENTRYPOINT",
        "CLAUDE_CODE_SESSION_ATTENDED",
        "CLAUDE_CODE_HOST_SESSION_ID",
        "CLAUDE_CODE_MESSAGING_SOCKET",
        "CLAUDE_CODE_MESSAGING_TOKEN",
        "CLAUDE_CODE_TERMINAL_MCP_TOOLS",
        "CLAUDE_PROJECT_DIR",
        "CLAUDE_PLUGIN_DATA",
        "CLAUDE_PLUGIN_ROOT",
        "CLAUDE_PID",
        "CODEX_THREAD_ID",
        "CODEX_COMPANION_SESSION_ID",
        "CODEX_COMPANION_TRANSCRIPT_PATH",
        "OPENCODE_SESSION_ID",
        "MUSE_SESSION_ID",
        "MUSE_THREAD_ID",
        "MUSE_TOOL_USE_ID",
        "MUSE_PARENT_SESSION_ID",
        "MUSE_CURRENT_SESSION_LOG",
        "TBH_SESSION_MESSAGE_SOCKET",
    }
)
KILL_GRACE_SECONDS = 10


class Scheduler:
    """Starts, tracks, and cancels child turns, writing every outcome to the task store.

    Attributes:
        store (TaskStore): Where task state lives.
        home (Path): Orchestrator state directory; per-task logs go under tasks/.
        procs (dict[str, asyncio.subprocess.Process]): Running child processes by task id.
    """

    def __init__(self, store: TaskStore, home: Path):
        """Create a scheduler.

        Args:
            store (TaskStore): Where task state lives.
            home (Path): Orchestrator state directory.
        """
        self.store = store
        self.home = home
        self.procs: dict[str, asyncio.subprocess.Process] = {}
        self._runs: set[asyncio.Task] = set()

    def recover(self) -> None:
        """Fail turns that were still running when the orchestrator last stopped."""
        for task in self.store.list():
            if task["status"] == "running":
                self.close(task["taskId"], "failed", "the orchestrator stopped while this turn was running")

    def start(self, task_id: str, prompt: str) -> None:
        """Run one turn of a task in the background."""
        run = asyncio.create_task(self.run(task_id, prompt))
        self._runs.add(run)
        run.add_done_callback(self._runs.discard)

    def cancel(self, task_id: str) -> None:
        """Mark a running turn cancelled and stop its process group, raising KeyError if none is running."""
        pid = self.procs[task_id].pid
        self.store.update(task_id, status="cancelled")
        os.killpg(pid, signal.SIGTERM)
        asyncio.get_running_loop().call_later(KILL_GRACE_SECONDS, self._kill_if_running, task_id, pid)

    def _kill_if_running(self, task_id: str, pid: int) -> None:
        if (proc := self.procs.get(task_id)) and proc.pid == pid:
            os.killpg(pid, signal.SIGKILL)

    async def run(self, task_id: str, prompt: str) -> None:
        """Execute a turn and record its result; any failure is recorded on the task."""
        try:
            text, error, returncode = await self.execute(task_id, prompt)
            await self.finish(task_id, text, error, returncode)
        except Exception as exc:  # noqa: BLE001 -- background turn: there is no caller to raise to, so the task carries it.
            self.close(task_id, "failed", f"{type(exc).__name__}: {exc}")

    async def execute(self, task_id: str, prompt: str) -> tuple[str | None, str | None, int]:
        """Run the child process for one turn, streaming progress into the store.

        Args:
            task_id (str): Task to run.
            prompt (str): The turn's prompt.

        Returns:
            (str | None): The child's final message, if it produced one.
            (str | None): The child's reported error, if any.
            (int): The child's exit code.
        """
        task = self.store.get(task_id)
        runner = RUNNERS[task["runtime"]]
        task_dir = self.home / "tasks" / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        cwd = task["workspace"]["cwd"]
        # OpenCode resolves its project from $PWD, not the process cwd, so the inherited value must not survive.
        env = {key: value for key, value in os.environ.items() if key not in PARENT_SESSION_VARS} | {
            "PWD": cwd
        }
        text = error = None
        scratch = (
            TemporaryDirectory(dir=task_dir.resolve()) if task["runtime"] == "muse" else nullcontext(task_dir)
        )
        with scratch as runner_dir, (task_dir / "output.log").open("ab") as log:
            argv = runner.command(
                prompt,
                model=task["model"],
                # Tasks stored before agentctl had --effort carry no effort key; they ran at the default.
                effort=task.get("effort"),
                permissions=task["permissions"],
                session_id=task["childSessionId"],
                task_dir=Path(runner_dir),
            )
            proc = await asyncio.create_subprocess_exec(
                *argv,
                cwd=cwd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=log,
                start_new_session=True,
                limit=1 << 24,
            )
            self.procs[task_id] = proc
            try:
                async for line in proc.stdout:
                    log.write(line)
                    found = parse_line(runner, line)
                    text = found.get("text", text)
                    error = found.get("error", error)
                    changes = {
                        field: found[key]
                        for key, field in (("session_id", "childSessionId"), ("progress", "progress"))
                        if found.get(key) and found[key] != task[field]
                    }
                    if changes:
                        task = self.store.update(task_id, **changes)
                returncode = await proc.wait()
            finally:
                del self.procs[task_id]
        return text, error, returncode

    async def finish(self, task_id: str, text: str | None, error: str | None, returncode: int) -> None:
        """Record the child's result and changes, then close the turn."""
        if text is not None:
            self.store.update(task_id, **result.parse(text))
        task = self.store.get(task_id)
        artifacts = await asyncio.to_thread(workspace.collect, task["workspace"], task_id, task["summary"])
        self.store.update(task_id, artifacts=artifacts)
        if task["status"] == "cancelled":
            self.close(task_id, "cancelled", None)
        elif returncode == 0 and error is None and text is not None:
            self.close(task_id, "completed", None)
        else:
            detail = error or f"{task['runtime']} exited with code {returncode} without a final message"
            self.close(task_id, "failed", f"{detail} (log: {task['logPath']})")

    def close(self, task_id: str, status: str, error: str | None) -> None:
        """Set a turn's final status and queue its result for delivery when the caller asked to be notified."""
        task = self.store.get(task_id)
        notify = task["returnMode"] == "notify" and status != "cancelled"
        self.store.update(
            task_id,
            status=status,
            error=error,
            canResume=task["childSessionId"] is not None,
            delivery={"state": "pending" if notify else "none", "turn": task["turn"], "attempts": 0},
        )


def parse_line(runner, line: bytes) -> dict:
    """Parse one line of child output with the runner's event parser, ignoring non-JSON lines."""
    try:
        event = json.loads(line)
    except ValueError:
        return {}
    return runner.parse_event(event) if isinstance(event, dict) else {}
