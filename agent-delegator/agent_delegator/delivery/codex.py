"""Deliver results into a Codex thread with `codex queue`, which Codex drains into the thread's next turn."""

import subprocess


def send(route: dict, text: str) -> None:
    """Queue text for the origin thread, raising RuntimeError if codex refuses it."""
    proc = subprocess.run(
        ["codex", "queue", "--thread", route["sessionId"], "--message", text],
        check=False,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode:
        raise RuntimeError(
            proc.stderr.strip() or proc.stdout.strip() or f"codex queue exited {proc.returncode}"
        )
