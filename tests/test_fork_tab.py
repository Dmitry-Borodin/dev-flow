"""Checks for skills/fork-tab/scripts/fork-tab.py with stand-ins for orca, hc and tmux."""
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "fork-tab" / "scripts" / "fork-tab.py"
SESSION = "0123abcd-0000-4000-8000-00000000cafe"
OTHER = "0123abcd-0000-4000-8000-00000000beef"
TASK = "--check \"it's\" $HOME `id` back\\slash \\' !!\n\n\tthen #(id) report;"
# Records its arguments and answers from answers.json: the first key that starts the command line.
FAKE = """#!{python}
import json, sys
from pathlib import Path
home, name = Path({home!r}), Path(sys.argv[0]).name
with open(home / "calls", "a") as calls:
    calls.write(json.dumps([name, *sys.argv[1:]]) + "\\n")
(home / "cwd").write_text(str(Path.cwd()))
line = " ".join([name, *sys.argv[1:]])
for start, (status, text) in json.loads((home / "answers.json").read_text()).items():
    if line.startswith(start):
        print(text)
        sys.exit(status)
sys.exit(9)
"""


def orca_terminal(path):
    return [0, json.dumps({"ok": True, "result": {"terminal": {
        "handle": "term_1", "worktreeId": f"repo::{path}", "worktreePath": path}}})]


class ForkTabTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fork-tab-test-", dir="/tmp")
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.directory = self.home / "my #1 $(touch pwned) `id` \"it's\" project;"
        self.directory.mkdir()
        self.bin = self.home / "bin"
        self.bin.mkdir()
        for name in ("orca", "hc", "tmux", "claude", "codex"):
            self.install(name)
        directory = str(self.directory)
        self.answers = {
            "orca terminal show": orca_terminal(directory),
            "orca terminal create": [0, json.dumps({"ok": True, "result": {"terminal": {
                "handle": "term_2", "surface": "background", "warning": "not discoverable"}}})],
            "hc get": self.record(directory, "s1"),
            "hc run": [0, '{"address": "t9"}'],
            "tmux list-panes": [0, f"%1\t@1\tclaude\t{directory}\n%2\t@2\tcodex\t/elsewhere"],
            "tmux new-window": [0, ""],
        }
        self.orca = {"TERM_PROGRAM": "Orca", "ORCA_TERMINAL_HANDLE": "term_1",
                     "ORCA_CLI_COMMAND": str(self.bin / "orca")}
        self.herdr = {"TERM_PROGRAM": "ghostty", "HC_TERMINAL_ID": "t1"}
        self.tmux = {"TERM_PROGRAM": "tmux", "TMUX_PANE": "%1"}

    def install(self, name):
        path = self.bin / name
        path.write_text(FAKE.format(python=sys.executable, home=str(self.home)))
        path.chmod(0o755)

    def record(self, directory, space):
        labels = {"herdr.space": space, "herdr.tab": "tab1"} if space else {}
        return [0, json.dumps({"cwd": "/", "foreground": {"cwd": directory}, "labels": labels})]

    def fork(self, environment, agent="claude", task="", session=SESSION, mode=()):
        """Runs the script; returns its status, its output and the calls of the stand-ins."""
        directory = self.directory if agent == "claude" else "."
        (self.home / "answers.json").write_text(json.dumps(self.answers))
        (self.home / "calls").write_text("")
        variable = {"claude": "CLAUDE_CODE_SESSION_ID", "codex": "CODEX_THREAD_ID"}[agent]
        result = subprocess.run(
            [sys.executable, SCRIPT, agent, *mode], input=f"{directory}\n{task}\n",
            text=True, cwd=self.directory,
            env={"PATH": f"{self.bin}:/usr/bin:/bin", variable: session, **environment},
            capture_output=True, timeout=60, check=False)
        self.assertEqual(result.stderr, "")
        calls = [json.loads(line) for line in (self.home / "calls").read_text().splitlines()]
        return result.returncode, result.stdout, calls

    def execute(self, shell, line):
        """Runs a printed or typed line in a shell; returns the call of the stand-in."""
        (self.home / "calls").write_text("")
        subprocess.run([shell, "-c", line], check=False, timeout=60, cwd="/", env={
            "PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home)})
        return json.loads((self.home / "calls").read_text())

    def assert_refused(self, result, reason, agent="claude"):
        """One reason, the ready command and no tab opened by other means."""
        status, output, calls = result
        self.assertEqual(status, 1, output)
        first, _, command = output.splitlines()[:3]
        self.assertTrue(first.startswith("No tab opened: "), output)
        self.assertIn(reason, first)
        self.assertIn(SESSION, self.execute("sh", command))
        self.assertEqual([call for call in calls if {"split", "split-window"} & set(call)], [])
        return calls

    def test_orca(self):
        status, output, calls = self.fork({**self.orca, "CLAUDE_EFFORT": "low"}, task=TASK)
        self.assertEqual(status, 0, output)
        self.assertIn("new Orca tab", output)
        self.assertIn(str(self.directory), output)
        self.assertEqual(calls[0], ["orca", "terminal", "show", "--terminal", "term_1", "--json"])
        create = calls[1]
        line = create.pop(create.index("--command") + 1)
        self.assertEqual(create, [
            "orca", "terminal", "create", "--worktree", f"id:repo::{self.directory}", "--title",
            "Fork: --check \"it's\" $HOME `id` back\\slash \\' !!"[:40], "--command", "--json"])
        self.assertEqual(shlex.split(line), ["claude", "--resume", SESSION, "--fork-session",
                                             "--effort", "low", "--", TASK])
        self.assertEqual(len(calls), 2)

    def test_command_line_in_every_shell(self):
        """The line for Orca and the ready command start the copy with its arguments in its
        directory, in any shell."""
        self.answers["orca terminal show"] = orca_terminal(str(self.home))
        _, _, calls = self.fork(self.orca, task=TASK)
        lines = {"Orca": calls[1][calls[1].index("--command") + 1]}
        for agent in ("claude", "codex"):
            _, output, _ = self.fork({}, agent=agent, task=TASK)
            lines[agent] = output.split("by hand:\n", 1)[1]
        for shell in filter(shutil.which, ("sh", "bash", "zsh", "fish")):
            for name, line in lines.items():
                with self.subTest(shell=shell, line=name):
                    call = self.execute(shell, line)
                    self.assertEqual(call[0], "codex" if name == "codex" else "claude")
                    self.assertIn(SESSION, call)
                    self.assertEqual(call[-2:], ["--", TASK])
                    self.assertEqual((self.home / "cwd").read_text(), str(self.directory))
        self.assertEqual(list(self.home.rglob("pwned")), [])

    def test_plan_mode(self):
        for mode, expected in ((), []), (("plan",), ["--permission-mode", "plan"]):
            with self.subTest(mode=mode):
                _, _, calls = self.fork(self.orca, task="go", mode=mode)
                line = calls[1][calls[1].index("--command") + 1]
                self.assertEqual(shlex.split(line), [
                    "claude", "--resume", SESSION, "--fork-session", *expected, "--", "go"])

    def test_codex(self):
        _, _, calls = self.fork(self.orca, agent="codex", task="go")
        self.assertEqual(shlex.split(calls[1][calls[1].index("--command") + 1]), [
            "codex", "fork", "--no-daemon", "-C", str(self.directory), SESSION, "--", "go"])

    def test_herdr(self):
        status, output, calls = self.fork(self.herdr, task=TASK)
        self.assertEqual(status, 0, output)
        self.assertIn("new Herdr tab", output)
        self.assertEqual(calls[0], ["hc", "get", "t1", "--json"])
        run = calls[1]
        split = run.index("--")
        # The label herdr.tab would put the copy into a pane of the current tab.
        self.assertEqual(run[:split], [
            "hc", "run", "--bg", "--json", "--no-parent", "--outlive-parent", "--no-notify",
            "--cwd", str(self.directory), "--label", "herdr.space=s1"])
        self.assertEqual(run[split + 1], "env")
        self.assertIn("CLAUDE_CODE_CHILD_SESSION", run)
        self.assertEqual(run[-6:], [str(self.bin / "claude"), "--resume", SESSION,
                                    "--fork-session", "--", TASK])

    def test_tmux(self):
        status, output, calls = self.fork(self.tmux, task=TASK)
        self.assertEqual(status, 0, output)
        self.assertIn("new tmux window", output)
        window = calls[1]
        self.assertEqual(window[:9], [
            "tmux", "new-window", "-d", "-a", "-t", "@1", "-n", "fork", "-c"])
        # tmux itself undoes both: ## in a directory and the escaped semicolon at the end.
        self.assertEqual(window[9], str(self.directory).replace("#", "##")[:-1] + "\\;")
        self.assertEqual(window[-1], TASK[:-1] + "\\;")

    def test_order(self):
        cases = (
            ("tmux in Orca", {**self.orca, **self.herdr, **self.tmux}, "new tmux window"),
            ("Herdr in Orca", {**self.orca, **self.herdr}, "new Herdr tab"),
            ("Orca started from tmux and Herdr", {**self.tmux, **self.herdr, **self.orca},
             "new Orca tab"),
            ("Orca agent teams", {**self.orca, "TERM_PROGRAM": "", "TMUX_PANE": "%1"},
             "new Orca tab"),
        )
        for name, environment, place in cases:
            with self.subTest(name):
                status, output, _ = self.fork(environment)
                self.assertEqual(status, 0, output)
                self.assertIn(place, output)
        # A terminal that was started from Herdr has the variables of Herdr's.
        self.assertEqual(self.assert_refused(
            self.fork({**self.herdr, "TERM_PROGRAM": "vscode"}), "not a terminal of"), [])
        for variable in ("ORCA_STRUCTURED_SESSION", "ORCA_AGENT_SESSION_ID"):
            with self.subTest(variable):
                self.assertEqual(self.assert_refused(
                    self.fork({**self.tmux, **self.orca, variable: "1"}), "/fork in the chat"), [])

    def test_shared_codex_server(self):
        """A command that got the variables of another pane opens nothing beside that pane."""
        directory, reason = str(self.directory), "codex --no-daemon"
        self.answers["tmux list-panes"] = [
            0, f"%1\t@1\tcodex\t/elsewhere\n%2\t@2\tcodex\t{directory}\n%3\t@3\tvim\t{directory}"]
        _, _, calls = self.fork(self.tmux, agent="codex")
        self.assertEqual(calls[1][5], "@2")
        self.answers["tmux list-panes"][1] += f"\n%4\t@4\tcodex\t{directory}"
        self.assert_refused(self.fork(self.tmux, agent="codex"), reason)

        self.answers["orca terminal show"] = orca_terminal("/elsewhere")
        self.assert_refused(self.fork(self.orca, agent="codex"), reason)
        self.assertEqual(self.fork(self.orca)[0], 0)

        self.answers["hc ls"] = [0, json.dumps({"terminals": [
            {"address": "t1", "agent": "codex"}, {"address": "t2", "agent": "codex"},
            {"address": "t3", "agent": "bash"}]})]
        self.answers["hc get t2"] = self.record(directory, "s2")
        self.answers = {"hc get t1": self.record("/elsewhere", "s1"), **self.answers}
        self.answers["hc get"] = self.answers.pop("hc get")
        _, output, calls = self.fork(self.herdr, agent="codex")
        self.assertIn("herdr.space=s2", calls[-1], output)

    def test_refusals(self):
        self.assert_refused(self.fork({"TERM_PROGRAM": "xterm"}), "not a terminal of")
        self.assert_refused(self.fork({**self.orca, "ORCA_CLI_COMMAND": ""}), "ORCA_CLI_COMMAND")
        self.answers["orca terminal create"] = [0, "tab opened"]
        self.assert_refused(self.fork(self.orca), "unknown answer")
        self.answers["orca terminal create"] = [0, '{"ok": true, "result": {}}']
        self.assert_refused(self.fork(self.orca), "unknown answer")
        self.answers["orca terminal show"] = [
            1, '{"ok": false, "error": {"message": "terminal_handle_stale"}}']
        calls = self.assert_refused(self.fork(self.orca), "orca failed: terminal_handle_stale")
        self.assertEqual(len(calls), 1)
        self.answers["hc get"] = self.record("/", None)
        self.assertEqual(len(self.assert_refused(self.fork(self.herdr), "not in a space")), 1)
        self.assert_refused(self.fork({**self.tmux, "TMUX_PANE": "%8"}), "no pane %8")
        for name in ("orca", "hc"):
            (self.bin / name).unlink()
        self.assert_refused(self.fork(self.orca), "cannot run orca")
        self.assert_refused(self.fork(self.herdr), "cannot run hc")
        (self.bin / "claude").unlink()
        self.assertIn("claude is not on PATH", self.fork(self.tmux)[1])

    def test_directory(self):
        result = subprocess.run(
            [sys.executable, SCRIPT, "claude"], input="${CLAUDE_PROJECT_DIR}\ngo", text=True,
            env={"CLAUDE_CODE_SESSION_ID": SESSION, **self.orca}, capture_output=True, timeout=60,
            check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("not a directory: ${CLAUDE_PROJECT_DIR}", result.stdout)

    def test_session_id(self):
        """Another agent's id does not stand in for a missing or malformed one."""
        for session in ("", "latest", SESSION + "\n--dangerous"):
            with self.subTest(session=session):
                status, output, calls = self.fork(
                    {**self.orca, "CODEX_THREAD_ID": OTHER}, session=session)
                self.assertEqual((status, calls), (1, []))
                self.assertIn("CLAUDE_CODE_SESSION_ID", output)
                self.assertNotIn(OTHER, output)


if __name__ == "__main__":
    unittest.main()
