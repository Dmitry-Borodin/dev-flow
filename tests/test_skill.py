import re
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent / "skills" / "dev-flow"
SKILL = SKILL_DIR / "SKILL.md"
ROLES = sorted((SKILL_DIR / "roles").glob("*.md"))
MODELS = SKILL_DIR / "models.md"
MEDIA = SKILL_DIR / "pr-media.md"
AGENTS = SKILL_DIR.parent.parent / "agents"
SYNC = SKILL_DIR.parent / "private-sync" / "SKILL.md"
FORK = SKILL_DIR.parent / "fork-tab" / "SKILL.md"
MAX_SKILL_LINES = 500
MAX_ROLE_LINES = 200
MAX_MODELS_LINES = 60
MAX_SYNC_LINES = 80
MAX_FORK_LINES = 40
MAX_WIDTH = 100
PROJECT_SPECIFIC = re.compile(
    r"\b(subyard|yard|gh|github|container|agents\.md|claude\.md)\b", re.IGNORECASE
)
# Model and vendor names live only in models.md.
MODEL_NAMES = re.compile(
    r"\b(claude|codex|opus|sonnet|haiku|fable|gpt|sol|astra|luna)\b", re.IGNORECASE
)


def body(lines):
    """Lines after the frontmatter, if any."""
    if lines and lines[0].strip() == "---":
        end = next(i for i, line in enumerate(lines[1:], 1) if line.strip() == "---")
        return lines[end + 1 :]
    return lines


def slug(heading):
    """Markdown heading anchor: lowercase, punctuation dropped, spaces to hyphens."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


class SkillStructureTest(unittest.TestCase):
    def setUp(self):
        self.files = [SKILL, *ROLES, MODELS, MEDIA]
        self.text = {path: path.read_text(encoding="utf-8") for path in self.files}

    def frontmatter(self, text):
        lines = text.splitlines()
        self.assertEqual(lines[0].strip(), "---")
        end = next(i for i, line in enumerate(lines[1:], 1) if line.strip() == "---")
        fields = {}
        for line in lines[1:end]:
            key, sep, value = line.partition(":")
            if sep:
                fields[key.strip()] = value.strip().strip("\"'")
        return fields

    def test_frontmatter(self):
        fields = self.frontmatter(self.text[SKILL])
        self.assertEqual(fields.get("name"), "dev-flow")
        self.assertTrue(fields.get("description"))

    def test_agent_frontmatter(self):
        smart = next(line for line in self.text[MODELS].splitlines() if line.startswith("| Smart |"))
        *_, effort, compact_at = (column.strip() for column in smart.strip("|").split("|"))
        definitions = sorted(AGENTS.glob("*.md"))
        self.assertTrue(definitions)
        for path in definitions:
            with self.subTest(path=path.name):
                fields = self.frontmatter(path.read_text(encoding="utf-8"))
                self.assertEqual(fields.get("name"), path.stem)
                self.assertEqual(fields.get("effort"), effort)
                self.assertEqual(fields.get("autoCompactWindow"), compact_at)

    def test_line_budgets(self):
        self.assertLessEqual(len(self.text[SKILL].splitlines()), MAX_SKILL_LINES)
        for path in ROLES:
            with self.subTest(path=path.name):
                self.assertLessEqual(len(self.text[path].splitlines()), MAX_ROLE_LINES)
        self.assertLessEqual(len(self.text[MODELS].splitlines()), MAX_MODELS_LINES)

    def test_width(self):
        for path in self.files:
            lines = self.text[path].splitlines()
            offset = len(lines) - len(body(lines))
            wide = [offset + i + 1 for i, line in enumerate(body(lines)) if len(line) > MAX_WIDTH]
            with self.subTest(path=path.name):
                self.assertEqual(wide, [])

    def test_generic(self):
        for path in self.files:
            with self.subTest(path=path.name):
                self.assertEqual(PROJECT_SPECIFIC.findall(self.text[path]), [])
                if path != MODELS:
                    self.assertEqual(MODEL_NAMES.findall(self.text[path]), [])

    def test_models_linked(self):
        self.assertTrue(MODELS.is_file())
        self.assertIn("](models.md)", self.text[SKILL])

    def test_media_linked(self):
        self.assertTrue(MEDIA.is_file())
        self.assertIn("](pr-media.md)", self.text[SKILL])

    def test_skill_anchors_exist(self):
        anchors = {slug(h) for h in re.findall(r"^#+ (.+)$", self.text[SKILL], re.MULTILINE)}
        linked = set(re.findall(r"\]\(#([^)]+)\)", self.text[SKILL]))
        for path in ROLES:
            linked |= set(re.findall(r"\]\(\.\./SKILL\.md#([^)]+)\)", self.text[path]))
        self.assertTrue(linked)
        self.assertEqual(sorted(linked - anchors), [])

    def test_role_links_exist(self):
        links = set(re.findall(r"\]\((roles/[^)#]+\.md)", self.text[SKILL]))
        self.assertTrue(links)
        for link in sorted(links):
            with self.subTest(link=link):
                self.assertTrue((SKILL_DIR / link).is_file())

    def test_private_sync(self):
        text = SYNC.read_text(encoding="utf-8")
        fields = self.frontmatter(text)
        self.assertEqual(fields.get("name"), "private-sync")
        self.assertTrue(fields.get("description"))
        # The operator may ask an agent for the sync; the agent must not start it unasked.
        self.assertNotIn("disable-model-invocation", fields)
        self.assertIn("on your own initiative", text)
        # Without its own .git, Git commands in private/ would act on the public repository.
        guard = text.find("Check that `private/.git` exists")
        self.assertNotEqual(guard, -1)
        self.assertLess(guard, text.index("git -C private fetch"))
        lines = text.splitlines()
        self.assertLessEqual(len(lines), MAX_SYNC_LINES)
        self.assertEqual([line for line in body(lines) if len(line) > MAX_WIDTH], [])
        # It works on the project's instruction file, so that one name is allowed.
        names = {name.lower() for name in PROJECT_SPECIFIC.findall(text)}
        self.assertLessEqual(names, {"agents.md"})
        self.assertEqual(MODEL_NAMES.findall(text), [])
        self.assertNotIn("dev-flow", text)

    def test_fork_tab(self):
        text = FORK.read_text(encoding="utf-8")
        fields = self.frontmatter(text)
        self.assertEqual(fields.get("name"), "fork-tab")
        self.assertIn("only when the person asks", fields.get("description", ""))
        self.assertIn("on your own initiative", text)
        # The pre-approval covers exactly the command that the skill gives.
        command = 'python3 "${CLAUDE_SKILL_DIR}/scripts/fork-tab.py"'
        self.assertEqual(fields.get("allowed-tools"), f"Bash({command} *)")
        self.assertIn(f"   {command} AGENT ", text)
        self.assertTrue((FORK.parent / "scripts" / "fork-tab.py").is_file())
        lines = text.splitlines()
        self.assertLessEqual(len(lines), MAX_FORK_LINES)
        self.assertEqual([line for line in body(lines) if len(line) > MAX_WIDTH], [])
        self.assertNotIn("dev-flow", text)
        self.assertNotIn("private-sync", text)


if __name__ == "__main__":
    unittest.main()
