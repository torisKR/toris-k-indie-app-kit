"""Read-only smoke checks for the creative skill documents and their sample spec."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = (
    "app-planning",
    "game-planning",
    "business-model",
    "ui-graphics-design",
    "original-imagegen",
    "pixel-sprite-pipeline",
    "validation-growth-strategy",
    "marketing-content",
)


class CreativeSkillArtifacts(unittest.TestCase):
    def test_frontmatter(self):
        for name in NAMES:
            with self.subTest(name=name):
                path = ROOT / "skills" / name / "SKILL.md"
                doc = path.read_text(encoding="utf-8")
                parts = doc.split("---\n", 2)
                self.assertEqual(parts[0], "")
                self.assertEqual(len(parts), 3)
                fields = {}
                for line in parts[1].splitlines():
                    key, value = line.split(":", 1)
                    self.assertNotIn(key, fields)
                    fields[key] = value.strip()
                self.assertEqual(fields["name"], path.parent.name)
                self.assertRegex(fields["name"], r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
                self.assertTrue(0 < len(fields["description"]) <= 1024)
                self.assertTrue(parts[2].strip())

    def test_relative_links(self):
        link_pattern = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
        resolved_links = 0
        for name in NAMES:
            base = ROOT / "skills" / name
            for doc in sorted(base.rglob("*.md")):
                for target in link_pattern.findall(doc.read_text(encoding="utf-8")):
                    if "://" in target or target.startswith("#"):
                        continue
                    relative = target.split("#", 1)[0]
                    dest = (doc.parent / relative).resolve()
                    self.assertTrue(dest.is_relative_to(base.resolve()))
                    self.assertTrue(dest.is_file(), (doc, target))
                    resolved_links += 1
        self.assertGreaterEqual(resolved_links, 3)

    def test_sprite_example_contract(self):
        path = ROOT / "skills/pixel-sprite-pipeline/references/walk-sheet.example.json"
        sample = json.loads(path.read_text(encoding="utf-8"))
        width, height = sample["cell_px"]
        cols, rows = sample["grid"]
        self.assertGreater(width, 0)
        self.assertGreater(height, 0)
        self.assertGreater(cols, 0)
        self.assertGreater(rows, 0)
        self.assertEqual(sample["padding_px"], 0)
        self.assertEqual(sample["sheet_px"], [width * cols, height * rows])
        x, y = sample["pivot_px"]
        self.assertTrue(0 <= x < width and 0 <= y < height)
        self.assertEqual(sample["frame_order"], "row_major")
        self.assertEqual(sample["status"], "spec_only")
        self.assertEqual(len(sample["animations"]), 1)
        walk = sample["animations"][0]
        self.assertEqual(walk["frames"], list(range(rows * cols)))
        self.assertEqual(len(walk["frames"]), len(walk["frame_duration_ms"]))
        self.assertTrue(all(i > 0 for i in walk["frame_duration_ms"]))
        self.assertEqual(sum(walk["frame_duration_ms"]), 480)
        self.assertIs(walk["loop"], True)


if __name__ == "__main__":
    unittest.main()
