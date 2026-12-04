"""Deliver results into an OpenCode session through its background service's inbox."""

import json
import subprocess


def send(route: dict, text: str) -> None:
    """Queue text as a prompt on the origin session, raising RuntimeError if the service refuses it."""
    proc = subprocess.run(
        [
            "opencode",
            "api",
            "POST",
            f"/api/session/{route['sessionId']}/prompt",
            "--data",
            json.dumps({"text": text, "delivery": "queue"}),
        ],
        check=False,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode:
        raise RuntimeError(
            proc.stderr.strip() or proc.stdout.strip() or f"opencode api exited {proc.returncode}"
        )
