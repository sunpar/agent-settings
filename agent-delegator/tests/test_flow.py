import fcntl
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
from hashlib import sha256
from pathlib import Path

from conftest import agentctl, agentctl_json, poll
from fake_agent import PROMPT_SENTINEL

from agent_delegator import client, paths
from agent_delegator.delivery import notifier


def agent_calls(env: dict) -> list[dict]:
    return [json.loads(line) for line in Path(env["FAKE_AGENT_LOG"]).read_text().splitlines()]


def test_wait_mode_runs_child_on_snapshot_worktree(env, repo):
    """The child sees uncommitted work, its own changes land on a branch, and the checkout is untouched."""
    task = agentctl_json(
        env, "delegate", "--runtime", "codex", "--mode", "wait", "Add delegated.txt", cwd=repo
    )

    assert (task["status"], task["outcome"]) == ("completed", "success")
    assert task["validation"] == {"testsPassed": 3, "testsFailed": 0}
    worktree = Path(task["workspace"]["worktree"])
    assert (worktree / "app.py").read_text() == "print('v2, uncommitted')\n"
    assert (worktree / "notes.txt").exists()
    assert "delegated.txt" in task["artifacts"]["diffstat"]
    assert "app.py" not in task["artifacts"]["diffstat"]
    assert not (repo / "delegated.txt").exists()
    show = subprocess.run(
        ["git", "show", "--stat", "--format=", task["artifacts"]["branch"]],
        check=True,
        cwd=repo,
        capture_output=True,
        text=True,
    )
    assert "delegated.txt" in show.stdout
    [call] = agent_calls(env)
    assert call["argv"][:2] == ["exec", "--json"]
    assert 'sandbox_mode="workspace-write"' in call["argv"]


