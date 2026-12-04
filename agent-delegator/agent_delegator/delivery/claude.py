"""Deliver results into a Claude Code session: its messaging socket, or an asyncRewake hook.

The socket takes newline-delimited JSON: an auth line with the session's CLAUDE_CODE_MESSAGING_TOKEN, then a
user message, which starts a new turn if the session is idle. The hook alternative runs `agentctl
hook-await` after each Bash call; exiting 2 makes Claude Code wake the session with the hook's stderr.
"""

import json
import re
import socket
import sys
from pathlib import Path

from agent_delegator import client
from agent_delegator.delivery import routes

DELEGATING_COMMAND = re.compile(r"\bagentctl\s+(delegate|send)\b")
TASK_ID = re.compile(r"\btask-[0-9a-f]{8}\b")
HOOK_MARGIN_SECONDS = 60


def send(route: dict, text: str) -> None:
    """Post text into the session's inbox socket.

    Args:
        route (dict): A Claude route with socket and token.
        text (str): The message.
    """
    path = route.get("socket")
    if not path or not Path(path).exists():
        raise routes.Unavailable(
            f"Claude session {route['sessionId']} has no messaging socket; it has likely closed"
        )
    lines = [{"type": "user", "message": {"role": "user", "content": text}}]
    if route.get("token"):
        lines.insert(0, {"type": "auth", "token": route["token"]})
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(10)
        try:
            sock.connect(path)
        except ConnectionRefusedError:
            raise routes.Unavailable(
                f"Claude session {route['sessionId']} is not listening on {path}"
            ) from None
        sock.sendall("".join(json.dumps(line) + "\n" for line in lines).encode())


def hook_await(hook_input: dict, timeout: float) -> int:
    """Wait for the task a Bash call started and wake Claude with its result.

    Args:
        hook_input (dict): The PostToolUse hook payload.
        timeout (float): The hook's configured timeout in seconds.

    Returns:
        (int): 2 to wake the session with the result on stderr, 0 to do nothing.
    """
    if not DELEGATING_COMMAND.search(hook_input.get("tool_input", {}).get("command", "")):
        return 0
    found = TASK_ID.search(json.dumps(hook_input.get("tool_response", "")))
    route = found and routes.load(found.group())
    if not route or route["method"] != "hook":
        return 0
    task_id = found.group()
    task = client.wait_for(task_id, timeout - HOOK_MARGIN_SECONDS)
    if task["status"] == "running":
        # Claude Code is about to kill this hook; hand the task to the notifier if the session has a socket.
        if route.get("socket"):
            routes.save(task_id, route | {"method": "socket"})
            client.ensure_notifier()
        return 0
    try:
        client.call("POST", f"/tasks/{task_id}/delivery", json={"state": "delivered", "expect": ["pending"]})
    except client.ApiError:
        return 0  # Not pending: a wait-mode task, or another waiter already delivered it.
    print(routes.message(task), file=sys.stderr)
    return 2
