import json

from agent_delegator import result
from agent_delegator.runners import claude, codex, muse, opencode

CONTRACT = {
    "outcome": "partial",
    "summary": "Half done",
    "report": "Did A, not B",
    "testsPassed": 5,
    "testsFailed": 1,
    "needsAction": True,
    "nextSteps": "Decide on B",
}


def test_parse_bare_json():
    parsed = result.parse(json.dumps(CONTRACT))
    assert parsed["outcome"] == "partial"
    assert parsed["validation"] == {"testsPassed": 5, "testsFailed": 1}
    assert parsed["nextSteps"] == "Decide on B"


def test_parse_last_fenced_block_after_prose():
    text = f'Notes:\n```json\n{{"outcome": "failure"}}\n```\nFinal:\n```json\n{json.dumps(CONTRACT)}\n```\n'
    assert result.parse(text)["outcome"] == "partial"


def test_parse_unstructured_text_keeps_report():
    parsed = result.parse("I could not finish.\nThe build is broken.")
    assert parsed["outcome"] == "unknown"
    assert parsed["summary"] == "I could not finish."
    assert parsed["needsAction"] is True


def test_codex_events_from_real_cli():
    """Event shapes captured from codex-cli 0.164 `exec --json`."""
    events = [
        {"type": "thread.started", "thread_id": "01a188c4-7eb5-7102-a5c2-b21e6ab49ed9"},
        {
            "type": "item.completed",
            "item": {"id": "item_0", "type": "error", "message": "clamping hook timeout"},
        },
        {
            "type": "item.completed",
            "item": {"id": "item_2", "type": "agent_message", "text": "CODEX_THREAD_ID=x"},
        },
    ]
    assert [codex.parse_event(e) for e in events] == [
        {"session_id": "01a188c4-7eb5-7102-a5c2-b21e6ab49ed9"},
        {},
        {"text": "CODEX_THREAD_ID=x", "progress": "CODEX_THREAD_ID=x"},
    ]
    assert codex.parse_event({"type": "turn.failed", "error": {"message": "boom"}}) == {"error": "boom"}


def test_codex_resume_puts_options_before_thread_and_prompt(tmp_path):
    argv = codex.command(
        "Go", model=None, effort=None, permissions="read-only", session_id="t-1", task_dir=tmp_path
    )
    assert argv[:3] == ["codex", "exec", "resume"]
    assert argv[-2:] == ["t-1", "Go"]
    assert 'sandbox_mode="read-only"' in argv


def test_opencode_events_from_real_cli():
    """Event shapes captured from opencode 2.2.1 `run --format json`."""
    tool = {
        "type": "tool_use",
        "sessionID": "ses_e77",
        "part": {
            "type": "tool",
            "tool": "shell",
            "state": {"status": "completed", "input": {"command": "ls"}},
        },
    }
    text = {"type": "text", "sessionID": "ses_e77", "part": {"type": "text", "text": "SID=ses_e77"}}
    assert opencode.parse_event(tool) == {"session_id": "ses_e77", "progress": 'shell: {"command": "ls"}'}
    assert opencode.parse_event(text) == {
        "session_id": "ses_e77",
        "text": "SID=ses_e77",
        "progress": "SID=ses_e77",
    }


def test_claude_result_prefers_structured_output():
    event = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "result": "prose",
        "structured_output": CONTRACT,
        "session_id": "s-1",
    }
    assert json.loads(claude.parse_event(event)["text"]) == CONTRACT
    failed = claude.parse_event(
        {"type": "result", "subtype": "error_max_turns", "is_error": True, "session_id": "s"}
    )
    assert failed == {"session_id": "s", "error": "error_max_turns"}


def test_muse_events_from_real_cli():
    """Record shapes captured from muse 1.4.14 `exec --json` (payloads trimmed)."""
    session = {"kind": "session", "id": "01a18962-8e54-71f2-962c-16029ca7ce4e"}
    tool = {
        "stream": session,
        "payload_type": "task.lifecycle.proposed",
        "payload": {
            "kind": "task_lifecycle",
            "event": {"kind": "proposed", "task_id": "01a18962-bd42", "task_kind": "tool.bash"},
        },
    }
    reminder = tool | {
        "payload": {"kind": "task_lifecycle", "event": {"kind": "failed", "reason": "no base"}}
    }
    usage = {
        "stream": {"kind": "exec.usage", "id": session["id"]},
        "payload_type": "run.usage",
        "payload": {"kind": "run_usage", "calls": 5},
    }
    final = {
        "stream": session,
        "payload_type": "run.terminal.completed",
        "payload": {"kind": "run_terminal", "terminal": "completed", "text": "subtract", "reason": None},
    }
    sid = {"session_id": session["id"]}
    assert muse.parse_event(tool) == sid | {"progress": "bash"}
    # Reminder subtasks fail routinely while the run itself succeeds.
    assert muse.parse_event(reminder) == sid
    assert muse.parse_event(usage) == {}
    assert muse.parse_event(final) == sid | {"text": "subtract"}
    failed = final | {"payload": {"kind": "run_terminal", "terminal": "failed", "text": None, "reason": None}}
    assert muse.parse_event(failed) == sid | {"error": "run failed"}


def test_muse_permissions_map_to_sandbox_and_tool_flags(tmp_path):
    def argv(permissions: str) -> list[str]:
        return muse.command(
            "Go", model=None, effort=None, permissions=permissions, session_id=None, task_dir=tmp_path
        )

    assert "--yolo" not in argv("workspace-write")
    assert {"--disable-write", "--disable-shell"} <= set(argv("read-only"))
    assert "--yolo" in argv("full")
    assert "--approval-mode" not in argv("full")


def test_muse_base_url_comes_from_the_orchestrator_environment(tmp_path, monkeypatch):
    def argv() -> list[str]:
        return muse.command(
            "Go", model=None, effort=None, permissions="workspace-write", session_id="s", task_dir=tmp_path
        )

    monkeypatch.delenv("AGENTCTL_MUSE_BASE_URL", raising=False)
    assert "--base-url" not in argv()
    monkeypatch.setenv("AGENTCTL_MUSE_BASE_URL", "http://127.0.0.1:9")
    assert argv()[-5:-1] == ["--base-url", "http://127.0.0.1:9", "--session-id", "s"]


def test_effort_flag_per_runtime(tmp_path):
    def argv(runner, model: str | None, effort: str | None) -> list[str]:
        return runner.command(
            "Go",
            model=model,
            effort=effort,
            permissions="workspace-write",
            session_id=None,
            task_dir=tmp_path,
        )

    assert argv(claude, None, "xhigh")[-2:] == ["--effort", "xhigh"]
    assert argv(codex, None, "high")[-3:-1] == ["-c", 'model_reasoning_effort="high"']
    assert argv(muse, None, "max")[-3:-1] == ["--reasoning-effort", "max"]
    assert argv(opencode, "meta/model-x", "high")[-3:-1] == ["--model", "meta/model-x#high"]
    for runner in (claude, codex, muse):
        assert not {"--effort", "--reasoning-effort"} & set(argv(runner, None, None))
        assert not any("model_reasoning_effort" in arg for arg in argv(runner, None, None))
    assert argv(opencode, "meta/model-x", None)[-3:-1] == ["--model", "meta/model-x"]
