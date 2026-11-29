"""Checks for skills/dev-flow/scripts/pr-stats.py on fixture repositories under /tmp."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import unittest.mock

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "dev-flow" / "scripts" / "pr-stats.py"
spec = importlib.util.spec_from_file_location("pr_stats", SCRIPT)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
ENVIRONMENT = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "Fixture",
               "GIT_AUTHOR_EMAIL": "fixture@example.invalid", "GIT_COMMITTER_NAME": "Fixture",
               "GIT_COMMITTER_EMAIL": "fixture@example.invalid"}
RULES = """# pattern area
tests/fixtures/*  fixtures and tools
tests/*           tests
*_test.go         tests
dev/*             fixtures and tools
*.md              documentation
src/*             product
"""


class PRStatsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="pr-stats-test-", dir="/tmp")
        self.addCleanup(temporary.cleanup)
        patcher = unittest.mock.patch.dict(os.environ, ENVIRONMENT)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.work = Path(temporary.name) / "repo"
        self.work.mkdir()
        self.rules = Path(temporary.name) / "areas"
        self.rules.write_text(RULES)
        previous = Path.cwd()
        os.chdir(self.work)
        self.addCleanup(os.chdir, previous)
        self.git("init", "-q", "-b", "master")
        self.commit({"README.md": "seed\n", "src/a.go": "one\ntwo\n"})
        self.git("switch", "-q", "-c", "feature")

    def git(self, *arguments):
        return subprocess.run(["git", *arguments], check=True, text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE).stdout

    def commit(self, files):
        for path, content in files.items():
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_bytes(content) if isinstance(content, bytes) else Path(path).write_text(content)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Change")
        return self.git("rev-parse", "HEAD").strip()

    def invoke(self, *arguments):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = tool.main(list(arguments))
        refusals = [line.removeprefix("pr-stats: refused: ") for line in stderr.getvalue().splitlines()]
        return code, stdout.getvalue(), refusals

    def test_project_rules_first_match_wins(self):
        refusals = []
        rules = tool.load_rules(str(self.rules), refusals)
        self.assertEqual(refusals, [])
        self.assertEqual(tool.areas_of(rules), ["fixtures and tools", "tests", "documentation", "product"])
        cases = {"tests/fixtures/x.json": "fixtures and tools", "tests/fixtures/README.md": "fixtures and tools",
                 "tests/a.sh": "tests", "src/a_test.go": "tests", "dev/notes.md": "fixtures and tools",
                 "docs/a.md": "documentation", "src/b.go": "product", "unknown/file": None}
        for path, expected in cases.items():
            self.assertEqual(tool.area(rules, path), expected, path)

    def test_default_rules_split_tests_documentation_and_code(self):
        rules = list(tool.DEFAULT_RULES)
        cases = {"tests/a.py": "tests", "app/src/test/kotlin/A.kt": "tests", "src/a_test.go": "tests",
                 "web/a.spec.ts": "tests", "client/src/x_tests.rs": "tests", "test_a.py": "tests",
                 "app/src/androidTest/B.kt": "tests", "src/FooTest.java": "tests", "docs/x.yml": "documentation",
                 "README.md": "documentation", "LICENSE": "documentation", "src/main.rs": "code",
                 "requirements.txt": "code", "Makefile": "code"}
        for path, expected in cases.items():
            self.assertEqual(tool.area(rules, path), expected, path)

    def test_block_counts_areas_renames_binary_and_binds_head(self):
        self.git("mv", "src/a.go", "src/b.go")
        head = self.commit({"docs/a.md": "doc\n", "tests/blob.bin": b"\0\1", "tests/a.sh": "x\ny\n"})
        code, stdout, refusals = self.invoke(
            "--base", "master", "--areas", str(self.rules), "--review-cycles", "2",
            "--check", "unit=https://example.invalid/runs/1",
            "--purpose", "tests=Cover | a\nnew line", "--purpose", "documentation=Describe a")
        self.assertEqual((code, refusals), (0, []))
        self.assertEqual(stdout, "\n".join([
            "### Statistics", "", f"Computed for `{head}`.", "", "| Area | Added | Removed | Purpose |",
            "| --- | ---: | ---: | --- |", "| tests | 2 | 0 | Cover \\| a new line |",
            "| documentation | 1 | 0 | Describe a |", "| total | 3 | 0 | |", "", "Review cycles: 2", "",
            "Checks:", "- unit: https://example.invalid/runs/1"]) + "\n")

    def test_default_rules_classify_every_path(self):
        head = self.commit({"src/a.go": "one\ntwo\nthree\n", "tools/new.sh": "x\n", "tests/a.py": "x\n"})
        code, stdout, refusals = self.invoke("--base", "master", "--review-cycles", "0",
                                             "--purpose", "code=Add a tool", "--purpose", "tests=Cover it")
        self.assertEqual((code, refusals), (0, []))
        self.assertIn(f"Computed for `{head}`.", stdout)
        self.assertIn("| tests | 1 | 0 | Cover it |\n| code | 2 | 0 | Add a tool |\n| total | 3 | 0 | |", stdout)
        self.assertIn("Checks:\n- none\n", stdout)

    def test_all_independent_refusals_are_reported_in_order(self):
        self.commit({"src/c.go": "x\n", "unknown/file": "x\n"})
        Path("untracked.txt").write_text("dirty\n")
        code, stdout, refusals = self.invoke(
            "--base", "master", "--areas", str(self.rules), "--review-cycles", "-1", "--check", "bad",
            "--check", "lint=local", "--check", "lint=https://example.invalid/2", "--purpose", "other=x")
        self.assertEqual((code, stdout), (1, ""))
        self.assertEqual(refusals, [
            "--review-cycles must be a non-negative integer", "--check must be NAME=TEXT: 'bad'",
            "duplicate --check name 'lint'", "--check lint needs an https URL", "unknown --purpose area 'other'",
            "working tree is not clean; statistics describe committed HEAD only",
            "unclassified path 'unknown/file'; add an area rule", "missing --purpose for changed area 'product'"])

    def test_bad_rules_file_and_base_keep_independent_refusals(self):
        bad = self.rules.with_name("bad")
        bad.write_text("# only a comment\nlonely\n")
        code, _, refusals = self.invoke("--base", "missing", "--areas", str(bad), "--review-cycles", "x")
        self.assertEqual(code, 1)
        self.assertEqual(refusals, [f"{bad}:2: a rule is PATTERN AREA", f"{bad} has no rules",
                                    "--review-cycles must be a non-negative integer",
                                    "cannot resolve HEAD and base 'missing'"])
        code, _, refusals = self.invoke("--base", "master", "--areas", str(bad.with_name("absent")),
                                        "--review-cycles", "0")
        self.assertEqual((code, refusals[0][:20]), (1, "cannot read --areas "))


if __name__ == "__main__":
    unittest.main()
