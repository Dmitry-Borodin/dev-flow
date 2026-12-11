"""Exercise the media CLI against local repositories."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "dev-flow" / "scripts" / "pr-media.py"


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

    def media(self, *args, check=True):
        return subprocess.run([sys.executable, SCRIPT, *args], cwd=self.repo, env=self.env,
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

    def test_private_table_packs_adjacent_singles(self):
        self.git("remote", "add", "origin", "helper::https://forge.invalid/team/project.git")
        result = self.media("--private", "--sha", "HEAD", "--columns", "Light", "Dark",
                            "--pack-singles", "--width", "240", "--row", "Dialog", "", "after.png",
                            "--row", "Menu", "before #.png", "", "--row", "View", "", "after.png")
        base = f"https://forge.invalid/team/project/blob/{self.sha}"
        self.assertEqual(result.stdout.decode(), (
            "| View | Light | Dark |\n"
            "| --- | --- | --- |\n"
            f'| | Dialog<br><img src="{base}/after.png?raw=true" alt="Dialog" width="240"> | '
            f'Menu<br><img src="{base}/before%20%23.png?raw=true" alt="Menu" width="240"> |\n'
            f'| View |  | <img src="{base}/after.png?raw=true" alt="View" width="240"> |\n'
        ))

    def test_body_round_trip_replaces_only_the_named_section(self):
        body = self.root / "body.md"
        prefix = (b"# Summary\r\n\r\n```md\r\n## Screenshots\r\n```\r\n"
                  b"  Leading and trailing space  \n\r\n## Screenshots\r\n")
        suffix = b"## Checks\n\n- Passed  \r\n## Notes\r\nCaf\xc3\xa9"
        body.write_bytes(prefix + b"\r\nOld table\r\n### Detail\r\nText\r\n\r\n" + suffix)
        args = ("--public", "--sha", self.sha, "--url-base", "https://raw.invalid/team/project",
                "--row", "Home", "", "after.png", "--body", str(body), "--section", "## Screenshots")
        result = self.media(*args)
        expected = prefix + b"\r\n" + result.stdout.replace(b"\n", b"\r\n") + b"\r\n" + suffix
        self.assertEqual(body.read_bytes(), expected)
        self.assertIn(f"https://raw.invalid/team/project/{self.sha}/after.png".encode(), expected)
        self.media(*args)
        self.assertEqual(body.read_bytes(), expected)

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


if __name__ == "__main__":
    unittest.main()
