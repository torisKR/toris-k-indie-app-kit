"""Exercise the real pricing CLI and independently verify actual XLSX formulas."""
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP
import importlib.util
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/pricing-scenario"
SCRIPT = SKILL / "scripts/generate_workbook.py"
EX_INPUT = SKILL / "assets/scenario-input.json"
EX_WORKBOOK = SKILL / "assets/pricing-scenario.xlsx"
M = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
BASE = dict(name="Example", visitors=10000, conversion_bp=150, price_krw=4900,
            variable_cost_krw=600, fee_bp=1700, fixed_cost_krw=600000)


def independent(row):
    def whole(value, mode):
        return int(value.quantize(Decimal(1), rounding=mode))
    conv = Decimal(row["conversion_bp"]) / Decimal(10000)
    fee_rate = Decimal(row["fee_bp"]) / Decimal(10000)
    units = whole(Decimal(row["visitors"]) * conv, ROUND_FLOOR)
    price = row["price_krw"]
    var = row["variable_cost_krw"]
    fixed = row["fixed_cost_krw"]
    fee = whole(Decimal(price) * fee_rate, ROUND_HALF_UP)
    gross = units * price
    unit_margin = price - var - fee
    contribution = unit_margin * units
    profit = contribution - fixed
    if unit_margin > 0:
        required = whole(Decimal(fixed) / Decimal(unit_margin), ROUND_CEILING)
        # Independently check minimality of the threshold.
        assert required * unit_margin >= fixed
        if required:
            assert (required - 1) * unit_margin < fixed
    else:
        required = "N/A" if fixed else 0
    if required == "N/A":
        required_visitors = "N/A"
    elif required == 0:
        required_visitors = 0
    elif not conv:
        required_visitors = "N/A"
    else:
        required_visitors = whole(Decimal(required) / conv, ROUND_CEILING)
        assert whole(Decimal(required_visitors) * conv, ROUND_FLOOR) >= required
        assert whole(Decimal(required_visitors - 1) * conv, ROUND_FLOOR) < required
    if not fixed and unit_margin <= 0:
        status = "ZERO_FIXED_COST_NO_POSITIVE_MARGIN"
    elif unit_margin <= 0:
        status = "NO_BREAK_EVEN"
    elif not conv:
        status = "ZERO_FIXED_COST" if not fixed else "NO_CONVERSION"
    else:
        status = "AT_OR_ABOVE_BREAK_EVEN" if profit >= 0 else "BELOW_BREAK_EVEN"
    return [
        row["name"], units, gross, fee, units * fee, units * var, gross - units * fee,
        unit_margin, contribution, profit, required, required_visitors,
        "REVENUE" if gross else "ZERO_REVENUE",
        "NEGATIVE_MARGIN" if unit_margin < 0 else ("POSITIVE_MARGIN" if unit_margin > 0 else "ZERO_MARGIN"),
        status,
    ]


def expected_expressions(i):
    return [
        f"Inputs!A{i}",
        f"QUOTIENT(Inputs!B{i}*Inputs!C{i},10000)",
        f"B{i}*Inputs!D{i}",
        f"QUOTIENT(Inputs!D{i}*Inputs!F{i}+5000,10000)",
        f"B{i}*D{i}",
        f"B{i}*Inputs!E{i}",
        f"C{i}-E{i}",
        f"Inputs!D{i}-D{i}-Inputs!E{i}",
        f"G{i}-F{i}",
        f"I{i}-Inputs!G{i}",
        f'IF(H{i}>0,QUOTIENT(Inputs!G{i}+H{i}-1,H{i}),IF(Inputs!G{i}=0,0,"N/A"))',
        f'IF(ISNUMBER(K{i}),IF(K{i}=0,0,IF(Inputs!C{i}=0,"N/A",QUOTIENT(K{i}*10000+Inputs!C{i}-1,Inputs!C{i}))),"N/A")',
        f'IF(C{i}=0,"ZERO_REVENUE","REVENUE")',
        f'IF(H{i}=0,"ZERO_MARGIN",IF(H{i}<0,"NEGATIVE_MARGIN","POSITIVE_MARGIN"))',
        f'IF(H{i}<=0,IF(Inputs!G{i}=0,"ZERO_FIXED_COST_NO_POSITIVE_MARGIN","NO_BREAK_EVEN"),'
        f'IF(Inputs!C{i}=0,IF(K{i}=0,"ZERO_FIXED_COST","NO_CONVERSION"),'
        f'IF(B{i}>=K{i},"AT_OR_ABOVE_BREAK_EVEN","BELOW_BREAK_EVEN")))',
    ]


class PricingScenarioTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.input = self.folder / "input.json"
        self.output = self.folder / "output.xlsx"

    def invoke(self, source=None, output=None):
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "--input", str(source or self.input),
             "--output", str(output or self.output)],
            capture_output=True, text=True, timeout=10,
        )

    def write(self, rows, period="Synthetic validation month"):
        data = dict(schema_version=1, period=period, scenarios=rows)
        self.input.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return data

    def parse(self, workbook):
        with ZipFile(workbook) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()), {
                "[Content_Types].xml", "_rels/.rels", "xl/workbook.xml",
                "xl/_rels/workbook.xml.rels", "xl/styles.xml",
                "xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml",
                "xl/worksheets/sheet3.xml",
            })
            for path in z.namelist():
                parsed = ET.fromstring(z.read(path))
                if path.endswith(".rels"):
                    for rel in parsed:
                        self.assertNotEqual(rel.get("TargetMode"), "External")
                        self.assertNotIn("://", rel.get("Target", ""))
            w = ET.fromstring(z.read("xl/workbook.xml"))
            self.assertEqual([x.get("name") for x in w.findall("m:sheets/m:sheet", M)],
                             ["Guide", "Inputs", "Results"])
            self.assertEqual(w.find("m:calcPr", M).get("forceFullCalc"), "1")
            sheets = [ET.fromstring(z.read(f"xl/worksheets/sheet{i}.xml")) for i in range(1, 4)]
            for sheet in sheets:
                self.assertEqual(sheet.find("m:sheetViews/m:sheetView/m:pane", M).get("state"), "frozen")
            return sheets

    def validate(self, workbook, source):
        guide, inputs, results = self.parse(workbook)
        self.assertIn(source["period"], [
            x.text for x in guide.findall(".//m:is/m:t", M)
        ])
        validations = inputs.find("m:dataValidations", M)
        self.assertEqual(validations.get("count"), "7")
        self.assertEqual(len(list(validations)), 7)
        in_cells = {x.get("r"): x for x in inputs.findall(".//m:sheetData/m:row/m:c", M)}
        out_cells = {x.get("r"): x for x in results.findall(".//m:sheetData/m:row/m:c", M)}
        self.assertEqual(len(in_cells), (1+len(source["scenarios"]))*7)
        self.assertEqual(len(out_cells), (1+len(source["scenarios"]))*15)
        for i, scenario in enumerate(source["scenarios"], 2):
            self.assertEqual(in_cells[f"A{i}"].get("t"), "inlineStr")
            self.assertEqual(in_cells[f"A{i}"].findtext("m:is/m:t", "", M), scenario["name"])
            self.assertIsNone(in_cells[f"A{i}"].find("m:f", M))
            for col, key in zip("BCDEFG", ("visitors", "conversion_bp", "price_krw",
                                          "variable_cost_krw", "fee_bp", "fixed_cost_krw")):
                self.assertEqual(int(in_cells[f"{col}{i}"].findtext("m:v", "", M)), scenario[key])
                self.assertIsNone(in_cells[f"{col}{i}"].find("m:f", M))
            values = independent(scenario)
            for col, exp, val in zip("ABCDEFGHIJKLMNO", expected_expressions(i), values):
                cell = out_cells[f"{col}{i}"]
                self.assertEqual(cell.findtext("m:f", "", M), exp)
                cache = cell.findtext("m:v", "", M)
                if isinstance(val, str):
                    self.assertEqual(cell.get("t"), "str")
                    self.assertEqual(cache, val)
                else:
                    self.assertEqual(int(cache), val)

    def test_checked_in_example_deterministic_and_complete(self):
        original = json.loads(EX_INPUT.read_text(encoding="utf-8"))
        before = (EX_INPUT.read_bytes(), EX_INPUT.stat().st_mtime_ns)
        result = self.invoke(EX_INPUT)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.output.read_bytes(), EX_WORKBOOK.read_bytes())
        self.assertEqual((EX_INPUT.read_bytes(), EX_INPUT.stat().st_mtime_ns), before)
        self.validate(self.output, original)
        self.validate(EX_WORKBOOK, original)

    def test_boundaries_and_deterministic_randomized_scenarios(self):
        rows = [
            dict(BASE, name="=1+1", visitors=9999, conversion_bp=1, price_krw=1,
                 fee_bp=5000, variable_cost_krw=0, fixed_cost_krw=1),
            dict(BASE, name="half-up tie", visitors=10000, conversion_bp=1, price_krw=1,
                 fee_bp=5000, variable_cost_krw=0, fixed_cost_krw=0),
            dict(BASE, name="max values", visitors=10000000, conversion_bp=10000,
                 price_krw=1000000, fee_bp=9999, variable_cost_krw=1000000, fixed_cost_krw=10000000000),
            dict(BASE, name="min positive margin", price_krw=1, variable_cost_krw=0,
                 fee_bp=0, fixed_cost_krw=10000000000, conversion_bp=1),
            dict(BASE, name="no costs or conversion", visitors=0, conversion_bp=0, price_krw=1,
                 variable_cost_krw=0, fee_bp=0, fixed_cost_krw=0),
            dict(BASE, name="zero everything", visitors=0, conversion_bp=0, price_krw=0,
                 variable_cost_krw=0, fee_bp=0, fixed_cost_krw=0),
            dict(BASE, name="exact threshold", visitors=100, conversion_bp=10000,
                 price_krw=500, variable_cost_krw=100, fee_bp=0, fixed_cost_krw=40000),
            dict(BASE, name="threshold below by one", visitors=99, conversion_bp=10000,
                 price_krw=500, variable_cost_krw=100, fee_bp=0, fixed_cost_krw=40000),
        ]
        rng = random.Random(101)
        for i in range(100-len(rows)):
            rows.append(dict(name=f"Scenario {i:03}", visitors=rng.randint(0, 10_000_000),
                             conversion_bp=rng.randint(0, 10000), price_krw=rng.randint(0, 1_000_000),
                             variable_cost_krw=rng.randint(0, 1_000_000), fee_bp=rng.randint(0, 10000),
                             fixed_cost_krw=rng.randint(0, 10_000_000_000)))
        source = self.write(rows, "Synthetic & 가상 기간")
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.validate(self.output, source)

    def test_refuses_existing_output_and_wrong_suffix(self):
        self.write([BASE])
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        before = (self.output.read_bytes(), self.output.stat().st_mtime_ns,
                  self.input.read_bytes(), self.input.stat().st_mtime_ns)
        self.assertEqual(self.invoke().returncode, 2)
        self.assertEqual((self.output.read_bytes(), self.output.stat().st_mtime_ns,
                          self.input.read_bytes(), self.input.stat().st_mtime_ns), before)
        other = self.folder / "output.csv"
        self.assertEqual(self.invoke(output=other).returncode, 2)
        self.assertFalse(other.exists())

    def test_invalid_inputs_no_partial_output(self):
        valid = dict(schema_version=1, period="Synthetic", scenarios=[BASE])
        invalid = [
            b"{" , b"\xef\xbb\xbf{}", b'{"x":"\xff"}', b'{"x": NaN}', b'{"x": 1.5}',
            b'{"schema_version":1,"schema_version":1,"period":"x","scenarios":[]}',
            b"x"*65537, b"["*4000+b"]"*4000,
        ]
        invalid.extend(json.dumps(o).encode() for o in (
            dict(valid, schema_version=True), dict(valid, schema_version=2),
            dict(valid, extra=1), dict(valid, scenarios=[]),
            dict(valid, scenarios=[dict(BASE, name=f"x{i}") for i in range(101)]),
            dict(valid, scenarios=[dict(BASE, name="A"), dict(BASE, name="a")]),
            dict(valid, scenarios=[dict(BASE, name="")]),
            dict(valid, scenarios=[dict(BASE, name="unsafe\x1b")]),
            dict(valid, scenarios=[dict(BASE, name="\ud800")]),
            dict(valid, period=""), dict(valid, period="bad\uFFFF"),
            dict(valid, scenarios=[dict(BASE, visitors=True)]),
            dict(valid, scenarios=[dict(BASE, visitors=-1)]),
            dict(valid, scenarios=[dict(BASE, visitors=10_000_001)]),
            dict(valid, scenarios=[dict(BASE, conversion_bp=10001)]),
            dict(valid, scenarios=[dict(BASE, conversion_bp=1.5)]),
            dict(valid, scenarios=[dict(BASE, price_krw=1_000_001)]),
            dict(valid, scenarios=[dict(BASE, variable_cost_krw=1_000_001)]),
            dict(valid, scenarios=[dict(BASE, fee_bp=10001)]),
            dict(valid, scenarios=[dict(BASE, fixed_cost_krw=10_000_000_001)]),
            dict(valid, scenarios=[dict(BASE, fixed_cost_krw=100_000_000_000)]),
            dict(valid, scenarios=[dict(BASE, extra="x")]),
            dict(valid, scenarios=[{k:v for k,v in BASE.items() if k != "fee_bp"}]),
        ))
        for n, bad in enumerate(invalid):
            with self.subTest(n=n):
                self.input.write_bytes(bad)
                before = (self.input.read_bytes(), self.input.stat().st_mtime_ns)
                result = self.invoke()
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertFalse(self.output.exists())
                self.assertEqual((self.input.read_bytes(), self.input.stat().st_mtime_ns), before)
        self.assertEqual(self.invoke(source=self.folder / "missing").returncode, 2)
        self.assertEqual(self.invoke(source=self.folder).returncode, 2)
        self.assertFalse(self.output.exists())

    def test_exact_64k_input_and_nonregular_path(self):
        case = self.write([BASE])
        data = self.input.read_bytes()
        exact = data + b" " * (65_536 - len(data))
        self.input.write_bytes(exact)
        self.assertEqual(self.invoke().returncode, 0)
        self.validate(self.output, case)
        self.output.unlink()
        self.input.write_bytes(exact + b" ")
        self.assertEqual(self.invoke().returncode, 2)
        self.assertFalse(self.output.exists())
        if hasattr(os, "mkfifo"):
            fifo = self.folder / "scenario.fifo"
            os.mkfifo(fifo)
            result = self.invoke(source=fifo)
            self.assertEqual(result.returncode, 2)
            self.assertIn("regular JSON file", result.stderr)
            self.assertFalse(self.output.exists())

    @unittest.skipUnless(importlib.util.find_spec("openpyxl"), "optional XLSX reader unavailable")
    def test_optional_independent_xlsx_reader(self):
        import openpyxl
        source = json.loads(EX_INPUT.read_text(encoding="utf-8"))
        with EX_WORKBOOK.open("rb") as stream:
            formulas = openpyxl.load_workbook(stream, data_only=False)
        with EX_WORKBOOK.open("rb") as stream:
            cached = openpyxl.load_workbook(stream, data_only=True)
        try:
            self.assertEqual(formulas.sheetnames, ["Guide", "Inputs", "Results"])
            self.assertEqual(formulas["Inputs"].freeze_panes, "B2")
            self.assertEqual(len(formulas["Inputs"].data_validations.dataValidation), 7)
            for i, scenario in enumerate(source["scenarios"], 2):
                self.assertEqual([c.value for c in formulas["Results"][i]],
                                 ["="+e for e in expected_expressions(i)])
                self.assertEqual([c.value for c in cached["Results"][i]], independent(scenario))
        finally:
            formulas.close()
            cached.close()


if __name__ == "__main__":
    unittest.main()
