"""Muse Code runner: `muse exec --json`, resumed by passing the session id back with --session-id."""

import json
import os
from pathlib import Path

from agent_delegator.result import RESULT_SCHEMA

# The shell sandbox is on unless --yolo; read-only removes the tools that write rather than sandboxing them.
PERMISSIONS = {
    "read-only": ["--approval-mode", "never", "--disable-write", "--disable-shell"],
    "workspace-write": ["--approval-mode", "never"],
    "full": ["--yolo"],
}
OS_SANDBOXED = {"workspace-write"}


def command(
    prompt: str,
    *,
    model: str | None,
    effort: str | None,
    permissions: str,
    session_id: str | None,
    task_dir: Path,
) -> list[str]:
    """Build the muse command line for one turn.

    Args:
        prompt (str): The turn's prompt.
        model (str | None): Model id; None uses the user's default.
        effort (str | None): Reasoning effort passed to --reasoning-effort; None uses the user's default.
        permissions (str): One of PERMISSIONS.
        session_id (str | None): Session to continue; None starts a new one.
        task_dir (Path): Per-turn scratch directory for the prompt and output schema.

    Returns:
        (list[str]): argv for the child process.
    """
    schema = task_dir / "result-schema.json"
    schema.write_text(json.dumps(RESULT_SCHEMA))
    prompt_file = task_dir / "prompt.txt"
    prompt_file.write_bytes(prompt.encode("utf-8"))
    return [
        "muse",
        "exec",
        "--json",
        "--output-schema",
        str(schema),
        "--prompt-file",
        str(prompt_file),
        "--disable-request-user-input",
        # Load the repository's own rules and skills, as the other runtimes do; untrusted, Muse skips them.
        "--trust-workspace",
        *PERMISSIONS[permissions],
        # Machine-wide and never per task: Muse sends its credential to this host, so a delegating agent
        # must not choose it. Pair it with that endpoint's META_API_KEY or the Muse login token goes there.
        *(["--base-url", url] if (url := os.environ.get("AGENTCTL_MUSE_BASE_URL")) else []),
        *(["--model", model] if model else []),
        *(["--reasoning-effort", effort] if effort else []),
        *(["--session-id", session_id] if session_id else []),
    ]


def parse_event(event: dict) -> dict:
    """Pull session id, progress, final text, or error out of one `--json` record."""
    found = {"session_id": event["stream"]["id"]} if event.get("stream", {}).get("kind") == "session" else {}
    match event["payload"]:
        case {"kind": "run_terminal", "terminal": "completed", "text": text}:
            return found | {"text": text}
        case {"kind": "run_terminal", "terminal": terminal, "reason": reason}:
            return found | {"error": reason or f"run {terminal}"}
        case {"kind": "task_lifecycle", "event": {"kind": "proposed", "task_kind": str(kind)}} if (
            kind.startswith("tool.")
        ):
            return found | {"progress": kind.removeprefix("tool.")}
    return found
