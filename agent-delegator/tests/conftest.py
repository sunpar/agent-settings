import json
import os
import shlex
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

FAKE_AGENT = Path(__file__).parent / "fake_agent.py"
SESSION_VARS = (
    "CODEX_THREAD_ID",
    "OPENCODE_SESSION_ID",
    "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_CODE_MESSAGING_SOCKET",
    "CLAUDE_CODE_MESSAGING_TOKEN",
    "CLAUDECODE",
    "MUSE_SESSION_ID",
)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def env(tmp_path):
    """Environment for agentctl with a running orchestrator and fake harness CLIs on PATH."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("claude", "codex", "opencode", "muse"):
        script = bin_dir / name
        # A /bin/sh shebang: an interpreter path containing spaces cannot appear in a shebang, and a failed
        # exec would make subprocess fall through to the real CLI later on PATH.
        script.write_text(
            f'#!/bin/sh\nFAKE_HARNESS={name} exec {shlex.quote(sys.executable)} {shlex.quote(str(FAKE_AGENT))} "$@"\n'
        )
        script.chmod(0o755)
    port = free_port()
    environment = {key: value for key, value in os.environ.items() if key not in SESSION_VARS} | {
        "AGENTCTL_HOME": str(tmp_path / "home"),
        "AGENTCTL_URL": f"http://127.0.0.1:{port}",
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "FAKE_AGENT_LOG": str(tmp_path / "agent.log"),
        "FAKE_QUEUE_LOG": str(tmp_path / "queue.log"),
        "FAKE_AGENT_HOLD": str(tmp_path / "hold"),
    }
    server = subprocess.Popen(
        [sys.executable, "-m", "agent_delegator.cli", "serve", "--port", str(port)], env=environment
    )
    deadline = time.monotonic() + 15
    while not healthy(port):
        assert time.monotonic() < deadline, "orchestrator did not start"
        time.sleep(0.1)
    yield environment
    server.terminate()
    server.wait()
    lock = tmp_path / "home" / "notifier.lock"
    if lock.exists() and lock.read_text():
        os.kill(int(lock.read_text()), signal.SIGTERM)


def healthy(port: int) -> bool:
    try:
        return httpx.get(f"http://127.0.0.1:{port}/health", timeout=1).is_success
    except httpx.TransportError:
        return False


@pytest.fixture
def repo(tmp_path):
    """A git repository with one commit, an uncommitted edit, and an untracked file."""
    path = tmp_path / "repo"
    path.mkdir()
    for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "T"]):
        subprocess.run(["git", *args], cwd=path, check=True)
    (path / "app.py").write_text("print('v1')\n")
    subprocess.run(["git", "add", "."], cwd=path, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=path, check=True)
    (path / "app.py").write_text("print('v2, uncommitted')\n")
    (path / "notes.txt").write_text("untracked\n")
    return path


def agentctl(env: dict, *args: str, cwd: Path | None = None, input: str | None = None, check: bool = True):
    """Run agentctl and return the completed process."""
    proc = subprocess.run(
        [sys.executable, "-m", "agent_delegator.cli", *args],
        check=False,
        env=env,
        cwd=cwd,
        input=input,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert not check or proc.returncode == 0, proc.stderr
    return proc


def agentctl_json(env: dict, *args: str, cwd: Path | None = None) -> dict:
    return json.loads(agentctl(env, *args, cwd=cwd).stdout)


def poll(fetch, done, timeout: float = 15):
    """Call fetch until done(result) holds, returning the last result."""
    deadline = time.monotonic() + timeout
    while not done(value := fetch()):
        assert time.monotonic() < deadline, f"timed out; last value: {value}"
        time.sleep(0.2)
    return value
