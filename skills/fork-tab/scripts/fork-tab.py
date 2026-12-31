#!/usr/bin/env python3
"""Open a copy of the current conversation in a new tab.

Usage: fork-tab.py claude [plan] | codex, with the session's directory in the first line of the
input and the copy's first prompt, if any, after it. "plan" starts the copy in plan mode.
"""
import json
import os
import re
import shutil
import subprocess
import sys

SESSION_VARIABLES = {"claude": "CLAUDE_CODE_SESSION_ID", "codex": "CODEX_THREAD_ID"}
SESSION_ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
# A tmux or Herdr server that an agent started has these, and a copy would pass for its child.
PARENT_MARKERS = (
    "CLAUDECODE", "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_CODE_EXECPATH", "CLAUDE_CODE_MESSAGING_SOCKET", "CLAUDE_CODE_MESSAGING_TOKEN",
    "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_EFFORT", "CLAUDE_PID", "CODEX_CI", "CODEX_SESSION_ID",
    "CODEX_THREAD_ID",
)
UNKNOWN_ANSWER = "the terminal program gave an unknown answer, so look for the tab first"
UNKNOWN_TERMINAL = ("cannot tell which terminal this is, because Codex's shared server mixes them "
                    "up; codex --no-daemon does not")
TIMEOUT = 30


class Failure(Exception):
    pass


def run(*command):
    name = os.path.basename(command[0])
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                errors="replace", timeout=TIMEOUT)
    except OSError as error:
        raise Failure(f"cannot run {name}: {error.strerror}") from None
    except subprocess.TimeoutExpired:
        raise Failure(f"{name} gave no answer in {TIMEOUT} s, so look for the tab first") from None
    if result.returncode:
        reason = result.stderr.strip() or result.stdout
        try:
            reason = json.loads(reason)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            pass
        reason = " ".join(str(reason).split())[:500].rstrip(".")
        raise Failure(f"{name} failed: {reason or f'exit {result.returncode}'}")
    return result.stdout


def run_json(*command):
    return json.loads(run(*command))


def shell_line(command):
    """Quote for sh, zsh and fish; fish reads a backslash inside single quotes as an escape."""
    def quote(text):
        if re.fullmatch(r"[\w./:-]+", text, re.ASCII):
            return text
        return "'" + re.sub(r"['\\]+", lambda special: "'\"" + special[0].replace("\\", r"\\")
                            + "\"'", text) + "'"
    return " ".join(map(quote, command))


def line_in(directory, command):
    return f"cd {shell_line([directory])} && {shell_line(command)}"


def copy_command(agent, session, directory, task, plan):
    if agent == "claude":
        command = ["claude", "--resume", session, "--fork-session"]
        # Resuming restores the model but not the effort.
        if os.environ.get("CLAUDE_EFFORT"):
            command += ["--effort", os.environ["CLAUDE_EFFORT"]]
        if plan:
            command += ["--permission-mode", "plan"]
    else:
        # On the shared server, commands of the copy would see the variables of another pane.
        command = ["codex", "fork", "--no-daemon", "-C", directory, session]
    return command + (["--", task] if task else [])


def program(command):
    """The command for a server that runs it without a shell and with an environment of its own."""
    path = shutil.which(command[0])
    if not path:
        raise Failure(f"{command[0]} is not on PATH")
    return ["env", *(part for name in PARENT_MARKERS for part in ("-u", name)), path, *command[1:]]


def inside(directory, parent):
    parent = os.path.realpath(parent)
    return os.path.commonpath([os.path.realpath(directory), parent]) == parent


def own_terminal(agent, named, directory, terminals):
    """The terminal to open the tab beside; terminals maps each candidate to its directory.

    Codex's shared server can give a command the variables of another pane. Then the only other
    Codex terminal in the session's directory is this one; more than one is no answer.
    """
    def here(terminal):
        return os.path.realpath(terminals[terminal]) == os.path.realpath(directory)
    if agent == "claude" or named in terminals and here(named):
        return named
    found = [terminal for terminal in terminals if here(terminal)]
    if len(found) != 1:
        raise Failure(UNKNOWN_TERMINAL)
    return found[0]


def open_tmux(agent, command, directory):
    pane = os.environ["TMUX_PANE"]
    rows = [line.split("\t", 3) for line in run(
        "tmux", "list-panes", "-a", "-F",
        "#{pane_id}\t#{window_id}\t#{pane_current_command}\t#{pane_current_path}").splitlines()]
    windows = {row[0]: row[1] for row in rows}
    own = own_terminal(agent, pane, directory, {
        row[0]: row[3] for row in rows if row[0] == pane or row[2] == agent})
    if own not in windows:
        raise Failure(f"tmux has no pane {own}")
    # tmux expands # in the directory and takes a semicolon that ends an argument for its own.
    window = ["new-window", "-d", "-a", "-t", windows[own], "-n", "fork",
              "-c", directory.replace("#", "##"), *program(command)]
    run("tmux", *(re.sub(";$", r"\;", part) for part in window))
    return "tmux window"


