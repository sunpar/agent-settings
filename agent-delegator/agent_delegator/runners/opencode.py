"""OpenCode runner: `opencode run --format json` on a private server the turn owns."""

import json
from pathlib import Path

from agent_delegator.result import first_line

# OpenCode has no OS sandbox: these levels are tool-approval rules only, so "workspace-write" and "full"
# both auto-approve, and the plan agent is what keeps "read-only" from editing.
PERMISSIONS = {"read-only": ["--agent", "plan"], "workspace-write": ["--auto"], "full": ["--auto"]}
OS_SANDBOXED: set[str] = set()


def command(
    prompt: str,
    *,
    model: str | None,
    effort: str | None,
    permissions: str,
    session_id: str | None,
    task_dir: Path,
) -> list[str]:
    """Build the opencode command line for one turn.

    --standalone keeps the session's server inside the turn's process group, so cancelling the turn stops
    the work instead of leaving it running in OpenCode's shared background service.

    Args:
        prompt (str): The turn's prompt.
        model (str | None): provider/model; None uses the user's default.
        effort (str | None): Model variant, sent as provider/model#effort; requires model.
        permissions (str): One of PERMISSIONS.
        session_id (str | None): Session to continue; None starts a new one.
        task_dir (Path): Per-task scratch directory (unused by this runner).

    Returns:
        (list[str]): argv for the child process.
    """
    return [
        "opencode",
        "run",
        "--format",
        "json",
        "--standalone",
        *PERMISSIONS[permissions],
        *(["--model", f"{model}#{effort}" if effort else model] if model else []),
        *(["--session", session_id] if session_id else []),
        prompt,
    ]


def parse_event(event: dict) -> dict:
    """Pull session id, progress, final text, or error out of one `--format json` event."""
    found = {"session_id": event["sessionID"]} if "sessionID" in event else {}
    match event:
        case {"type": "text", "part": {"text": text}}:
            return found | {"text": text, "progress": first_line(text)}
        case {"type": "tool_use", "part": {"tool": tool, "state": state}}:
            return found | {"progress": f"{tool}: {json.dumps(state.get('input'))}"[:160]}
        case {"type": "error"}:
            return found | {"error": json.dumps(event.get("error", event))[:500]}
    return found