def test_outside_git_runs_in_place(env, tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    task = agentctl_json(env, "delegate", "--runtime", "opencode", "--mode", "wait", "Do it", cwd=plain)

    assert task["workspace"] == {"isolation": "none", "cwd": str(plain.resolve())}
    assert task["artifacts"] == {}
    assert task["childSessionId"] == "ses_1"
    assert task["summary"] == "Fake work done"


def test_notify_queues_result_into_codex_thread(env, repo):
    """A Codex origin gets the result through `codex queue`, and the child never sees the parent's identity."""
    parent = env | {"CODEX_THREAD_ID": "parent-thread"}
    started = agentctl_json(parent, "delegate", "--runtime", "claude", "Implement it", cwd=repo)
    assert started["deliveryRoute"] == "codex-queue"

    task = poll(
        lambda: agentctl_json(env, "result", started["taskId"]),
        lambda t: t["delivery"]["state"] == "delivered",
    )

    assert task["origin"]["harness"] == "codex"
    [queued] = [json.loads(line) for line in Path(env["FAKE_QUEUE_LOG"]).read_text().splitlines()]
    assert queued[:3] == ["queue", "--thread", "parent-thread"]
    assert started["taskId"] in queued[-1]
    assert agent_calls(env)[0]["inherited"] == []


def test_wait_consumes_codex_notification_only_when_it_returns_a_result(env, repo, monkeypatch):
    parent = env | {"CODEX_THREAD_ID": "parent-thread"}
    home = Path(env["AGENTCTL_HOME"])
    with (home / "notifier.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        broken = agentctl_json(parent, "delegate", "--runtime", "muse", "Broken output", cwd=repo)
        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        with os.fdopen(write_fd, "wb") as closed_pipe:
            interrupted = subprocess.run(
                [sys.executable, "-m", "agent_delegator.cli", "wait", broken["taskId"]],
                env=parent,
                stdout=closed_pipe,
                stderr=subprocess.PIPE,
                timeout=10,
            )
        assert interrupted.returncode != 0
        assert agentctl_json(parent, "result", broken["taskId"])["delivery"]["state"] == "pending"

        first = agentctl_json(parent, "delegate", "--runtime", "muse", "First", cwd=repo)
        poll(
            lambda: agentctl_json(parent, "result", first["taskId"]),
            lambda task: task["status"] == "completed",
        )

        call = client.call

        def wait_after_poll(method, path, **kwargs):
            snapshot = call(method, path, **kwargs)
            if path == "/tasks":
                [pending] = [task for task in snapshot if task["taskId"] == first["taskId"]]
                assert pending["delivery"]["state"] == "pending"
                route = home / "routes" / f"{first['taskId']}.json"
                unpublished = route.rename(route.with_suffix(".tmp"))
                try:
                    result = agentctl_json(parent, "wait", first["taskId"])
                finally:
                    unpublished.rename(route)
                assert (result["status"], result["waitTimedOut"]) == ("completed", False)
            return snapshot

        with monkeypatch.context() as patch:
            patch.setenv("PATH", env["PATH"])
            patch.setenv("FAKE_QUEUE_LOG", env["FAKE_QUEUE_LOG"])
            patch.setattr(paths, "HOME", home)
            patch.setattr(paths, "URL", env["AGENTCTL_URL"])
            patch.setattr(client, "call", wait_after_poll)
            notifier.deliver_pending()

    hold = Path(env["FAKE_AGENT_HOLD"])
    hold.touch()
    second = agentctl_json(parent, "delegate", "--runtime", "muse", "Second", cwd=repo)
    timed_out = agentctl_json(parent, "wait", second["taskId"], "--timeout", "0")
    assert (timed_out["status"], timed_out["waitTimedOut"]) == ("running", True)
    hold.unlink()
    poll(
        lambda: agentctl_json(parent, "result", second["taskId"]),
        lambda task: task["delivery"]["state"] == "delivered",
    )

    queued = [json.loads(line)[-1] for line in Path(env["FAKE_QUEUE_LOG"]).read_text().splitlines()]
    assert len(queued) == 2
    assert all(first["taskId"] not in message for message in queued)
    assert broken["taskId"] in queued[0]
    assert second["taskId"] in queued[1]


def test_wait_returns_promptly_during_a_codex_attempt_and_suppresses_retry(env, repo, tmp_path):
    hold = tmp_path / "queue-hold"
    hold.touch()
    parent = env | {"CODEX_THREAD_ID": "parent-thread", "FAKE_QUEUE_HOLD": str(hold)}
    started = agentctl_json(parent, "delegate", "--runtime", "muse", "Finish", cwd=repo)
    try:
        poll(hold.with_suffix(".started").exists, bool)
        waited = subprocess.run(
            [sys.executable, "-m", "agent_delegator.cli", "wait", started["taskId"]],
            env=parent,
            capture_output=True,
            check=True,
            timeout=5,
        )
        assert json.loads(waited.stdout)["status"] == "completed"
    finally:
        hold.unlink()
    task = poll(
        lambda: agentctl_json(parent, "result", started["taskId"]),
        lambda task: task["delivery"]["state"] == "delivered",
        timeout=10,
    )
    assert task["delivery"]["detail"] == "Returned by agentctl wait"
    assert not Path(env["FAKE_QUEUE_LOG"]).exists()


def test_notify_posts_into_claude_socket(env, repo):
    """A Claude origin gets an auth line and a user message on its messaging socket."""
    socket_path = Path(tempfile.mkdtemp(dir="/tmp")) / "inbox.sock"
    received = []
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(socket_path))
    server.listen()

    def accept() -> None:
        connection, _ = server.accept()
        with connection, connection.makefile() as lines:
            received.extend(json.loads(line) for line in lines)

    threading.Thread(target=accept, daemon=True).start()
    parent = env | {
        "CLAUDE_CODE_SESSION_ID": "parent-session",
        "CLAUDE_CODE_MESSAGING_SOCKET": str(socket_path),
        "CLAUDE_CODE_MESSAGING_TOKEN": "secret-token",
    }
    started = agentctl_json(parent, "delegate", "--runtime", "opencode", "Investigate", cwd=repo)
    assert started["deliveryRoute"] == "socket"

    poll(
        lambda: agentctl_json(env, "result", started["taskId"]),
        lambda t: t["delivery"]["state"] == "delivered",
    )
    poll(lambda: len(received), lambda n: n == 2)

    assert received[0] == {"type": "auth", "token": "secret-token"}
    assert received[1]["type"] == "user"
    assert started["taskId"] in received[1]["message"]["content"]
    server.close()


def test_closed_claude_session_marks_delivery_unavailable(env, repo):
    parent = env | {
        "CLAUDE_CODE_SESSION_ID": "gone",
        "CLAUDE_CODE_MESSAGING_SOCKET": "/tmp/no-such-agentctl.sock",
    }
    started = agentctl_json(parent, "delegate", "--runtime", "codex", "Do it", cwd=repo)

    task = poll(
        lambda: agentctl_json(env, "result", started["taskId"]),
        lambda t: t["delivery"]["state"] not in ("none", "pending"),
    )

    assert task["delivery"]["state"] == "unavailable"
    assert "closed" in task["delivery"]["detail"]


def test_cancel_then_send_resumes_child_session(env, repo):
    hold = Path(env["FAKE_AGENT_HOLD"])
    hold.touch()
    started = agentctl_json(env, "delegate", "--runtime", "codex", "Long job", cwd=repo)
    task_id = started["taskId"]
    poll(lambda: agentctl_json(env, "status", task_id), lambda t: t["status"] == "running")
    poll(lambda: agentctl_json(env, "result", task_id), lambda t: t["childSessionId"] == "thread-1")

    busy = agentctl(env, "send", task_id, "More", check=False)
    assert busy.returncode == 1
    assert "still running" in busy.stderr

    assert agentctl_json(env, "cancel", task_id)["status"] == "cancelled"
    cancelled = poll(lambda: agentctl_json(env, "result", task_id), lambda t: t["canResume"])
    assert (cancelled["status"], cancelled["delivery"]["state"]) == ("cancelled", "none")

    hold.unlink()
    resumed = json.loads(agentctl(env, "send", task_id, "--mode", "wait", "Now finish").stdout)

    assert (resumed["status"], resumed["turn"], resumed["outcome"]) == ("completed", 2, "success")
    argv = agent_calls(env)[-1]["argv"]
    assert argv[:2] == ["exec", "resume"]
    assert argv[-2] == "thread-1"
    assert argv[-1].startswith("Now finish")


def test_hook_await_wakes_claude_once(env, repo):
    parent = env | {"CLAUDE_CODE_SESSION_ID": "parent-session"}
    started = agentctl_json(
        parent, "delegate", "--runtime", "codex", "--claude-delivery", "hook", "Go", cwd=repo
    )
    assert started["deliveryRoute"] == "hook"
    hook_input = json.dumps(
        {
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "agentctl delegate --runtime codex --prompt-file brief.md"},
            "tool_response": {"stdout": json.dumps(started), "stderr": ""},
        }
    )

    first = agentctl(env, "hook-await", input=hook_input, check=False)
    second = agentctl(env, "hook-await", input=hook_input, check=False)
    unrelated = agentctl(env, "hook-await", input=json.dumps({"tool_input": {"command": "ls"}}), check=False)

    assert first.returncode == 2
    assert started["taskId"] in first.stderr
    assert (second.returncode, unrelated.returncode) == (0, 0)
    assert agentctl_json(env, "result", started["taskId"])["delivery"]["state"] == "delivered"


