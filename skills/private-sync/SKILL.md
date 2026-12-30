---
name: private-sync
description: "Use before changing files in private/, the project's private repository, and when the operator asks to sync, commit or push it."
---

# Private sync

`private/` is a separate Git repository inside the project, ignored by the project itself.

Follow [What goes where](#what-goes-where) whenever you write to `private/`. Do not commit to its
default branch on your own initiative: run the [sync](#sync) when the operator asks for it.

**Before any Git command in `private/`**, from the project root:
`git -C private rev-parse --show-toplevel` must print the path of `private/` itself, and
`git -C private remote` must print a remote. Otherwise say what is missing and stop: without its
own repository there, Git acts on the project's repository and could publish to it. Do not create
the repository or the remote yourself.

## What goes where

**Rules go through a pull request, working material through the sync.**

- **Rules** tell agents how to work: `AGENTS.md`, other instructions, the task format,
  configuration, scripts used as tools. Commit a change to its own branch and open a pull request
  in the private repository; merge it with the operator's consent.
- **Working material** comes from doing tasks: task files, state, drafts, reports, collected data
  and the scripts that produce them. Agents write it in place and leave it uncommitted. It is
  already agreed with the operator, whoever left it, so the sync commits all of it without asking.

A path that could be either is a rule. Leave uncommitted changes of others as they are.
`private/AGENTS.md` links here and adds only what differs in the project, such as the paths of
each kind.

Other sessions share the main checkout's `private/`, so never switch its branch. Make a rule
branch in a separate worktree: `git -C private fetch`, then
`git -C private worktree add -b BRANCH DIR origin/DEFAULT`, with DIR outside the project.

## Sync

1. Run `git -C private fetch`, then `git -C private status -sb --untracked-files=all`. If the
   current branch is not the default one, or a merge or rebase is in progress, stop and report.
2. If the branch is behind, restore each changed tracked path that already equals the remote, such
   as a rule merged from its pull request: when `git -C private diff --quiet origin/DEFAULT -- PATH`
   succeeds, run `git -C private restore --staged --worktree -- PATH`. The pull brings it back.
3. Sort every other uncommitted path, deletions included, into rules and working material. Leave
   out and report a file that seems to hold a secret, and build output.
4. Commit the working material by explicit paths: `git -C private add -- PATH...`, except for
   deletions that are already staged, then `git -C private commit -m SUBJECT -- PATH...`; never
   `add -A` or `commit -a`. The subject says what changed in substance. Separate unrelated tasks
   into commits where that is easy.
5. If the branch is behind, run `git -C private pull --rebase --no-autostash`. Any changed tracked
   path left blocks it: report the path and stop. On a conflict, abort the rebase and ask.
6. Look at `git -C private log --stat origin/DEFAULT..`. Commits made earlier by others go along,
   but ask before pushing one that changes a rule. Run `git -C private push`; if it is rejected,
   ask.
7. Report what was pushed and what was left. For each uncommitted rule, say in one line what it
   changes and offer a pull request.

Never force-push, rewrite pushed history, or stash, move or discard a path to make the sync work.

Removing a project worktree deletes its `private/` without a warning. First move its uncommitted
changes to the main checkout's `private/` and push its local commits, rules on their own branch.
