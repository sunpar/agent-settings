"""Filesystem locations and credentials shared by agentctl, the orchestrator, and the notifier."""

import os
import secrets
from pathlib import Path

HOME = Path(os.environ.get("AGENTCTL_HOME", Path.home() / ".agent-delegator"))
DEFAULT_URL = "http://127.0.0.1:8765"
URL = os.environ.get("AGENTCTL_URL", DEFAULT_URL)


def ensure_home() -> Path:
    """Create the private state directory if needed and return it."""
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    return HOME


def api_token() -> str:
    """Return the orchestrator's bearer token, creating a local one on first use."""
    if token := os.environ.get("AGENTCTL_TOKEN"):
        return token
    path = ensure_home() / "token"
    if not path.exists():
        path.touch(mode=0o600)
        path.write_text(secrets.token_urlsafe(32))
    return path.read_text().strip()
