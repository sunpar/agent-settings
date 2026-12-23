---
name: cleanup-round
description: Find the junk files AI tools left on this computer, list them with the GB each would free, and delete them once the user gives the order. Also audits development worktrees and cleans up authorized branches, caches or idle sessions while preserving active work and evidence. Use when the user asks to find AI junk, free up disk space, or clean up worktrees.
---

# Clean up development resources

## Default run

When invoked with no arguments, or with a general request to find AI-tool junk or free up space, do this:

1. Find the junk files AI tools have left anywhere on the computer, including finished worktrees. Leave branches and sessions alone unless the user asks for them.
2. List the folders by absolute path, biggest first, and total the GB the user would get back.
3. Keep anything still in use, and say what was kept and why.
4. Stop and wait for the user's order. Delete nothing before it.
5. On the order, delete everything on the junk list that is still unused, then report the free space gained. Items listed as the user's call need the user to include them in the order.

Arguments or a narrower request replace the matching parts of this run. The sections below say how to do each step.

## Scope

Match the requested scope and mode. A disk-usage audit is read-only. A whole development cleanup can cover worktrees, branches, caches, temporary files and idle sessions; a request for one category does not authorize the others. Carry forward explicit exclusions, such as a backup, dataset, volume or active project. Cleanup alone does not authorize integrating code, retiring research data, or deleting remote branches.

Use the host’s actual storage locations. For a machine-wide AI cleanup, rank top-level directories by allocated size and follow the largest relevant children across system and per-user temp directories, OS Trash, plugin trash, agent state and artifact stores, app caches and logs, and project or task folders. Inspect contents to identify tool-created scratch even when names lack an agent prefix. Leave unrelated personal files in place.

## Inventory disk use and activity

List exact absolute paths largest first, with the reason each qualifies, its allocated size, and a GB subtotal for each group. Estimate from allocated blocks (e.g. `du -sk`), excluding overlapping trees and hard-linked blocks still referenced outside the selection. Shared APFS blocks can reduce the gain, so when a candidate shares blocks with files that stay (cloned `node_modules`, for example), give both its listed size and the smaller amount deletion would free, and total the latter. Separate removable paths from those that need the user's call, and identify large candidates kept, each with its reason. Measure free space on the same volume with `df -k` immediately before and after removal. Report the difference separately from the estimate and mention concurrent activity when it affects attribution.

Inventory registered checkouts with `git worktree list --porcelain`. For a machine-wide request, discover repositories across current projects, agent worktree roots and old task folders, then deduplicate by Git common directory. Count existing linked worktrees separately from primary checkouts, missing registrations and restored archive folders whose `.git` pointers no longer work. Do not treat broken pointers as permission to delete recovery data.

Use available session tools and process inspection to establish ownership. Check working directories, open files and relevant command arguments (`lsof` and `ps` where available), without exposing secrets in the report. A task can run from its primary checkout while editing several worktrees. Protect its active checkouts and still-needed evidence, not just its listed working directory. Keep the current session, locked worktrees and tool-managed spares. If activity cannot be determined, leave the affected candidate and explain the uncertainty.

Search each scratch candidate for nested checkouts with `find <dir> -name .git` over the whole tree, because a registered worktree or full clone can sit below its top level. If the scan fails, retain the candidate. List nested checkouts as their own targets and remove registered worktrees with Git before deleting their parent. Retain the parent while any nested checkout is kept, unapproved or not yet removed. Classify the checkouts as in "Establish what is integrated". In agent state folders, keep chat history and live databases. When a folder name carries an issue or PR number, check that item's state: a closed item with no live reference is removable once its unique files pass "Preserve files outside Git before removal", and an open one goes to the user. Evidence, receipts and snapshots left by earlier cleanup rounds are candidates too; list them as the user's call.

## Establish what is integrated

Find the authoritative repository and its actual default branch. An old task clone may have stale local `main`, no remote, or a retired hosting URL. Check the current canonical repository before classifying its work. During authorized cleanup, fetch without automatically pruning references; during a preview, use read-only remote queries and label stale local evidence. On GitHub, use `gh` for repository and pull-request information.

Classify each exact worktree HEAD using commands and evidence recorded in a decision ledger:

- **Integrated:** HEAD is an ancestor of the current default branch, or is contained in the recorded head of a merged PR. The latter handles squash merges. Inspect diffs when commits were selectively ported; an empty `git cherry` result alone does not account for merge commits or prove equivalence.
- **Reviewed as superseded or partially integrated:** use a prior authorized review only if its source HEAD still matches. Record where useful changes landed and why the rest was rejected. This is a separate disposition, not a claim that the entire branch merged.
- **Retain:** useful unmerged work, local changes, active use, open PRs, or missing evidence. A deleted upstream, branch name, age, or clean status is not integration proof.

