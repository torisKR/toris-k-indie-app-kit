"""Verify the documented selected-skill onboarding away from the Kit checkout.

This exercises the actual copy and workbook commands, not agent inference.
"""
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "pricing-scenario"
DOC = ROOT / "docs" / "FIRST_SKILL.md"
SOURCE = "../toris-k-indie-app-kit/skills/pricing-scenario"
COPY_CODE = "import shutil,sys; shutil.copytree(sys.argv[1],sys.argv[2])"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def snapshot(folder):
    return {
        p.relative_to(folder).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in folder.rglob("*") if p.is_file()
    }


class FirstSkillOnboardingTests(unittest.TestCase):
    def documented_args(self, label, expected):
        # Check the literal documented command before exercising the same argv,
        # never evaluate arbitrary shell text from a Markdown document.
        doc = DOC.read_text(encoding="utf-8")
        pattern = (
            r"<!-- test: " + re.escape(label) + r" -->\n"
            r"```sh\n([^\n]+)\n```"
        )
        matches = re.findall(pattern, doc)
        self.assertEqual(len(matches), 1, label)
        self.assertEqual(shlex.split(matches[0]), ["python3", "-B", *expected])
        return [sys.executable, "-B", *expected]

    def run_command(self, args, project):
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        env["PYTHONNOUSERSITE"] = "1"
        return subprocess.run(
            args, cwd=project, capture_output=True, text=True,
            env=env, timeout=15,
        )

    def check_project(self, host):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        parent = Path(folder.name)
        source = parent / "toris-k-indie-app-kit" / "skills" / "pricing-scenario"
        shutil.copytree(SKILL, source)
        project = parent / "기존 게임 project"
        project.mkdir()
        sentinel = project / "README.md"
        sentinel.write_text("Existing project, not the Kit.", encoding="utf-8")
        existing = snapshot(project)
        before = snapshot(source)
        self.assertEqual((source / "LICENSE").read_bytes(),
                         (ROOT / "LICENSE").read_bytes())

        prefix = ".agents" if host == "codex" else ".claude"
        relative = prefix + "/skills/pricing-scenario"
        dest = project / relative
        copy_args = self.documented_args(host + "-copy",
                                         ["-c", COPY_CODE, SOURCE, relative])
        copied = self.run_command(copy_args, project)
        self.assertEqual(copied.returncode, 0, copied.stderr)
        self.assertEqual(snapshot(source), before)
        self.assertEqual(snapshot(dest), before)
        self.assertEqual(snapshot(project), {
            **existing, **{f"{relative}/{p}": v for p, v in before.items()}
        })

        skill_text = (dest / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("name: pricing-scenario\n", skill_text)
        self.assertIn(relative, skill_text)
        self.assertTrue((dest / "scripts/generate_workbook.py").is_file())

        # Repeated copy fails and preserves the installed skill, source and project.
        after_install = snapshot(project)
        self.assertNotEqual(self.run_command(copy_args, project).returncode, 0)
        self.assertEqual(snapshot(project), after_install)

        generate_args = self.documented_args(
            host + "-generate",
            [relative + "/scripts/generate_workbook.py",
             "--input", relative + "/assets/scenario-input.json",
             "--output", "pricing-demo.xlsx"],
        )
        generated = self.run_command(generate_args, project)
        self.assertEqual(generated.returncode, 0, generated.stderr)
        output = project / "pricing-demo.xlsx"
        self.assertEqual(output.read_bytes(),
                         (source / "assets/pricing-scenario.xlsx").read_bytes())

        # Real sheet formula/cache check for the two scenarios presented in the guide.
        with ZipFile(output) as archive:
            self.assertIsNone(archive.testzip())
            results = ET.fromstring(archive.read("xl/worksheets/sheet3.xml"))
            cells = {c.get("r"): c for c in results.findall(".//m:c", NS)}
            for row, profit, break_even in ((3, 440100, 174), (4, 91500, 261)):
                for column, expected in (("J", profit), ("K", break_even)):
                    cell = cells[f"{column}{row}"]
                    self.assertIsNotNone(cell.find("m:f", NS))
                    self.assertEqual(int(cell.findtext("m:v", "", NS)), expected)
        # The only new output is the workbook; retries never overwrite it.
        after_generate = snapshot(project)
        self.assertEqual(set(after_generate) - set(after_install), {"pricing-demo.xlsx"})
        self.assertEqual({k: after_generate[k] for k in after_install}, after_install)
        self.assertEqual(self.run_command(generate_args, project).returncode, 2)
        self.assertEqual(snapshot(project), after_generate)
        self.assertEqual(snapshot(source), before)

    def test_codex_project_layout(self):
        self.check_project("codex")

    def test_claude_code_project_layout(self):
        self.check_project("claude")


if __name__ == "__main__":
    unittest.main()
