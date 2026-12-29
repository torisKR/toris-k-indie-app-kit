"""Run the real generator CLI and check the resulting XLSX as a package."""
from decimal import Decimal, ROUND_HALF_UP
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/quote-pnl-workbook/scripts/generate_workbook.py"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


class QuoteWorkbookTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def invoke(self, file, *options):
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "--output", str(file), *options],
            capture_output=True, text=True, timeout=10,
        )

    def load(self, file):
        with ZipFile(file) as package:
            self.assertIsNone(package.testzip())
            self.assertEqual(set(package.namelist()), {
                "[Content_Types].xml", "_rels/.rels", "xl/workbook.xml",
                "xl/_rels/workbook.xml.rels", "xl/styles.xml",
                "xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml",
                "xl/worksheets/sheet3.xml",
            })
            for name in package.namelist():
                xml = ET.fromstring(package.read(name))
                if name.endswith(".rels"):
                    self.assertTrue(all(
                        r.tag == REL + "Relationship" and
                        r.get("TargetMode") != "External" and
                        "://" not in r.get("Target", "") and
                        ".." not in r.get("Target", "").split("/")
                        for r in xml
                    ))
            workbook = ET.fromstring(package.read("xl/workbook.xml"))
            self.assertEqual([s.get("name") for s in workbook.findall("m:sheets/m:sheet", NS)],
                             ["Assumptions", "Quote", "PnL"])
            self.assertEqual(workbook.find("m:calcPr", NS).get("fullCalcOnLoad"), "1")
            sheets = []
            for i in range(1, 4):
                worksheet = ET.fromstring(package.read(f"xl/worksheets/sheet{i}.xml"))
                self.assertEqual(worksheet.find("m:sheetViews/m:sheetView/m:pane", NS).get("state"), "frozen")
                sheets.append({c.get("r"): c for c in worksheet.findall("m:sheetData/m:row/m:c", NS)})
            return sheets

    def value(self, sheet, ref):
        cell = sheet[ref]
        if cell.get("t") == "inlineStr":
            return cell.findtext("m:is/m:t", "", NS)
        return Decimal(cell.findtext("m:v", "", NS))

    def formula(self, sheet, ref, expression, expected):
        self.assertEqual(sheet[ref].findtext("m:f", "", NS), expression)
        self.assertEqual(self.value(sheet, ref), expected)

    def validate(self, file, vat, rate):
        assumptions, quote, pnl = self.load(file)
        self.assertEqual(self.value(assumptions, "B2"), "YES" if vat else "NO")
        self.assertEqual(self.value(assumptions, "B3"), rate)
        self.assertEqual(self.value(assumptions, "B5"), "KRW")
        amounts = []
        for i in (2, 3, 4):
            independent = self.value(quote, f"B{i}") * self.value(quote, f"C{i}")
            self.formula(quote, f"D{i}", f"B{i}*C{i}", independent)
            amounts.append(independent)
        subtotal = sum(amounts)
        self.assertEqual(subtotal, 460_000)
        self.formula(quote, "D6", "SUM(D2:D4)", subtotal)
        tax = (subtotal * rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP) if vat else 0
        self.formula(quote, "D7", 'IF(Assumptions!B2="YES",ROUND(D6*Assumptions!B3,0),0)', tax)
        self.formula(quote, "D8", "SUM(D6:D7)", subtotal + tax)
        self.formula(pnl, "B2", "Quote!D6", subtotal)
        revenue = subtotal + self.value(pnl, "B3")
        cost = sum(self.value(pnl, f"B{i}") for i in (6, 7, 8))
        self.formula(pnl, "B4", "SUM(B2:B3)", revenue)
        self.formula(pnl, "B9", "SUM(B6:B8)", cost)
        self.formula(pnl, "B10", "B4-B9", revenue - cost)
        self.assertEqual(revenue - cost, 450_000)

    def test_explicit_assumption_and_no_assumption(self):
        for vat, rate, args in (
            (True, Decimal("0.10"), ("--vat", "yes", "--vat-rate", "0.10")),
            (False, Decimal("0"), ("--vat", "no")),
            (True, Decimal("0.1234"), ("--vat", "yes", "--vat-rate", "0.1234")),
        ):
            with self.subTest(args=args):
                file = self.folder / "quote.xlsx"
                result = self.invoke(file, *args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.validate(file, vat, rate)
                file.unlink()

    def test_deterministic_and_no_overwrite(self):
        first = self.folder / "first.xlsx"
        second = self.folder / "second.XLSX"
        args = ("--vat", "yes", "--vat-rate", "0.10")
        self.assertEqual(self.invoke(first, *args).returncode, 0)
        self.assertEqual(self.invoke(second, *args).returncode, 0)
        checksum = hashlib.sha256(first.read_bytes()).digest()
        self.assertEqual(first.read_bytes(), second.read_bytes())
        self.assertEqual(self.invoke(first, "--vat", "no").returncode, 2)
        self.assertEqual(hashlib.sha256(first.read_bytes()).digest(), checksum)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["first.xlsx", "second.XLSX"])

    def test_checked_in_sample_matches_generator(self):
        file = self.folder / "sample.xlsx"
        result = self.invoke(file, "--vat", "yes", "--vat-rate", "0.10")
        self.assertEqual(result.returncode, 0, result.stderr)
        original = ROOT / "skills/quote-pnl-workbook/assets/quote-synthetic.xlsx"
        self.assertEqual(file.read_bytes(), original.read_bytes())
        self.validate(original, True, Decimal("0.10"))

    def test_bad_args_do_not_create_file(self):
        file = self.folder / "bad.xlsx"
        for args in (
            (), ("--vat", "yes"), ("--vat", "no", "--vat-rate", "0.10"),
            ("--vat", "yes", "--vat-rate", "-0.1"),
            ("--vat", "yes", "--vat-rate", "NaN"),
            ("--vat", "yes", "--vat-rate", "1.1"),
            ("--vat", "yes", "--vat-rate", "0.12345"),
        ):
            self.assertEqual(self.invoke(file, *args).returncode, 2, args)
            self.assertFalse(file.exists(), args)
        invalid = self.folder / "bad.csv"
        self.assertEqual(self.invoke(invalid, "--vat", "no").returncode, 2)
        self.assertFalse(invalid.exists())

if __name__ == "__main__":
    unittest.main()
