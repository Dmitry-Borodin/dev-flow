# dev-flow

A short, generic developer process skill: task, plan, delegation, review, pull request, merge,
and syncing tasks and instructions. A project may declare what stands behind its terms.
`skills/dev-flow/roles/` holds the briefs for each role: coordinator, developer, reviewer,
observer, describer and design consult. `skills/dev-flow/models.md` names the model for each
role; overrides go in the project instructions or a local file in the skill's install scope.
Some native subagent tools take a worker's compact limit in its role definition; others cannot
set one per worker, and the worker inherits the parent session's.

The repository also holds [private-sync](skills/private-sync/SKILL.md), a separate skill for
projects that keep task files and agent rules in a private repository at `private/`. Neither skill
needs the other.

## Install

Each skill is one link per agent; link only those you want. From the repository root:

```sh
mkdir -p ~/.claude/skills ~/.agents/skills
ln -s "$PWD/skills/dev-flow" ~/.claude/skills/dev-flow   # Claude Code
ln -s "$PWD/skills/dev-flow" ~/.agents/skills/dev-flow   # Codex

ln -s "$PWD/skills/private-sync" ~/.claude/skills/private-sync
ln -s "$PWD/skills/private-sync" ~/.agents/skills/private-sync
```

To turn a skill off, remove its links.

For Claude Code's native developer and reviewer agents, also link the definitions:

```sh
mkdir -p ~/.claude/agents
ln -s "$PWD"/agents/*.md ~/.claude/agents/
```

OpenCode may already read these directories; add a link to its own skills directory only if not.

## Configure a project

Once installed, dev-flow applies to every development task. To override a default, declare its
parameter in the project instructions; the top of [SKILL.md](skills/dev-flow/SKILL.md) lists them.

### Private repository

Optional: without one, do not install private-sync; dev-flow keeps tasks in the project itself.
To use one, clone the private repository into `private/`, add `private/` to the project's `.gitignore` and
put this in the project instructions:

```markdown
If `private/AGENTS.md` exists, read and follow it as well. Before writing to `private/`, read
[what goes where](https://github.com/Dmitry-Borodin/dev-flow/blob/master/skills/private-sync/SKILL.md#what-goes-where).
The operator runs the private-sync skill; agents never invoke it on their own.
```

The rules for `private/` live only in the skill; do not copy them into projects.

`python3 -m unittest discover -s tests` checks the structure of the skills.
