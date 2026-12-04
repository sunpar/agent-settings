"""Claude Code runner: `claude -p` with stream-json output, resumed with `--resume`."""

import json
from pathlib import Path

from agent_delegator.result import RESULT_SCHEMA, first_line

# acceptEdits allows file edits; the sandbox lets Bash run without prompts but confines writes to the
# working directory, and allowUnsandboxedCommands=false removes the escape hatch out of it.
SANDBOX_SETTINGS = {
    "sandbox": {"enabled": True, "autoAllowBashIfSandboxed": True, "allowUnsandboxedCommands": False}
}
PERMISSIONS = {
    "read-only": ["--permission-mode", "dontAsk"],
    "workspace-write": ["--permission-mode", "acceptEdits", "--settings", json.dumps(SANDBOX_SETTINGS)],
    "full": ["--dangerously-skip-permissions"],
}
OS_SANDBOXED = {"workspace-write"}
# The claude CLI warns about any other --effort value and runs at its default, so agentctl rejects it instead.
EFFORTS = ("low", "medium", "high", "xhigh", "max")


def command(
    prompt: str,
    *,
    model: str | None,
    effort: str | None,
    permissions: str,
    session_id: str | None,
    task_dir: Path,
) -> list[str]:
    """Build the claude command line for one turn.

    Args:
        prompt (str): The turn's prompt.
        model (str | None): Model alias or id; None uses the user's default.
        effort (str | None): Effort level passed to --effort; None uses the user's default.
        permissions (str): One of PERMISSIONS.
        session_id (str | None): Child session to resume; None starts a new one.
        task_dir (Path): Per-task scratch directory (unused by this runner).

    Returns:
        (list[str]): argv for the child process.
    """
    return [
        "claude",
        "-p",
        prompt,
        "--output-format",
        "stream-json",
        "--verbose",
        "--json-schema",
        json.dumps(RESULT_SCHEMA),
        *PERMISSIONS[permissions],
        *(["--model", model] if model else []),
        *(["--effort", effort] if effort else []),
        *(["--resume", session_id] if session_id else []),
    ]


def parse_event(event: dict) -> dict:
    """Pull session id, progress, final text, or error out of one stream-json event."""
    match event:
        case {"type": "system", "subtype": "init", "session_id": session_id}:
            return {"session_id": session_id}
        case {"type": "assistant", "message": {"content": [*_, block]}}:
            if block.get("type") == "tool_use":
                return {"progress": f"{block['name']}: {json.dumps(block.get('input'))}"[:160]}
            return {"progress": first_line(block.get("text", ""))}
        case {"type": "result", "subtype": "success", "is_error": False}:
            output = event.get("structured_output")
            return {
                "session_id": event["session_id"],
                "text": json.dumps(output) if output else event["result"],
            }
        case {"type": "result"}:
            return {
                "session_id": event.get("session_id"),
                "error": event.get("result") or event.get("subtype"),
            }
    return {}
