"""Exercise the media CLI against local repositories."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "dev-flow" / "scripts" / "pr-media.py"
START = b"<!-- pr-media:start -->"
END = b"<!-- pr-media:end -->"


class PRMediaTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / "work"
        self.repo.mkdir()
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1",
                        GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
                        GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid")
        self.git("init", "-q", "-b", "task/media")
        (self.repo / "before #.png").write_bytes(b"before")
        (self.repo / "after.png").write_bytes(b"after")
        self.git("add", ".")
        self.git("commit", "-qm", "Seed")
        self.sha = self.git("rev-parse", "HEAD").strip().decode()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=self.env, check=True,
                              capture_output=True).stdout

    def media(self, *args, check=True, cwd=None):
        return subprocess.run([sys.executable, SCRIPT, *args], cwd=cwd or self.repo, env=self.env,
                              check=check, capture_output=True)

    def test_public_table(self):
        self.git("remote", "add", "origin", "git@forge.invalid:team/project.git")
        result = self.media("--public", "--sha", self.sha, "--row", "Home | Menu",
                            "before #.png", "after.png")
        base = f"https://forge.invalid/team/project/raw/{self.sha}"
        self.assertEqual(result.stdout.decode(), (
            "| View | Before | After |\n"
            "| --- | --- | --- |\n"
            f'| Home &#124; Menu | <img src="{base}/before%20%23.png" '
            'alt="Home &#124; Menu" width="360"> | '
            f'<img src="{base}/after.png" alt="Home &#124; Menu" width="360"> |\n'
        ))

    def test_private_table_labels_packed_singles_separately(self):
        self.git("remote", "add", "origin", "helper::https://forge.invalid/team/project.git")
        result = self.media("--private", "--sha", "HEAD", "--columns", "Light", "Dark",
                            "--pack-singles", "--width", "240", "--row", "Dialog", "", "after.png",
                            "--row", "View", "before #.png", "after.png",
                            "--row", "Menu", "", "before #.png")
        base = f"https://forge.invalid/team/project/blob/{self.sha}"
        self.assertEqual(result.stdout.decode(), (
            "| View | Light | Dark |\n"
            "| --- | --- | --- |\n"
            f'| View | <img src="{base}/before%20%23.png?raw=true" alt="View" width="240"> | '
            f'<img src="{base}/after.png?raw=true" alt="View" width="240"> |\n\n'
            "| Image 1 | Image 2 |\n"
            "| --- | --- |\n"
            f'| Dialog (Dark)<br><img src="{base}/after.png?raw=true" alt="Dialog" width="240"> | '
            f'Menu (Dark)<br><img src="{base}/before%20%23.png?raw=true" alt="Menu" width="240"> |\n'
        ))

    def test_body_update_preserves_every_byte_outside_markers(self):
        body = self.root / "body.md"
        prefix = b"# Summary\r\n\r\n<!-- Notes -->\r\n## Screenshots\r\n"
        suffix = b"\r\nChecks\n------\n\n- Passed  \r\n<!-- Notes -->\r\nCaf\xc3\xa9"
        before = prefix + b"\r\n" + START + b"\r\n"
        after = END + b"\r\n\r\n" + suffix
        body.write_bytes(before + b"\r\nOld table\n\r\n" + after)
        args = ("--public", "--sha", self.sha, "--url-base", "https://raw.invalid/team/project",
                "--body", str(body))
        updated = self.media(*args, "--row", "Updated", "before #.png", "")
        self.assertEqual(body.read_bytes(),
                         before + b"\r\n" + updated.stdout.replace(b"\n", b"\r\n") + b"\r\n" + after)

    def test_body_refuses_pair_split_between_fenced_examples(self):
        body = self.root / "body.md"
        for fence in (b"```", b"~~~"):
            with self.subTest(fence=fence):
                original = (fence + b"html\n" + START + b"\n" + fence
                            + b"\n\n## Checks\n\nPassed  \r\n\n"
                            + fence + b"html\n" + END + b"\n" + fence + b"\n")
                body.write_bytes(original)
                result = self.media("--public", "--sha", self.sha, "--row", "Home", "", "after.png",
                                    "--url-base", "https://raw.invalid/team/project",
                                    "--body", str(body), check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(body.read_bytes(), original)

    def test_body_ignores_preformatted_and_partial_markers(self):
        body = self.root / "body.md"
        before = (b'<PRE class="example">\n' + START + b"\n" + END + b"\n</PRE>\n\n"
                  + b"marker text " + START + b"\n\n")
        after = b"\n" + END + b" is example text\n"
        args = ("--public", "--sha", self.sha, "--url-base", "https://raw.invalid/team/project",
                "--row", "Home", "", "after.png", "--body", str(body))
        body.write_bytes(before + after)
        self.assertNotEqual(self.media(*args, check=False).returncode, 0)
        self.assertEqual(body.read_bytes(), before + after)

        body.write_bytes(before + START + b"\nOld media\n" + END + b"\n" + after)
        result = self.media(*args)
        expected = before + START + b"\n\n" + result.stdout + b"\n" + END + b"\n" + after
        self.assertEqual(body.read_bytes(), expected)

    def test_body_requires_explicit_init_and_valid_markers(self):
        body = self.root / "body.md"
        args = ("--public", "--sha", self.sha, "--url-base", "https://raw.invalid/team/project",
                "--row", "Home", "", "after.png")
        body_args = (*args, "--body", str(body))
        original = b"# Summary\n\nNo trailing newline"
        for invalid in (original, START, END, END + b"\n" + START,
                        START + b"\n" + START + b"\n" + END, START + b"\n" + END + b"\n" + END):
            with self.subTest(invalid=invalid):
                body.write_bytes(invalid)
                self.assertNotEqual(self.media(*body_args, check=False).returncode, 0)
                self.assertEqual(body.read_bytes(), invalid)

        for unclosed in (b"```html\n" + START, b"<pre>\n" + END):
            with self.subTest(unclosed=unclosed):
                body.write_bytes(unclosed)
                self.assertNotEqual(self.media(*body_args, "--init", check=False).returncode, 0)
                self.assertEqual(body.read_bytes(), unclosed)

        body.write_bytes(original)
        first = self.media(*body_args, "--init")
        block = START + b"\n\n" + first.stdout + b"\n" + END + b"\n"
        self.assertEqual(self.media(*args, "--init").stdout, block)
        expected = original + b"\n\n" + block + b"\n"
        self.assertEqual(body.read_bytes(), expected)
        self.assertNotEqual(self.media(*body_args, "--init", check=False).returncode, 0)
        self.media(*body_args)
        self.assertEqual(body.read_bytes(), expected)

    def test_committed_paths_are_normalized_from_the_repository_root(self):
        docs = self.repo / "docs"
        docs.mkdir()
        (docs / "image.png").write_bytes(b"nested")
        self.git("add", "docs")
        self.git("commit", "-qm", "Add nested image")
        sha = self.git("rev-parse", "HEAD").strip().decode()
        args = ("--public", "--sha", sha, "--url-base", "https://raw.invalid/team/project")
        result = self.media(*args, "--row", "View", "./docs//image.png", "./after.png", cwd=docs)
        self.assertIn(f"/{sha}/docs/image.png".encode(), result.stdout)
        self.assertIn(f"/{sha}/after.png".encode(), result.stdout)
        self.assertNotEqual(self.media(*args, "--row", "View", "", "./image.png", cwd=docs,
                                       check=False).returncode, 0)

    def test_publish_uses_separate_history_and_preserves_task_checkout(self):
        remote = self.root / "remote.git"
        self.git("init", "--bare", "-q", str(remote))
        self.git("remote", "add", "origin", str(remote))
        (self.repo / "staged.txt").write_bytes(b"staged")
        self.git("add", "staged.txt")
        args = ("--publish", "--public", "--url-base", "https://raw.invalid/team/project")
        first = self.media(*args, "--row", "Home", "before #.png", "")
        first_sha = self.git("ls-remote", "origin", "refs/heads/pr-assets").split()[0].decode()
        self.assertIn(f"/{first_sha}/task/media/before%20%23.png".encode(), first.stdout)
        self.assertEqual(self.git("rev-list", "--parents", "-1", first_sha).strip(),
                         first_sha.encode())
        self.assertEqual(self.git("show", f"{first_sha}:task/media/before #.png"), b"before")

        self.media(*args, "--row", "Home", "", "after.png")
        second_sha = self.git("ls-remote", "origin", "refs/heads/pr-assets").split()[0].decode()
        self.assertEqual(self.git("rev-parse", f"{second_sha}^").strip(), first_sha.encode())
        self.assertEqual(self.git("show", f"{second_sha}:task/media/before #.png"), b"before")
        self.assertEqual(self.git("show", f"{second_sha}:task/media/after.png"), b"after")
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), self.sha.encode())
        self.assertEqual(self.git("status", "--porcelain"), b"A  staged.txt\n")

        self.media(*args, "--row", "Home", "", "after.png")
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/pr-assets").split()[0],
                         second_sha.encode())

    def test_publish_refuses_split_remotes_and_uses_explicit_destination(self):
        fetch, push = (self.root / name for name in ("fetch.git", "push.git"))
        for remote in (fetch, push):
            self.git("init", "--bare", "-q", str(remote))
        self.git("remote", "add", "origin", str(fetch))
        self.git("remote", "set-url", "--push", "origin", str(push))
        ref = "refs/heads/pr-assets"
        args = ("--publish", "--public", "--url-base", "https://raw.invalid/team/project")
        before = ("--row", "View", "before #.png", "")
        after = ("--row", "View", "", "after.png")
        result = self.media(*args, *before, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"--remote-url", result.stderr)
        self.assertEqual(self.git("ls-remote", str(fetch), ref), b"")
        self.assertEqual(self.git("ls-remote", str(push), ref), b"")

        self.media(*args, *after, "--remote-url", str(fetch))
        fetch_head = self.git("ls-remote", str(fetch), ref)
        self.media(*args, *before, "--remote-url", str(push))
        parent = self.git("ls-remote", str(push), ref).split()[0]
        self.git("config", f"url.{fetch}.pushInsteadOf", str(push))
        result = self.media(*args, *after, "--remote-url", str(push))
        head = self.git("ls-remote", str(push), ref).split()[0].decode()
        self.assertIn(f"/{head}/task/media/after.png".encode(), result.stdout)
        self.assertEqual(self.git("rev-parse", f"{head}^").strip(), parent)
        self.assertEqual(self.git("show", f"{head}:task/media/before #.png"), b"before")
        self.assertEqual(self.git("ls-remote", str(fetch), ref), fetch_head)


if __name__ == "__main__":
    unittest.main()
