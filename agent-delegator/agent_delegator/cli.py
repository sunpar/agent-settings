"""agentctl: delegate work from this coding-agent session to another harness and get the result back."""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

from agent_delegator import client, paths
from agent_delegator.delivery import claude, notifier, routes

DELIVERY_NOTES = {
    "socket": "The result will be posted into this Claude Code session when the task finishes.",
    "hook": "The result will wake this Claude Code session through the agentctl asyncRewake hook, if installed.",
    "codex-queue": "The result will be queued into this Codex thread when the task finishes.",
    "opencode-inbox": "The result will be queued into this OpenCode session when the task finishes.",
    "none": (
        "This session has no push route. Run `agentctl wait {task_id} --timeout 3600` as a background task if "
        "this harness wakes you when one finishes (Muse Code does); otherwise run it when you need the result."
    ),
}


def main(argv: list[str] | None = None) -> None:
    """Run agentctl."""
    args = build_parser().parse_args(argv)
    try:
        code = args.handler(args)
    except (client.ApiError, httpx.TransportError) as exc:
        sys.exit(f"agentctl: {exc}")
    sys.exit(code or 0)


def delegate(args: argparse.Namespace) -> None:
    """Start a task on another runtime, then wait for it or arrange for its result to come back."""
    instruction = read_prompt(args)
    origin = routes.origin_from_env(os.environ)
    client.ensure_server()
    task = client.call(
        "POST",
        "/tasks",
        json={
            "runtime": args.runtime,
            "model": args.model,
            "effort": args.effort,
            "instruction": instruction,
            "cwd": str(Path(args.cwd).resolve()),
            "isolation": args.isolation,
            "permissions": args.permissions,
            "returnMode": args.mode,
            "origin": origin,
        },
    )
    report_started(task, origin, args)


def send(args: argparse.Namespace) -> None:
    """Continue a finished task's child session with a follow-up instruction."""
    text = read_prompt(args)
    origin = routes.origin_from_env(os.environ)
    client.ensure_server()
    task = client.call(
        "POST", f"/tasks/{args.task_id}/messages", json={"text": text, "returnMode": args.mode}
    )
    report_started(task, origin, args)


def report_started(task: dict, origin: dict, args: argparse.Namespace) -> None:
    """Block until a wait-mode turn ends, or record the return route for a notify-mode turn."""
    if task["returnMode"] == "wait":
        finished = client.wait_for(task["taskId"], args.timeout)
        show(finished | {"waitTimedOut": finished["status"] == "running"})
        return
    route = routes.route_for(origin, os.environ, args.claude_delivery)
    routes.save(task["taskId"], route)
    if route["method"] in notifier.SENDERS:
        client.ensure_notifier()
    note = DELIVERY_NOTES[route["method"]].format(task_id=task["taskId"])
    show(brief(task) | {"deliveryRoute": route["method"], "note": note})


def status(args: argparse.Namespace) -> None:
    """Show one task's state, or recent tasks."""
    if args.task_id:
        show(brief(client.call("GET", f"/tasks/{args.task_id}")))
    else:
        show([brief(task) for task in client.call("GET", "/tasks", params={"limit": args.limit})])


def result(args: argparse.Namespace) -> None:
    """Show a task's full record, including the child's report."""
    show(client.call("GET", f"/tasks/{args.task_id}"))


def wait(args: argparse.Namespace) -> None:
    """Wait for a task's current turn to end and show its full record."""
    deadline = time.monotonic() + args.timeout
    task = client.call("GET", f"/tasks/{args.task_id}")
    task_id = task["taskId"]
    with routes.delivery_lock(task_id, waiting=True, timeout=deadline - time.monotonic()) as (receipt, _):
        task = client.wait_for(task_id, deadline - time.monotonic())
        show(task | {"waitTimedOut": task["status"] == "running"})
        sys.stdout.flush()
        if task["delivery"]["state"] in ("pending", "held"):
            # An append also covers retries if a queue attempt already holds the lock.
            receipt.write(f"{task['turn']}\n")


def cancel(args: argparse.Namespace) -> None:
    """Stop a task's running turn."""
    show(brief(client.call("POST", f"/tasks/{args.task_id}/cancel")))


def runtimes(args: argparse.Namespace) -> None:
    """List runtimes the orchestrator can run and how each enforces permissions."""
    client.ensure_server()
    show(client.call("GET", "/runtimes"))


