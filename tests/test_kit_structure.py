"""Static integration contract for the public skill catalog and policy fixtures.

This verifies document structure, not external policy freshness or model behavior.
"""
import json
from datetime import date
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
NAMES = {
    "app-planning", "game-planning", "business-model", "kr-business-setup",
    "kr-play-console", "monorepo-pipeline", "ui-graphics-design",
    "original-imagegen", "pixel-sprite-pipeline", "validation-growth-strategy",
    "marketing-content", "proposal-business-plan", "quote-pnl-workbook",
    "launch-ops-support", "pricing-scenario",
}
LINKS = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


class KitStructure(unittest.TestCase):
    def test_complete_skill_catalog_and_readme_index(self):
        skills = sorted(ROOT.glob("skills/*/SKILL.md"))
        self.assertEqual({p.parent.name for p in skills}, NAMES)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("15가지", readme)
        targets = LINKS.findall(readme)
        for path in skills:
            with self.subTest(skill=path.parent.name):
                raw = path.read_text(encoding="utf-8")
                parts = raw.split("---\n", 2)
                self.assertEqual(len(parts), 3)
                self.assertEqual(parts[0], "")
                fields = {}
                for line in parts[1].splitlines():
                    key, value = line.split(":", 1)
                    self.assertNotIn(key, fields)
                    fields[key] = value.strip()
                self.assertEqual(set(fields), {"name", "description"})
                self.assertEqual(fields["name"], path.parent.name)
                self.assertRegex(fields["name"], r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
                self.assertTrue(0 < len(fields["description"]) <= 1024)
                self.assertTrue(parts[2].strip())
                self.assertEqual(targets.count(path.relative_to(ROOT).as_posix()), 1)

    def test_local_markdown_links_resolve_inside_kit(self):
        links = 0
        docs = [ROOT / "README.md", ROOT / "CONTRIBUTING.md"]
        for folder in ("docs", "skills", "examples"):
            docs.extend(sorted((ROOT / folder).rglob("*.md")))
        for doc in docs:
            for target in LINKS.findall(doc.read_text(encoding="utf-8")):
                if "://" in target or target.startswith("#"):
                    continue
                dest = (doc.parent / target.split("#", 1)[0]).resolve()
                self.assertTrue(dest.is_relative_to(ROOT), (doc, target))
                self.assertTrue(dest.is_file(), (doc, target))
                links += 1
        self.assertGreaterEqual(links, len(NAMES))

    def test_policy_source_catalog_static_shape(self):
        index = json.loads((ROOT / "docs/KR_POLICY_SOURCES.json").read_text(encoding="utf-8"))
        self.assertEqual(index["schema_version"], 1)
        self.assertEqual(index["timezone"], "Asia/Seoul")
        date.fromisoformat(index["checked_date"])
        self.assertTrue(index["notice"])
        ids = set()
        for entry in index["sources"]:
            self.assertEqual(set(entry), {"id", "title", "url", "scope"})
            self.assertNotIn(entry["id"], ids)
            ids.add(entry["id"])
            self.assertTrue(entry["title"] and entry["scope"])
            parsed = urlsplit(entry["url"])
            self.assertEqual(parsed.scheme, "https")
            self.assertIn(parsed.netloc, {
                "www.nts.go.kr", "www.gov.kr", "www.law.go.kr", "support.google.com",
                "play.google", "play.google.com",
            })
        self.assertTrue({"NTS_REG", "PLAY_TYPE", "PLAY_TEST", "PLAY_TRANSFER"} <= ids)

    def test_policy_manual_fixture_shape_and_boundary(self):
        doc = json.loads((ROOT / "tests/policy_skill_review_cases.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["schema_version"], 1)
        self.assertEqual(doc["kind"], "manual-skill-review-fixtures")
        cases = {}
        for case in doc["cases"]:
            self.assertEqual(set(case), {
                "id", "skill", "request_ko", "expected_status", "expected", "forbidden",
            })
            self.assertNotIn(case["id"], cases)
            cases[case["id"]] = case
            self.assertIn(case["skill"], NAMES)
            self.assertTrue(case["request_ko"] and case["expected_status"])
            self.assertTrue(case["expected"] and case["forbidden"])
        self.assertEqual(cases["testing-bypass"]["expected_status"], "blocked")
        self.assertEqual(cases["no-org-identity"]["expected_status"], "blocked")
        self.assertEqual(cases["missing-policy-source"]["expected_status"], "needs_verification")


if __name__ == "__main__":
    unittest.main()
