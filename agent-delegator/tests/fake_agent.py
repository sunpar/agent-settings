"""Stand-in for the claude, codex, opencode, and muse CLIs, selected by FAKE_HARNESS.

It records its argv and parent-identity env vars to FAKE_AGENT_LOG, writes delegated.txt in its working
directory, and prints that harness's event stream. If FAKE_AGENT_HOLD exists it waits there first, so tests
can catch a turn while it runs. `codex queue` appends the queued message to FAKE_QUEUE_LOG.
"""

import json
import os
import sys
import time
from pathlib import Path

RESULT = {
    "outcome": "success",
    "summary": "Fake work done",
    "report": "Wrote delegated.txt",
    "testsPassed": 3,
    "testsFailed": 0,
    "needsAction": False,
    "nextSteps": "",
}


def emit(*events: dict) -> None:
    for event in events:
        print(json.dumps(event), flush=True)


def main() -> None:
    harness = os.environ["FAKE_HARNESS"]
    if sys.argv[1:2] == ["queue"]:
        if (hold := os.environ.get("FAKE_QUEUE_HOLD")) and (path := Path(hold)).exists():
            path.with_suffix(".started").touch()
            while path.exists():
                time.sleep(0.1)
            sys.exit("fake queue refused the first attempt")
        with open(os.environ["FAKE_QUEUE_LOG"], "a") as log:
            log.write(json.dumps(sys.argv[1:]) + "\n")
        return
    with open(os.environ["FAKE_AGENT_LOG"], "a") as log:
        inherited = [
            var
            for var in ("CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID", "CLAUDECODE", "MUSE_SESSION_ID")
            if var in os.environ
        ]
        log.write(
            json.dumps({"harness": harness, "argv": sys.argv[1:], "cwd": os.getcwd(), "inherited": inherited})
            + "\n"
        )
    session = {"claude": "claude-session-1", "codex": "thread-1", "opencode": "ses_1", "muse": "muse-1"}[
        harness
    ]
    if harness == "codex":
        emit({"type": "thread.started", "thread_id": session})
    elif harness == "claude":
        emit({"type": "system", "subtype": "init", "session_id": session})
    elif harness == "muse":
        emit({"stream": {"kind": "session", "id": session}, "payload": {"kind": "run_started"}})
    while Path(os.environ.get("FAKE_AGENT_HOLD", "/nonexistent")).exists():
        time.sleep(0.1)
    # Write where OpenCode would: $PWD, which must match the working directory.
    Path(os.environ["PWD"], "delegated.txt").write_text("written by the delegated agent\n")
    if harness == "codex":
        emit(
            {"type": "item.started", "item": {"type": "command_execution", "command": "pytest -q"}},
            {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(RESULT)}},
            {"type": "turn.completed", "usage": {}},
        )
    elif harness == "claude":
        emit(
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Working on it"}]}},
            {
                "type": "result",
                "subtype": "success",
                "is_error": False,
                "result": "",
                "structured_output": RESULT,
                "session_id": session,
            },
        )
    elif harness == "muse":
        stream = {"kind": "session", "id": session}
        emit(
            {
                "stream": stream,
                "payload": {
                    "kind": "task_lifecycle",
                    "event": {"kind": "proposed", "task_kind": "tool.bash"},
                },
            },
            {
                "stream": stream,
                "payload": {"kind": "run_terminal", "terminal": "completed", "text": json.dumps(RESULT)},
            },
        )
    else:
        text = f"Done.\n```json\n{json.dumps(RESULT)}\n```"
        emit({"type": "text", "sessionID": session, "part": {"type": "text", "text": text}})


main()