def serve(args: argparse.Namespace) -> None:
    """Run the orchestrator in the foreground."""
    # Server dependencies load only here: hook-await runs after every Bash call and must start fast.
    import uvicorn

    from agent_delegator.server.app import create_app

    uvicorn.run(
        create_app(paths.ensure_home(), paths.api_token()),
        host=args.host,
        port=args.port,
        log_level="warning",
    )


def run_notifier(args: argparse.Namespace) -> None:
    """Run the local notifier in the foreground."""
    notifier.run()


def hook_await(args: argparse.Namespace) -> int:
    """PostToolUse hook entry point: wake Claude Code with a delegated task's result."""
    return claude.hook_await(json.load(sys.stdin), args.timeout)


def brief(task: dict) -> dict:
    """Return the fields of a task that matter at a glance."""
    keys = ("taskId", "runtime", "status", "outcome", "summary", "progress", "error", "turn")
    return {key: task[key] for key in keys} | {
        "delivery": task["delivery"]["state"],
        "branch": task["workspace"].get("branch"),
    }


def read_prompt(args: argparse.Namespace) -> str:
    """Return the instruction from --prompt-file, the positional words, or stdin."""
    if args.prompt_file:
        text = Path(args.prompt_file).read_text()
    else:
        text = " ".join(args.prompt) or ("" if sys.stdin.isatty() else sys.stdin.read())
    if not text.strip():
        sys.exit("agentctl: give the instruction as arguments, with --prompt-file, or on stdin")
    return text.strip()


def show(value: dict | list) -> None:
    """Print a value as JSON for the calling agent to read."""
    print(json.dumps(value, indent=2))


def build_parser() -> argparse.ArgumentParser:
    """Define agentctl's subcommands."""
    parser = argparse.ArgumentParser(prog="agentctl", description=__doc__)
    commands = parser.add_subparsers(required=True, metavar="command")

    def command(name: str, handler, help: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help, description=help)
        sub.set_defaults(handler=handler)
        return sub

    def add_turn_options(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("prompt", nargs="*", help="instruction text (or use --prompt-file or stdin)")
        sub.add_argument("--prompt-file", help="read the instruction from this file")
        sub.add_argument("--timeout", type=float, default=600, help="seconds to wait in wait mode")
        sub.add_argument(
            "--claude-delivery",
            choices=["socket", "hook"],
            help="how results return to a Claude Code session (default: socket when available)",
        )

    sub = command("delegate", delegate, "Start a task on another runtime.")
    sub.add_argument("--runtime", required=True, help="claude, codex, opencode, or muse")
    sub.add_argument("--model", help="model for the child; default is the runtime's own default")
    sub.add_argument(
        "--effort",
        help="reasoning effort for the child, e.g. low, medium, high; valid levels depend on the runtime "
        "(opencode needs --model); default is the runtime's own default",
    )
    sub.add_argument(
        "--mode", choices=["notify", "wait"], default="notify", help="return mode (default notify)"
    )
    sub.add_argument("--cwd", default=".", help="directory the task is about (default: current)")
    sub.add_argument(
        "--isolation", choices=["worktree", "none"], help="default: worktree inside git repositories"
    )
    sub.add_argument(
        "--permissions", choices=["read-only", "workspace-write", "full"], default="workspace-write"
    )
    add_turn_options(sub)

    sub = command("send", send, "Send a follow-up instruction to a task's child session.")
    sub.add_argument("task_id")
    sub.add_argument("--mode", choices=["notify", "wait"], help="return mode (default: the task's)")
    add_turn_options(sub)

    sub = command("status", status, "Show a task's state, or list recent tasks.")
    sub.add_argument("task_id", nargs="?")
    sub.add_argument("--limit", type=int, default=20)

    command("result", result, "Show a task's full record and report.").add_argument("task_id")

    sub = command("wait", wait, "Wait for a task's current turn to finish.")
    sub.add_argument("task_id")
    sub.add_argument("--timeout", type=float, default=600)

    command("cancel", cancel, "Stop a task's running turn.").add_argument("task_id")
    command("runtimes", runtimes, "List available runtimes.")

    sub = command("serve", serve, "Run the orchestrator (started automatically for local use).")
    sub.add_argument("--host", default="127.0.0.1")
    sub.add_argument("--port", type=int, default=8765)

    command("notifier", run_notifier, "Run the local result notifier (started automatically).")

    sub = command("hook-await", hook_await, "Claude Code asyncRewake hook: wake the session with a result.")
    sub.add_argument("--timeout", type=float, default=3600, help="the hook's configured timeout in seconds")
    return parser


if __name__ == "__main__":
    main()
