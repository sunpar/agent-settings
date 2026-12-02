"""Per-harness command builders and output parsers, keyed by runtime name.

Each runner module exposes PERMISSIONS (flags per permission level), OS_SANDBOXED (levels enforced by an
OS sandbox rather than tool-approval rules), command(), and parse_event().
"""

from agent_delegator.runners import claude, codex, muse, opencode

RUNNERS = {"claude": claude, "codex": codex, "opencode": opencode, "muse": muse}