If the user separately requests evaluation or completion, compare the remaining behavior with current main before merging old stacks. Complete useful missing work through the requested review, test and merge workflow. Keep rejected experiment history; do not reintroduce a failed model or obsolete default merely to make its branch mergeable. Cleanup can then remove an explicitly retired checkout while retaining its commits in a branch or tag. Anchor detached commits before removing their last checkout.

## Preserve files outside Git before removal

Inspect tracked and staged changes, untracked files, and ignored files. Use `git status --porcelain=v1 --untracked-files=all`, `git diff HEAD`, and `git ls-files --others --ignored --exclude-standard -z`. Clean Git status can coexist with valuable databases, saves, raw inputs, reports, screenshots or verification logs. Keep unique local source changes unless their disposition is separately authorized.

Compare duplicate trees by relative path, entry type, symlink target and file content hash. Keep a verified copy outside every removal target and recheck it before deletion. Exports with different source files can still contain identical data subtrees or rebuildable virtual environments. Select those children individually. Treat changing databases as snapshots rather than durable duplicate copies.

For an otherwise removable worktree, preserve needed ignored files in an archive outside all removal targets. Include the complete state needed for restoration, such as a database and its WAL/SHM companions, only when no writer is active. Record original paths, HEAD, retained Git refs, file inventory, sizes, permissions, symlink targets and SHA256 hashes. Preserve symlinks as links; do not follow them into unrelated data. Protect archives containing private configuration with appropriate local permissions.

Verify the archive by reading its members and comparing their contents with the manifest. Verify source files and inventory remain unchanged immediately before deletion. If files change, a copy fails, a writer appears, or verification is incomplete, retain the source. Merely creating a tarball is not sufficient. Keep the archive manifest and cleanup receipt after removing the checkout.

## Retire datasets only when requested

When explicitly replacing bulky experiment data with summaries, first preserve the question, motivation, code and input identities, settings and seeds, results, failed or negative outcomes, limitations and lessons. Use repository results and relevant agent-session records; distinguish observed findings from later interpretation. Retain compact evidence and explain which reruns become impossible after raw-data deletion. If the user requests repository publication, verify that the preservation record reached the requested committed or merged state before deleting the authorized data. A worktree cleanup request alone does not authorize this tradeoff.

## Clean other authorized resources

Look for discarded simulator or browser test runs, nested dependency installs, rotated logs, retired plugin copies and superseded CLI binaries. Verify ownership and reproducibility or evidence of deliberate discard. Resolve current executable links, plugin registrations, active-run pointers and the browser versions installed tools pin. Preserve unique scripts, recovery evidence, browser profiles, session databases, named volumes and active updates. Prefer the owning tool’s cleanup command when its scope matches the approved paths. Check Docker, package stores and browser downloads only within scope.

Archive idle sessions only when session cleanup is in scope and the agent application supports it. Keep current, pinned or running sessions, reminders and sessions associated with open PRs. Preserve session data and report application refusals. Archiving a chat and removing its worktree are separate actions.

## Recheck, execute and report

Unless the user already approved the exact paths, stop after the inventory and wait for that approval. A preview must not fetch, prune references, create archives, archive sessions or delete files. On approval, recheck the listed paths and their activity. Delete only eligible exact entries, keep new arrivals in shared trash or temp directories, and record paths already absent separately from removals. For checkouts, also recheck HEAD, local changes, locks, ignored-file inventory, archive integrity and open PRs immediately before each removal. If the candidate changed, reclassify it. Use `git worktree remove` without force unless the user approved discarding that worktree's listed changes; report other refusals instead of bypassing them. Stashes live in the common Git directory and survive linked-worktree removal. Before deleting a folder that holds a whole clone, preserve its stashes and unpushed refs outside the removal target or retain it. Retain a clone while any worktree outside the target still uses its Git directory.

Worktree removal does not require branch deletion. When branch cleanup is also in scope, keep checked-out, default and protected branches and branches used as an open PR's head or base. Prefer safe local deletion. Before force-deleting a squash-merged local branch, prove its exact tip is included in the merged PR. Remote branch deletion requires explicit authorization covering the branch, a verified remote tip and merged PR, and a lease or equivalent concurrency check. Do not delete other people's branches without explicit authorization.

Keep an action receipt with source paths and HEADs, classification evidence and commands, archive locations and hashes, actual removal commands, failures and reasons for retention. Recount with `git worktree list --porcelain`; verify removed paths are absent and retained history refs still contain their commits. Report linked-worktree counts by repository, measured free-space change, archive size, and remaining active or unique work. State whether primary checkouts, stale registrations and archive copies are excluded from the count.
