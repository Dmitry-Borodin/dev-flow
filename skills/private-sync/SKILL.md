---
name: private-sync
description: "Manual only: run when the operator explicitly invokes it; never invoke on your own. Commit and push the working material in private/, the project's private repository."
disable-model-invocation: true
---

# Private sync

`private/` is a separate Git repository inside the project, ignored by the project itself.

Run the [steps](#steps) only when the operator invokes this skill: never after edits, at handoff
or before removing a worktree. Agents follow [What goes where](#what-goes-where) whenever they
write to `private/`.

## What goes where

**Rules go through a pull request, working material through this skill.**

- **Rules** tell agents how to work: `AGENTS.md`, other instructions, the task format, scripts,
  configuration. A change is a branch and a pull request in the private repository, merged with
  the operator's consent. This skill never commits it.
- **Working material** comes from doing tasks: task files, state, drafts, reports, collected data.
  Agents write it in place and leave it uncommitted. It is already agreed with the operator,
  whoever left it, so this skill commits all of it without asking.

A path that could be either is a rule. Leave uncommitted changes of others as they are.
`private/AGENTS.md` links here and adds only what differs in the project, such as the paths of
each kind.

## Steps

Run every command from the project root.

1. Check that `private/.git` exists and `git -C private remote` prints a remote. If not, there is
   nothing to sync: say which one is missing, change nothing and stop. Without its own `.git`,
   `git -C private` acts on the project's repository and could publish to it. Never create the
   private repository or its remote yourself.
2. Run `git -C private fetch`, then `git -C private status -sb --untracked-files=all`. If the
   current branch is not the default one, or a merge or rebase is in progress, stop and report.
3. Sort every uncommitted path, deletions included, into rules and working material. Leave out
   and report a file that seems to hold a secret, and build output.
4. Commit the working material by explicit paths: `git -C private add -- PATH...`, then
   `git -C private commit -m SUBJECT -- PATH...`; never `add -A` or `commit -a`. The subject says
   what changed in substance. Separate unrelated tasks into commits where that is easy.
5. If the branch is behind, run `git -C private pull --rebase --no-autostash`; when uncommitted
   paths block it, stop and report. On a conflict, abort the rebase and ask. Then run
   `git -C private push`; local commits made earlier by others go along. If it is rejected, ask.
6. Report what was pushed and what was left. For each uncommitted rule, say in one line what it
   changes and offer a pull request.

Never force-push, rewrite pushed history, or stash, move or discard a path to make the sync work.

Removing a worktree deletes its `private/` without a warning, unpushed commits included. Move its
changes to the main checkout's `private/` first.
