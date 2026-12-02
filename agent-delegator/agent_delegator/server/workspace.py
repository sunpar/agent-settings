"""Give each delegated task an isolated git worktree and collect what the child changed.

The worktree starts from a snapshot commit: HEAD plus the caller's uncommitted and untracked (non-ignored)
files, built with a temporary index so the caller's own index is untouched. The child's changes are
reported against that snapshot, not HEAD, so the caller's in-progress edits never show up as the child's.
Snapshots do not capture dirty submodule contents or the staged/unstaged split.
"""

import os
import subprocess
import tempfile
from pathlib import Path

AGENT_IDENTITY = {
    "GIT_AUTHOR_NAME": "agentctl",
    "GIT_AUTHOR_EMAIL": "agentctl@localhost",
    "GIT_COMMITTER_NAME": "agentctl",
    "GIT_COMMITTER_EMAIL": "agentctl@localhost",
}


class WorkspaceError(Exception):
    """The requested workspace cannot be prepared."""


def git(*args: str, cwd: Path, env: dict | None = None) -> str:
    """Run git and return its stripped stdout, raising WorkspaceError with git's stderr on failure."""
    proc = subprocess.run(
        ["git", *args], cwd=cwd, env=os.environ | AGENT_IDENTITY | (env or {}), capture_output=True, text=True, check=False
    )
    if proc.returncode:
        raise WorkspaceError(f"git {' '.join(args)}: {proc.stderr.strip()}")
    return proc.stdout.strip()


def prepare(path: Path, task_id: str, isolation: str | None, worktrees: Path) -> dict:
    """Decide where the child runs, creating its worktree when isolated.

    Args:
        path (Path): The delegating session's working directory.
        task_id (str): Task id, used for the branch and worktree names.
        isolation (str | None): "worktree", "none", or None for worktree-if-git.
        worktrees (Path): Directory that holds task worktrees.

    Returns:
        (dict): isolation and cwd, plus repo, head, snapshot, branch, and worktree when isolated.
    """
    path = path.resolve()
    if isolation == "none":
        return {"isolation": "none", "cwd": str(path)}
    try:
        repo = Path(git("rev-parse", "--show-toplevel", cwd=path)).resolve()
    except WorkspaceError:
        if isolation == "worktree":
            raise WorkspaceError(f"{path} is not in a git repository; use isolation 'none'") from None
        return {"isolation": "none", "cwd": str(path)}
    head = git("rev-parse", "HEAD", cwd=repo)
    snapshot = snapshot_commit(repo, head, task_id)
    branch = f"agent/{task_id}"
    worktree = worktrees / task_id
    git("worktree", "add", "--quiet", "-b", branch, str(worktree), snapshot, cwd=repo)
    return {
        "isolation": "worktree",
        "repo": str(repo),
        "head": head,
        "snapshot": snapshot,
        "branch": branch,
        "worktree": str(worktree),
        "cwd": str(worktree / path.relative_to(repo)),
    }


def snapshot_commit(repo: Path, head: str, task_id: str) -> str:
    """Commit HEAD plus uncommitted and untracked files, returning HEAD itself when nothing changed."""
    with tempfile.TemporaryDirectory() as tmp:
        index = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        git("read-tree", head, cwd=repo, env=index)
        git("add", "--all", cwd=repo, env=index)
        tree = git("write-tree", cwd=repo, env=index)
    if tree == git("rev-parse", f"{head}^{{tree}}", cwd=repo):
        return head
    return git("commit-tree", tree, "-p", head, "-m", f"agentctl snapshot for {task_id}", cwd=repo)


def collect(workspace: dict, task_id: str, summary: str | None) -> dict:
    """Commit the child's changes on its task branch and describe them relative to the snapshot.

    Args:
        workspace (dict): What prepare() returned.
        task_id (str): Task id, used in the commit message.
        summary (str | None): The child's one-line summary, used in the commit message.

    Returns:
        (dict): branch, base, commit, and diffstat; empty when the task was not isolated.
    """
    if workspace["isolation"] != "worktree":
        return {}
    worktree = Path(workspace["worktree"])
    if git("status", "--porcelain", cwd=worktree):
        git("add", "--all", cwd=worktree)
        # --no-verify: the user's commit hooks are for their commits, not this bookkeeping one.
        message = f"agentctl {task_id}: {summary or 'delegated changes'}"[:200]
        git("commit", "--quiet", "--no-verify", "-m", message, cwd=worktree)
    return {
        "branch": workspace["branch"],
        "base": workspace["snapshot"],
        "commit": git("rev-parse", "HEAD", cwd=worktree),
        "diffstat": git("diff", "--stat", workspace["snapshot"], "HEAD", cwd=worktree),
    }
