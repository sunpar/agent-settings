"""Codex runner: `codex exec --json`, resumed with `codex exec resume`."""

import json
from pathlib import Path

from agent_delegator.result import RESULT_SCHEMA, first_line

# `codex exec resume` has no --sandbox flag, so both forms set the sandbox through config.
PERMISSIONS = {
    "read-only": ["-c", 'sandbox_mode="read-only"'],
    "workspace-write": ["-c", 'sandbox_mode="workspace-write"'],
    "full": ["--dangerously-bypass-approvals-and-sandbox"],
}
OS_SANDBOXED = {"read-only", "workspace-write"}


def command(
    prompt: str,
    *,
    model: str | None,
    effort: str | None,
    permissions: str,
    session_id: str | None,
    task_dir: Path,
) -> list[str]:
    """Build the codex command line for one turn.

    Args:
        prompt (str): The turn's prompt.
        model (str | None): Model name; None uses the user's default.
        effort (str | None): model_reasoning_effort value; None uses the user's default.
        permissions (str): One of PERMISSIONS.
        session_id (str | None): Thread to resume; None starts a new one.
        task_dir (Path): Per-task scratch directory; receives the output schema file.

    Returns:
        (list[str]): argv for the child process.
    """
    schema = task_dir / "result-schema.json"
    schema.write_text(json.dumps(RESULT_SCHEMA))
    options = [
        "--json",
        "--skip-git-repo-check",
        "--output-schema",
        str(schema),
        "-c",
        'approval_policy="never"',
        *PERMISSIONS[permissions],
        *(["--model", model] if model else []),
        *(["-c", f"model_reasoning_effort={json.dumps(effort)}"] if effort else []),
    ]
    if session_id:
        return ["codex", "exec", "resume", *options, session_id, prompt]
    return ["codex", "exec", *options, prompt]


def parse_event(event: dict) -> dict:
    """Pull thread id, progress, final text, or error out of one `--json` event."""
    match event:
        case {"type": "thread.started", "thread_id": thread_id}:
            return {"session_id": thread_id}
        case {"type": "item.completed", "item": {"type": "agent_message", "text": text}}:
            return {"text": text, "progress": first_line(text)}
        case {"type": "item.started", "item": {"type": "command_execution", "command": command_line}}:
            return {"progress": f"$ {command_line}"[:160]}
        case {"type": "turn.failed", "error": {"message": message}}:
            return {"error": message}
        case {"type": "error", "message": message}:
            # Top-level errors include retry notices; a real failure also ends with turn.failed.
            return {"progress": first_line(message)}
    return {}
