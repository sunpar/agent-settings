"""Orchestrator HTTP client, and on-demand startup of the local orchestrator and notifier."""

import subprocess
import sys
import time

import httpx

from agent_delegator import paths

LONG_POLL_SECONDS = 300
STARTUP_SECONDS = 20


class ApiError(Exception):
    """The orchestrator rejected a request."""


def call(method: str, path: str, **kwargs) -> dict | list:
    """Send one authenticated request to the orchestrator and return its JSON body.

    Args:
        method (str): HTTP method.
        path (str): API path, such as /tasks.
        **kwargs: Passed to httpx (json, params).

    Returns:
        (dict | list): The decoded response.
    """
    timeout = httpx.Timeout(10, read=LONG_POLL_SECONDS + 30)
    headers = {"Authorization": f"Bearer {paths.api_token()}"}
    with httpx.Client(base_url=paths.URL, headers=headers, timeout=timeout) as http:
        response = http.request(method, path, **kwargs)
    if response.is_error:
        is_json = response.headers.get("content-type", "").startswith("application/json")
        detail = response.json().get("detail") if is_json else response.text
        raise ApiError(f"{response.status_code}: {detail}")
    return response.json()


def wait_for(task_id: str, timeout: float) -> dict:
    """Long-poll a task until its turn ends or timeout seconds pass, returning the latest state."""
    deadline = time.monotonic() + timeout
    while True:
        remaining = max(0.0, deadline - time.monotonic())
        task = call("GET", f"/tasks/{task_id}", params={"wait": min(remaining, LONG_POLL_SECONDS)})
        if task["status"] != "running" or remaining == 0:
            return task


def ensure_server() -> None:
    """Start the local orchestrator if agentctl points at the default local address and nothing answers."""
    if paths.URL != paths.DEFAULT_URL or healthy():
        return
    spawn("serve")
    deadline = time.monotonic() + STARTUP_SECONDS
    while not healthy():
        if time.monotonic() > deadline:
            raise ApiError(f"orchestrator did not start; see {paths.HOME / 'serve.log'}")
        time.sleep(0.2)


def ensure_notifier() -> None:
    """Start a notifier; it exits at once if another one already holds the lock."""
    spawn("notifier")


def healthy() -> bool:
    """Return whether the orchestrator answers its health check."""
    try:
        return httpx.get(f"{paths.URL}/health", timeout=1).is_success
    except httpx.TransportError:
        return False


def spawn(command: str) -> None:
    """Start `agentctl <command>` detached from the caller, logging to the state directory."""
    log = (paths.ensure_home() / f"{command}.log").open("ab")
    subprocess.Popen(
        [sys.executable, "-m", "agent_delegator.cli", command],
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=subprocess.STDOUT,
        cwd=paths.HOME,
        start_new_session=True,
    )