def open_orca(agent, command, directory, title):
    orca = os.environ.get("ORCA_CLI_COMMAND")
    if not orca:
        raise Failure("ORCA_CLI_COMMAND is not set")
    terminal = run_json(orca, "terminal", "show", "--terminal", os.environ["ORCA_TERMINAL_HANDLE"],
                        "--json")["result"]["terminal"]
    if agent == "codex" and not inside(directory, terminal["worktreePath"]):
        raise Failure(UNKNOWN_TERMINAL)
    line = shell_line(command)
    # The tab starts in the root of the worktree. Codex has -C; for Claude Code only this helps, but
    # some versions of Orca add their plugin only to a line that starts with "claude".
    if agent == "claude" and os.path.realpath(directory) != os.path.realpath(
            terminal["worktreePath"]):
        line = line_in(directory, command)
    # The surface "background" and its warning are normal: the tab is there all the same.
    answer = run_json(orca, "terminal", "create", "--worktree", "id:" + terminal["worktreeId"],
                      "--title", title, "--command", line, "--json")
    if not (answer["ok"] and answer["result"]["terminal"]["handle"]):
        raise Failure(UNKNOWN_ANSWER)
    return "Orca tab"


def open_herdr(agent, command, directory):
    named = os.environ["HC_TERMINAL_ID"]
    candidates = [named]
    if agent == "codex":
        candidates = [row["address"] for row in run_json("hc", "ls", "--json")["terminals"]
                      if row["address"] == named or row.get("agent") == agent]
    records = {address: run_json("hc", "get", address, "--json") for address in candidates}
    folders = {address: (record.get("foreground") or record)["cwd"]
               for address, record in records.items()}
    own = own_terminal(agent, named, directory, folders)
    space = (records[own].get("labels") or {}).get("herdr.space")
    if not space:
        raise Failure("this Herdr terminal is not in a space of the window")
    # Without the label herdr.tab the window makes a new tab; with it, a pane in that tab.
    answer = run_json("hc", "run", "--bg", "--json", "--no-parent", "--outlive-parent",
                      "--no-notify", "--cwd", directory, "--label", f"herdr.space={space}", "--",
                      *program(command))
    if not answer["address"]:
        raise Failure(UNKNOWN_ANSWER)
    return "Herdr tab"


def open_tab(agent, command, directory, title):
    # A chat keeps what its server started with, so nothing else here says where it is.
    if os.environ.get("ORCA_STRUCTURED_SESSION") or os.environ.get("ORCA_AGENT_SESSION_ID"):
        raise Failure("this is an Orca chat, which has no terminal; type /fork in the chat (Orca "
                      "1.4.254 or later)")
    # Every terminal sets TERM_PROGRAM anew, and a nested one keeps the variables of the outer.
    # For agent teams Orca drops it and sets TMUX_PANE for a stand-in of tmux that only splits.
    terminal = os.environ.get("TERM_PROGRAM", "")
    if terminal == "tmux" and os.environ.get("TMUX_PANE"):
        return open_tmux(agent, command, directory)
    if terminal in ("Orca", "") and os.environ.get("ORCA_TERMINAL_HANDLE"):
        return open_orca(agent, command, directory, title)
    if terminal == "ghostty" and os.environ.get("HC_TERMINAL_ID"):  # Herdr's own value
        return open_herdr(agent, command, directory)
    raise Failure("this is not a terminal of Orca, Herdr or tmux")


def main():
    if sys.argv[1:] not in (["claude"], ["claude", "plan"], ["codex"]):
        raise SystemExit(__doc__)
    agent, plan = sys.argv[1], "plan" in sys.argv
    directory, _, task = sys.stdin.read().partition("\n")
    task = task.strip("\n")
    if not os.path.isdir(directory):
        print(f"No tab opened: the first line of the input is not a directory: {directory}")
        return 1
    directory = os.path.abspath(directory)
    variable = SESSION_VARIABLES[agent]
    session = os.environ.get(variable, "")
    if not SESSION_ID.fullmatch(session):
        print(f"No tab opened: {variable} holds no session id, so there is nothing to copy.")
        return 1
    command = copy_command(agent, session, directory, task, plan)
    title = " ".join(["Fork:", *task.split()])[:40] if task else "Fork"
    try:
        place = open_tab(agent, command, directory, title)
    except (Failure, LookupError, TypeError, ValueError) as error:
        reason = error if isinstance(error, Failure) else UNKNOWN_ANSWER
        print(f"No tab opened: {reason}.\nTo open the copy by hand:\n{line_in(directory, command)}")
        return 1
    print(f"Opened a copy of this conversation in a new {place}. "
          f"Both sessions work in {directory}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