def test_muse_large_prompt_file_reaches_both_turns_intact(env, repo, tmp_path):
    brief = tmp_path / "brief.txt"
    header = f" \nReview this patch. {PROMPT_SENTINEL}\r\n\ndiff --git a/check.txt b/check.txt\n".encode()
    diff_line = "+ café 🧪\n".encode()
    lines, padding = divmod(2_097_152 - len(header) - 1, len(diff_line))
    brief.write_bytes(header + diff_line * lines + b" " * padding + b"\n")
    prompt = brief.read_bytes()
    assert len(prompt) == 2_097_152

    first = agentctl_json(
        env,
        "delegate",
        "--runtime",
        "muse",
        "--model",
        "muse-wonder-full-1.0",
        "--permissions",
        "read-only",
        "--isolation",
        "none",
        "--mode",
        "wait",
        "--prompt-file",
        str(brief),
        cwd=repo,
    )
    assert (first["status"], first["childSessionId"], first["outcome"]) == (
        "completed",
        "muse-1",
        "success",
    ), first["error"]
    assert first["instruction"].encode("utf-8") == prompt
    assert first["workspace"] == {"isolation": "none", "cwd": str(repo.resolve())}

    second = agentctl_json(env, "send", first["taskId"], "--prompt-file", str(brief), cwd=repo)
    assert (second["status"], second["childSessionId"], second["outcome"]) == (
        "completed",
        "muse-1",
        "success",
    ), second["error"]
    assert (second["taskId"], second["turn"]) == (first["taskId"], 2)

    calls = agent_calls(env)
    assert len(calls) == 2
    for call in calls:
        argv = call["argv"]
        assert call["instruction_bytes"] == 2_097_152
        assert call["instruction_sha256"] == sha256(prompt).hexdigest()
        assert all(PROMPT_SENTINEL not in arg for arg in argv)
        prompt_path = Path(argv[argv.index("--prompt-file") + 1])
        assert prompt_path != brief
        assert not prompt_path.exists()
        assert call["prompt_sentinel_in_env"] is False
        assert argv[argv.index("--model") + 1] == "muse-wonder-full-1.0"
        assert argv[argv.index("--approval-mode") + 1] == "never"
        assert {"--disable-write", "--disable-shell"} <= set(argv)
        assert "--yolo" not in argv
        assert call["cwd"] == str(repo.resolve())


