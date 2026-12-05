# dev-flow

A short, generic developer process skill: task, plan, delegation, review, pull request, merge,
and syncing tasks and instructions. A project may declare what stands behind its terms.
`skills/dev-flow/roles/` holds the briefs for each role: coordinator, developer, reviewer,
observer, describer and design consult. `skills/dev-flow/models.md` names the model for each
role; overrides go in the project instructions or a local file in the skill's install scope.
Some native subagent tools take a worker's compact limit in its role definition; others cannot
set one per worker, and the worker inherits the parent session's.

## Install

From the repository root:

```sh
mkdir -p ~/.claude/skills ~/.agents/skills
ln -s "$PWD/skills/dev-flow" ~/.claude/skills/dev-flow   # Claude Code
ln -s "$PWD/skills/dev-flow" ~/.agents/skills/dev-flow   # Codex
```

For Claude Code's native developer and reviewer agents, also link the definitions:

```sh
mkdir -p ~/.claude/agents
ln -s "$PWD"/agents/*.md ~/.claude/agents/
```

OpenCode may already read these directories; add a link to its own skills directory only if not.

## Configure a project

Once installed, the skill applies to every development task. To override a default, declare its
parameter in the project instructions; the top of [SKILL.md](skills/dev-flow/SKILL.md) lists them.

`python3 -m unittest discover -s tests` checks the skill's structure.
