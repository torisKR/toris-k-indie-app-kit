"""Check that actual editable sample formats share the synthetic brief."""
import importlib.util
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/proposal-business-plan"
ASSETS = SKILL / "assets"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
EXPECTED = [
    "Orbit Garden Lite",
    "Two-screen local prototype",
    "KRW 460,000 subtotal",
    "two weeks from approval",
    "five discovery interviews",
    "No verified revenue",
    "cold launch",
    "need approval",
]
OUTPUTS = ("proposal-demo.docx", "proposal-demo.pptx", "proposal-demo.pdf")


class BusinessSkillExamples(unittest.TestCase):
    def check_package(self, package):
        self.assertIsNone(package.testzip())
        self.assertFalse(any("vbaProject" in k or "externalLink" in k
                             for k in package.namelist()))
        for name in package.namelist():
            if name.endswith(".rels"):
                root = ET.fromstring(package.read(name))
                for relation in root:
                    self.assertNotEqual(relation.get("TargetMode"), "External")
                    self.assertNotIn("://", relation.get("Target", ""))

    def inspect(self, directory):
        with ZipFile(directory / OUTPUTS[0]) as package:
            self.check_package(package)
            doc = ET.fromstring(package.read("word/document.xml"))
            text = " ".join(e.text or "" for e in doc.iter(W + "t"))
            for fact in EXPECTED:
                self.assertIn(fact, text)
            self.assertIn("FICTIONAL EXAMPLE", text)
            self.assertGreater(len(list(doc.iter(W + "p"))), 10)
        with ZipFile(directory / OUTPUTS[1]) as package:
            self.check_package(package)
            deck = ET.fromstring(package.read("ppt/presentation.xml"))
            self.assertEqual(len(list(deck.iter(P + "sldId"))), 4)
            size = deck.find(P + "sldSz")
            self.assertGreater(int(size.get("cx")), int(size.get("cy")))
            slides = []
            for i in range(1, 5):
                slide = ET.fromstring(package.read(f"ppt/slides/slide{i}.xml"))
                slide_text = " ".join(e.text or "" for e in slide.iter(A + "t"))
                self.assertIn("SYNTHETIC EXAMPLE", slide_text)
                slides.append(slide_text)
            text = " ".join(slides)
            for fact in EXPECTED:
                self.assertIn(fact, text)
        # The sample PDF stream is deliberately uncompressed and contains
        # literal English text. A local rendering pass additionally checked
        # the actual A4 page and text extraction.
        pdf = (directory / OUTPUTS[2]).read_bytes()
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertTrue(pdf.rstrip().endswith(b"%%EOF"))
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", pdf)), 1)
        for fact in EXPECTED:
            self.assertIn(fact.encode(), pdf)
        self.assertIn(b"FICTIONAL EXAMPLE", pdf)
        self.assertNotIn(b"/URI", pdf)

    def test_checked_in_editable_formats_and_pdf(self):
        self.inspect(ASSETS)

    @unittest.skipUnless(
        all(importlib.util.find_spec(p) for p in ("docx", "pptx", "reportlab")),
        "optional proposal sample dependencies are not installed",
    )
    def test_optional_generator_actual_outputs_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            command = [
                sys.executable, "-B", str(SKILL / "scripts/generate_demo.py"),
                "--output-dir", temp,
            ]
            result = subprocess.run(command, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.inspect(folder)
            before = {name: (folder / name).read_bytes() for name in OUTPUTS}
            refused = subprocess.run(command, capture_output=True, text=True, timeout=30)
            self.assertEqual(refused.returncode, 2)
            self.assertEqual({name: (folder / name).read_bytes() for name in OUTPUTS}, before)

if __name__ == "__main__":
    unittest.main()
