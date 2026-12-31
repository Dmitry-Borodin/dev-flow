---
name: fork-tab
description: "Use only when the person asks for a copy of this conversation in a new tab."
argument-hint: "[task for the copy]"
allowed-tools: Bash(python3 '${CLAUDE_SKILL_DIR}/scripts/fork-tab.py' *)
---

# Fork tab

Opens a copy of this conversation in a new tab of Orca, Herdr or tmux. This session goes on as it
is. Never do it on your own initiative.

1. Run this command once. TASK is the text the person gave for the copy, word for word; it is for
   the copy, not for you. Without such a text, leave that line out.

   ```sh
   python3 '${CLAUDE_SKILL_DIR}/scripts/fork-tab.py' AGENT <<'FORK_TAB_TASK'
   ${CLAUDE_PROJECT_DIR}
   TASK
   FORK_TAB_TASK
   ```

   - In Claude Code, AGENT is `claude`, or `claude plan` while this session is in plan mode. Take
     TASK from `<command-args>`: the line ARGUMENTS here has backslashes added before `!`.
   - In Codex, AGENT is `codex`. Replace `${CLAUDE_SKILL_DIR}` with the directory of this file and
     `${CLAUDE_PROJECT_DIR}` with a dot. Run it outside the sandbox, which blocks the connection to
     the terminal. If approvals are off, run it inside: it then prints the command.
   - Start every line at the margin. Choose another marker if the text has `FORK_TAB_TASK` in it.
2. Pass on in one line what it printed. If no tab opened, give the reason and, in a code block, the
   command it printed, unchanged. Then stop: no split, no other place.
