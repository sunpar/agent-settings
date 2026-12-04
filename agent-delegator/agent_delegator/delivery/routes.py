"""Who delegated a task and how to reach them.

A route holds everything needed to push a message into the origin session, including secrets such as
Claude's inbox token. Routes live only on the origin machine; the orchestrator sees just the harness and
session id.
"""

import fcntl
import json
import socket
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TextIO

from agent_delegator import paths

# Checked in order; agentctl's children never inherit these, so only one is normally set.
SESSION_VARS = (
    ("muse", "MUSE_SESSION_ID"),
    ("codex", "CODEX_THREAD_ID"),
    ("opencode", "OPENCODE_SESSION_ID"),
    ("claude", "CLAUDE_CODE_SESSION_ID"),
)


class Unavailable(Exception):
    """The origin session can no longer receive messages, so retrying will not help."""


def origin_from_env(env: dict) -> dict:
    """Identify the harness and session that is running agentctl."""
    harness, session_id = next(((name, env[var]) for name, var in SESSION_VARS if env.get(var)), (None, None))
    return {"harness": harness, "sessionId": session_id, "host": socket.gethostname()}


def route_for(origin: dict, env: dict, claude_method: str | None = None) -> dict:
    """Choose how a result gets back to the origin session.

    Args:
        origin (dict): What origin_from_env() returned.
        env (dict): The caller's environment, read for Claude's inbox socket and token.
        claude_method (str | None): Force "socket" or "hook" for Claude; None prefers the socket.

    Returns:
        (dict): method plus whatever that method needs.
    """
    match origin["harness"]:
        case "claude":
            socket_path = env.get("CLAUDE_CODE_MESSAGING_SOCKET")
            return {
                "method": claude_method or ("socket" if socket_path else "hook"),
                "sessionId": origin["sessionId"],
                "socket": socket_path,
                "token": env.get("CLAUDE_CODE_MESSAGING_TOKEN"),
            }
        case "codex":
            return {"method": "codex-queue", "sessionId": origin["sessionId"]}
        case "opencode":
            return {"method": "opencode-inbox", "sessionId": origin["sessionId"]}
    return {"method": "none"}


def _route_path(task_id: str) -> Path:
    return paths.HOME / "routes" / f"{task_id}.json"


@contextmanager
def delivery_lock(
    task_id: str, *, waiting: bool = False, timeout: float = 0
) -> Iterator[tuple[TextIO, bool]]:
    """Open the append-only receipts and report whether the lock was acquired in time."""
    paths.ensure_home()
    path = _route_path(task_id).with_suffix(".waited")
    path.parent.mkdir(mode=0o700, exist_ok=True)
    path.touch(mode=0o600)
    deadline = time.monotonic() + timeout
    operation = (fcntl.LOCK_SH if waiting else fcntl.LOCK_EX) | fcntl.LOCK_NB
    with path.open("a+") as receipt:
        while True:
            try:
                fcntl.flock(receipt, operation)
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    yield receipt, False
                    return
                time.sleep(min(remaining, 0.05))
            else:
                yield receipt, True
                return


def save(task_id: str, route: dict) -> None:
    """Write a task's route where only this user can read it."""
    paths.ensure_home()
    path = _route_path(task_id)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    path.touch(mode=0o600)
    path.write_text(json.dumps(route))


def load(task_id: str) -> dict | None:
    """Return a task's route, or None if this machine did not delegate it."""
    path = _route_path(task_id)
    return json.loads(path.read_text()) if path.exists() else None


def message(task: dict) -> str:
    """Format the notification that tells the delegating session its task finished."""
    task_id = task["taskId"]
    lines = [
        (
            f"[agentctl] Delegated task {task_id} ({task['runtime']}) finished: "
            f"status {task['status']}, outcome {task['outcome'] or 'unknown'}."
        )
    ]
    if task["summary"]:
        lines.append(f"Summary: {task['summary']}")
    if task["error"]:
        lines.append(f"Error: {task['error']}")
    if branch := task["artifacts"].get("branch"):
        artifacts = task["artifacts"]
        stat = artifacts["diffstat"].splitlines()[-1].strip() if artifacts["diffstat"] else "no changes"
        lines.append(
            f"Changes: branch {branch} ({stat}); review with `git diff {artifacts['base'][:12]} {branch}`."
        )
    if task["needsAction"] and task["nextSteps"]:
        lines.append(f"Needs action: {task['nextSteps']}")
    lines.append(
        f"Full result: `agentctl result {task_id}`. Continue the same child session: "
        f"`agentctl send {task_id} --prompt-file <file>`."
    )
    return "\n".join(lines)