def test_muse_child_resumes_its_session_in_the_same_worktree(env, repo):
    first = agentctl_json(env, "delegate", "--runtime", "muse", "--mode", "wait", "Do it", cwd=repo)
    assert (first["status"], first["childSessionId"]) == ("completed", "muse-1")

    second = json.loads(agentctl(env, "send", first["taskId"], "--mode", "wait", "Again").stdout)

    assert (second["status"], second["turn"], second["outcome"]) == ("completed", 2, "success")
    calls = agent_calls(env)
    assert calls[0]["argv"][:3] == ["exec", "--json", "--output-schema"]
    assert "--session-id" not in calls[0]["argv"]
    assert calls[1]["argv"][calls[1]["argv"].index("--session-id") + 1] == "muse-1"
    for call, instruction in zip(calls, ("Do it", "Again"), strict=True):
        assert "--prompt-file" in call["argv"]
        assert all(instruction not in arg for arg in call["argv"])
        assert call["instruction_sha256"] == sha256(instruction.encode("utf-8")).hexdigest()
    # Muse refuses to continue a session from a different workspace.
    assert calls[0]["cwd"] == calls[1]["cwd"]


def test_muse_origin_has_pull_route_and_child_drops_its_identity(env, repo):
    parent = env | {"MUSE_SESSION_ID": "parent-muse-session"}
    started = agentctl_json(parent, "delegate", "--runtime", "codex", "Do it", cwd=repo)
    assert started["deliveryRoute"] == "none"
    assert "background task" in started["note"]

    task = agentctl_json(env, "wait", started["taskId"])

    assert task["origin"]["harness"] == "muse"
    assert agent_calls(env)[0]["inherited"] == []


def test_effort_reaches_the_child_and_its_follow_up_turns(env, repo):
    first = agentctl_json(
        env, "delegate", "--runtime", "claude", "--effort", "xhigh", "--mode", "wait", "Do it", cwd=repo
    )
    assert first["status"] == "completed"

    second = json.loads(agentctl(env, "send", first["taskId"], "--mode", "wait", "Again").stdout)

    assert (second["status"], second["turn"]) == ("completed", 2)
    assert [call["argv"][call["argv"].index("--effort") + 1] for call in agent_calls(env)] == [
        "xhigh",
        "xhigh",
    ]


def test_bad_effort_is_rejected_before_any_work(env, repo):
    def worktrees() -> str:
        return subprocess.run(
            ["git", "worktree", "list", "--porcelain"], cwd=repo, check=True, capture_output=True, text=True
        ).stdout

    before = worktrees()
    cases = [
        ("opencode", ["--effort", "high"], "opencode sets effort as a model variant"),
        ("opencode", ["--effort", "high", "--model", "meta/x#low"], "without a #variant"),
        ("codex", ["--effort", ""], "at least 1 character"),
        ("claude", ["--effort", "hgih"], "claude --effort must be one of: low, medium, high, xhigh, max"),
    ]
    for runtime, extra, message in cases:
        proc = agentctl(env, "delegate", "--runtime", runtime, *extra, "Do it", cwd=repo, check=False)
        assert proc.returncode == 1
        assert "agentctl: 422: " in proc.stderr
        assert message in proc.stderr

    assert worktrees() == before
    assert not Path(env["FAKE_AGENT_LOG"]).exists()
    assert agentctl_json(env, "status") == []
