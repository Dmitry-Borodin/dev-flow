---
name: private-sync
description: "Use before changing files in private/, the project's private repository, and when the operator asks to sync, commit or push it."
---

# Private sync

`private/` is a separate Git repository inside the project, ignored by the project itself. Before
using Git there, make sure it really is its own repository with a remote. If not, say so and stop:
in a plain folder Git acts on the project's repository and could publish to it.

## What goes where

- **Rules** tell agents how to work: `AGENTS.md`, other instructions, the task format,
  configuration, tools. They change through a pull request in the private repository, merged with
  the operator's consent. When in doubt, it is a rule.
- **Working material** comes from doing tasks: task files, state, drafts, reports, data and the
  scripts behind them. Write it in place and leave it uncommitted. It is already agreed with the
  operator, whoever left it.

Do not commit to the default branch on your own initiative; the operator asks for the sync.
Other sessions share the main checkout's `private/`: do not switch its branch, make rule branches
in a separate worktree, and leave uncommitted changes of others as they are.

`private/AGENTS.md` links here and adds only what differs in the project.

## Sync

Commit all working material to the default branch, rebase on the remote and push. Watch for:

- **Rules** left uncommitted, or in commits not pushed yet: do not push them; offer a pull request.
- **A rule already merged** that is still uncommitted here blocks the rebase. If it equals the
  remote version, restore the file and go on.
- **Secrets and build output:** leave them out and report them.
- **Anything unexpected,** such as another branch, a conflict or a rejected push: stop and ask.
  Never force-push, stash or discard to get the sync through.

Finish with what was pushed and what was left.

Removing a project worktree silently deletes its `private/`: first save its changes and unpushed
commits.
