"""The local notifier: pushes finished results to origin sessions on this machine.

It polls the orchestrator for tasks awaiting delivery and handles those whose route is stored here, so
inbox tokens never leave the origin machine even when the orchestrator runs elsewhere.
"""

import fcntl
import os
import sys
import time
from contextlib import nullcontext

import httpx

from agent_delegator import client, paths
from agent_delegator.delivery import claude, codex, opencode, routes

SENDERS = {"socket": claude.send, "codex-queue": codex.send, "opencode-inbox": opencode.send}
POLL_SECONDS = 2
MAX_ATTEMPTS = 5
BACKOFF_SECONDS = 30


def run() -> None:
    """Deliver pending results until killed; exit at once if another notifier is running."""
    lock = (paths.ensure_home() / "notifier.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return
    lock.write(str(os.getpid()))
    lock.flush()
    while True:
        try:
            deliver_pending()
        except (
            httpx.TransportError,
            client.ApiError,
        ) as exc:  # Orchestrator briefly unreachable: keep polling.
            print(f"notifier: {exc}", file=sys.stderr, flush=True)
        time.sleep(POLL_SECONDS)


def deliver_pending() -> None:
    """Attempt one delivery for each due task whose route this machine holds."""
    for task in client.call("GET", "/tasks", params={"delivery": ["pending", "held"]}):
        task_id = task["taskId"]
        route = routes.load(task_id)
        if not route or route["method"] not in SENDERS:
            continue
        codex_route = route["method"] == "codex-queue"
        lock = routes.delivery_lock(task_id) if codex_route else nullcontext((None, True))
        with lock as (receipt, acquired):
            if not acquired:
                continue
            current = client.call("GET", f"/tasks/{task_id}") if codex_route else task
            delivery = current["delivery"]
            turn = current["turn"]
            if turn != task["turn"] or delivery["state"] not in ("pending", "held"):
                continue
            if receipt is not None:
                receipt.seek(0)
            if receipt is not None and f"{turn}\n" in receipt:
                update = {"state": "delivered", "detail": "Returned by agentctl wait"}
            elif delivery.get("retryAt", 0) <= time.time():
                update = attempt(route, current)
            else:
                continue
            client.call("POST", f"/tasks/{task_id}/delivery", json=update | {"turn": turn})


def attempt(route: dict, task: dict) -> dict:
    """Send the task's notification and return the delivery update to record."""
    try:
        SENDERS[route["method"]](route, routes.message(task))
    except routes.Unavailable as exc:
        return {"state": "unavailable", "detail": str(exc)}
    except Exception as exc:  # noqa: BLE001 -- anything else may be transient (asleep, busy, restarting): retry with backoff.
        attempts = task["delivery"].get("attempts", 0) + 1
        return {
            "state": "held" if attempts < MAX_ATTEMPTS else "unavailable",
            "detail": f"{type(exc).__name__}: {exc}",
            "attempts": attempts,
            "retryAt": time.time() + BACKOFF_SECONDS * attempts,
        }
    return {"state": "delivered", "detail": None}
