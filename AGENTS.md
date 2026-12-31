# dev-flow — agent instructions

This is a **public** repository. Everything here is generic and in English: no private data,
names of people, hosts, accounts, incidents or project-specific rules. Those belong to the
projects that use the skill.

- `skills/dev-flow/` is the process skill: `SKILL.md` plus `roles/*.md`. Each fact has one
  owning section; other sections and role files link to it instead of restating it.
- `skills/private-sync/` is a separate skill, installed on its own.
- `skills/fork-tab/` is a separate skill with a script. It names the agents and terminals it works
  with; the ban on such names is for `skills/dev-flow/`.
- No skill depends on another.
- Keep it clear and without filler; prefer moving a detail to the project over adding it.
- Check with `python3 -m unittest discover -s tests` (also runs in CI): line budgets, line width,
  no project, tool or model names, links between files.
- Develop it by its own process: [dev-flow](skills/dev-flow/SKILL.md).
