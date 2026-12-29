"""Actual immutable-input, formula, numeric and publishing contract."""
import copy
import hashlib
import importlib.util
import itertools
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/business-model"
GENERATOR = SKILL / "scripts/generate_cashflow_workbook.py"
SAMPLE = SKILL / "assets/cashflow-input.json"
WORKBOOK = SKILL / "assets/cashflow-example.xlsx"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
FIELDS = ("net_platform_receipts_krw", "other_cash_receipts_krw",
          "operating_cash_paid_krw", "separately_paid_tax_fee_krw")
LIMIT = 1_000_000_000_000


def read_cells(book, number):
    tree = ET.fromstring(book.read(f"xl/worksheets/sheet{number}.xml"))
    out = {}
    for c in tree.findall(".//m:c", NS):
        formula = c.find("m:f", NS)
        value = c.find("m:v", NS)
        if value is None:
            text = c.find("m:is/m:t", NS)
            payload = text.text
        else:
            payload = value.text if c.get("t") == "str" else int(value.text)
        out[c.get("r")] = (None if formula is None else formula.text, payload)
    return out


def expectations(doc):
    """Independent direct cumulative-sum oracle; no generator imports."""
    series = doc["months"]
    opening = doc["starting_cash_krw"]
    floor = doc["reserve_floor_krw"]
    inflows = [sum(m[key] for key in FIELDS[:2]) for m in series]
    outflows = [sum(m[key] for key in FIELDS[2:]) for m in series]
    # Independently compute balances as a prefix sum of separate totals.
    closes = [opening + sum(inflows[:i + 1]) - sum(outflows[:i + 1]) for i in range(12)]
    negative = [i for i, close in enumerate(closes) if close < 0]
    below = [i for i, close in enumerate(closes) if close < floor]
    rows = [(m["month"], ([opening] + closes)[i], inflows[i], outflows[i],
             inflows[i] - outflows[i], closes[i], closes[i] - floor,
             "NEGATIVE" if i in negative else "NON_NEGATIVE",
             "BELOW_FLOOR" if i in below else "AT_OR_ABOVE_FLOOR")
            for i, m in enumerate(series)]
    summary = (
        opening, floor, sum(inflows), sum(outflows), sum(inflows) - sum(outflows),
        closes[-1], min(closes),
        series[negative[0]]["month"] if negative else "NONE_IN_12_MONTHS",
        series[below[0]]["month"] if below else "NONE_IN_12_MONTHS",
        len(negative), len(below),
    )
    return rows, summary


class CashflowWorkbookTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="kindie cash ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.input = self.root / "input.json"
        self.output = self.root / "output.xlsx"
        self.doc = json.loads(SAMPLE.read_text(encoding="utf-8"))

    def write(self, doc):
        self.input.write_text(json.dumps(doc, ensure_ascii=True), encoding="utf-8")

    def call(self, *, source=None, output=None, extra=()):
        return subprocess.run([sys.executable, "-B", str(GENERATOR), "--input", str(source or self.input),
                               "--output", str(output or self.output), *extra], cwd=ROOT, capture_output=True,
                              env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}, timeout=20)

    def verify_invalid(self, result):
        self.assertEqual((result.returncode, result.stdout), (2, b""), result.stderr)
        self.assertTrue(result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.root.glob(".cashflow-*.tmp")), [])

    def assert_model(self, doc, destination):
        expected_rows, expected_summary = expectations(doc)
        with ZipFile(destination) as archive:
            allowed = {"[Content_Types].xml", "_rels/.rels", "xl/workbook.xml", "xl/_rels/workbook.xml.rels",
                       "xl/styles.xml", *(f"xl/worksheets/sheet{i}.xml" for i in range(1, 5))}
            self.assertEqual(set(archive.namelist()), allowed)
            self.assertEqual(archive.testzip(), None)
            self.assertTrue(all(b'TargetMode="External"' not in archive.read(n) for n in archive.namelist()))
            workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            self.assertEqual([s.get("name") for s in workbook.findall(".//m:sheet", NS)],
                             ["Summary", "Guide", "Inputs", "CashFlow"])
            self.assertEqual(workbook.find("m:calcPr", NS).get("calcMode"), "auto")
            guide = read_cells(archive, 2)
            self.assertEqual(guide["A1"], (None, "12개월 유동성 계획"))
            self.assertIn("월말", guide["B1"][1])
            self.assertTrue(all(f is None for f, _ in guide.values()))
            inputs = read_cells(archive, 3)
            self.assertTrue(all(f is None for f, _ in inputs.values()))
            self.assertEqual(inputs["B2"], (None, doc["starting_cash_krw"]))
            self.assertEqual(inputs["B3"], (None, doc["reserve_floor_krw"]))
            for r, month in enumerate(doc["months"], 6):
                self.assertEqual(inputs[f"A{r}"], (None, month["month"]))
                for col, key in zip("BCDE", FIELDS):
                    self.assertEqual(inputs[f"{col}{r}"], (None, month[key]))
            flow = read_cells(archive, 4)
            for i, values in enumerate(expected_rows, 2):
                j = i + 4
                formulas = (
                    f"Inputs!A{j}", "Inputs!B2" if i == 2 else f"F{i-1}",
                    f"SUM(Inputs!B{j}:C{j})", f"SUM(Inputs!D{j}:E{j})",
                    f"C{i}-D{i}", f"B{i}+E{i}", f"F{i}-Inputs!B3",
                    f'IF(F{i}<0,"NEGATIVE","NON_NEGATIVE")',
                    f'IF(G{i}<0,"BELOW_FLOOR","AT_OR_ABOVE_FLOOR")',
                )
                for c, expected, formula in zip("ABCDEFGHI", values, formulas):
                    self.assertEqual(flow[f"{c}{i}"], (formula, expected), f"{c}{i}")
            summary = read_cells(archive, 1)
            summary_formulas = (
                "Inputs!B2", "Inputs!B3", "SUM(CashFlow!C2:C13)", "SUM(CashFlow!D2:D13)",
                "B4-B5", "CashFlow!F13", "MIN(CashFlow!F2:F13)",
                'IF(COUNTIF(CashFlow!H2:H13,"NEGATIVE")=0,"NONE_IN_12_MONTHS",INDEX(CashFlow!A2:A13,MATCH("NEGATIVE",CashFlow!H2:H13,0)))',
                'IF(COUNTIF(CashFlow!I2:I13,"BELOW_FLOOR")=0,"NONE_IN_12_MONTHS",INDEX(CashFlow!A2:A13,MATCH("BELOW_FLOOR",CashFlow!I2:I13,0)))',
                'COUNTIF(CashFlow!H2:H13,"NEGATIVE")', 'COUNTIF(CashFlow!I2:I13,"BELOW_FLOOR")',
            )
            for i, (v, formula) in enumerate(zip(expected_summary, summary_formulas), 2):
                self.assertEqual(summary[f"B{i}"], (formula, v), f"Summary B{i}")
            # All computed cells have actual formula nodes, not literal formula-like strings.
            self.assertEqual(sum(f is not None for f, _ in flow.values()), 108)
            self.assertEqual(sum(f is not None for f, _ in summary.values()), 11)
            validation = ET.fromstring(archive.read("xl/worksheets/sheet3.xml"))
            rules = validation.findall(".//m:dataValidation", NS)
            self.assertEqual({r.get("sqref") for r in rules}, {"B2", "B3", "B6:E17"})
        return expected_rows, expected_summary

    def run_model(self, doc):
        self.write(doc)
        snapshot = (self.input.read_bytes(), self.input.stat().st_mtime_ns, self.input.stat().st_mode)
        p = self.call()
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        self.assertEqual(snapshot, (self.input.read_bytes(), self.input.stat().st_mtime_ns, self.input.stat().st_mode))
        self.assertEqual(list(self.root.glob(".cashflow-*.tmp")), [])
        try:
            return self.assert_model(doc, self.output)
        finally:
            self.output.unlink()

    def test_example_deterministic_and_actual_formula_values(self):
        self.write(self.doc)
        p = self.call()
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        self.assertEqual(self.output.read_bytes(), WORKBOOK.read_bytes())
        rows, summary = self.assert_model(self.doc, self.output)
        self.assertEqual(summary, (2200000, 500000, 5800000, 7750000, -1950000,
                                   250000, -350000, "2027-06", "2027-05", 1, 4))
        self.assertEqual(rows[8][5], 0)
        self.assertEqual(rows[8][7], "NON_NEGATIVE")
        self.assertEqual(rows[9][6], 0)
        self.assertEqual(rows[9][8], "AT_OR_ABOVE_FLOOR")
        first = self.output.read_bytes()
        self.output.unlink()
        reordered = {k: v for k, v in reversed(list(self.doc.items()))}
        reordered["months"] = [dict(reversed(list(m.items()))) for m in reordered["months"]]
        self.write(reordered)
        self.assertEqual(self.call().returncode, 0)
        self.assertEqual(self.output.read_bytes(), first)

    def test_balances_carry_and_boundary_states(self):
        for initial, floor, receipts, expenses in (
            (0, 0, 0, 0), (1, 1, 0, 0), (-1, 0, 0, 0),
            (0, 1, 1, 0), (0, 0, 0, 1), (LIMIT, LIMIT, LIMIT, 0),
            (-LIMIT, LIMIT, 0, LIMIT),
        ):
            with self.subTest(initial=initial, floor=floor, receipt=receipts, expense=expenses):
                doc = copy.deepcopy(self.doc)
                doc.update(starting_cash_krw=initial, reserve_floor_krw=floor)
                for m in doc["months"]:
                    m.update(dict(zip(FIELDS, (receipts, receipts, expenses, expenses))))
                self.run_model(doc)

    def test_randomized_models_and_calendar_boundaries(self):
        rng = random.Random(124)
        for i, start in enumerate(("1900-01", "1999-12", "2027-11", "2099-12", "9999-01",
                                  "2000-02", "2028-12", "2027-01") * 3):
            year, month = map(int, start.split("-"))
            doc = copy.deepcopy(self.doc)
            doc["start_month"] = start
            doc["starting_cash_krw"] = rng.randrange(-LIMIT, LIMIT + 1)
            doc["reserve_floor_krw"] = rng.randrange(LIMIT + 1)
            for j, entry in enumerate(doc["months"]):
                # Independent year rollover using integer month number from year zero.
                ordinal = year * 12 + month - 1 + j
                y, mon = divmod(ordinal, 12)
                entry["month"] = f"{y:04}-{mon + 1:02}"
                entry.update({key: rng.randrange(LIMIT + 1) if (i + j) % 3 else rng.randrange(0, 2) for key in FIELDS})
            self.run_model(doc)

    def test_schema_and_amount_refusals(self):
        edits = [
            lambda v: v.update(schema_version=True),
            lambda v: v.update(schema_version=2),
            lambda v: v.update(start_month="9999-02"),
            lambda v: v.update(start_month="1899-01"),
            lambda v: v.update(start_month="2027-1"),
            lambda v: v.update(start_month="2027-13"),
            lambda v: v.update(starting_cash_krw=LIMIT+1),
            lambda v: v.update(starting_cash_krw=-LIMIT-1),
            lambda v: v.update(reserve_floor_krw=-1),
            lambda v: v.update(reserve_floor_krw=True),
            lambda v: v.update(reserve_floor_krw=1.0),
            lambda v: v.update(extra="unmodeled"),
            lambda v: v["months"].pop(),
            lambda v: v["months"].append(v["months"][-1]),
            lambda v: v["months"].reverse(),
            lambda v: v["months"][0].update(month="2027-02"),
            lambda v: v["months"][0].pop(FIELDS[0]),
            lambda v: v["months"][0].update(currency="USD"),
        ]
        for field, wrong in itertools.product(FIELDS, (-1, LIMIT+1, True, 1.25, "2", None)):
            edits.append(lambda v, f=field, w=wrong: v["months"][0].update({f: w}))
        for edit in edits:
            doc = copy.deepcopy(self.doc)
            edit(doc)
            self.write(doc)
            self.verify_invalid(self.call())

    def test_invalid_input_bytes_and_size_bound(self):
        for raw in (b"{}", b"[]", b'{"schema_version":1,"schema_version":1}', b'{"a":NaN}',
                    b'{"a":Infinity}', b'{"a":10000000000000}', b"\xff", b"\xef\xbb\xbf{}",
                    b"[" * 2000 + b"]" * 2000, b" " * 65537):
            self.input.write_bytes(raw)
            self.verify_invalid(self.call())
        self.write(self.doc)
        raw = self.input.read_bytes()
        self.input.write_bytes(raw + b" " * (65536 - len(raw)))
        self.assertEqual(self.call().returncode, 0)
        self.output.unlink()
        self.input.write_bytes(self.input.read_bytes() + b" ")
        self.verify_invalid(self.call())

    def test_new_output_only_and_option_boundaries(self):
        self.write(self.doc)
        self.output.write_bytes(b"original unrelated synthetic file")
        before = (self.output.read_bytes(), self.output.stat().st_mtime_ns)
        p = self.call()
        self.assertEqual(p.returncode, 2)
        self.assertEqual(before, (self.output.read_bytes(), self.output.stat().st_mtime_ns))
        self.assertFalse(list(self.root.glob(".cashflow-*.tmp")))
        self.output.unlink()
        self.verify_invalid(self.call(output=self.root / "gone" / "output.xlsx"))
        self.verify_invalid(self.call(output=self.root / "output.csv"))
        self.verify_invalid(self.call(extra=("--input", str(self.input))))
        self.verify_invalid(self.call(extra=("--output", str(self.output))))
        self.verify_invalid(self.call(extra=("--out", "wrong.xlsx")))
        self.verify_invalid(self.call(source=self.root / "missing.json"))
        self.verify_invalid(self.call(source=self.root))
        self.output.mkdir()
        p = self.call()
        self.assertEqual(p.returncode, 2)
        self.assertTrue(self.output.is_dir())
        self.assertFalse(list(self.root.glob(".cashflow-*.tmp")))

    def test_existing_links_are_not_read_or_overwritten(self):
        self.write(self.doc)
        target = self.root / "target.xlsx"
        target.write_bytes(b"SYNTHETIC")
        alias = self.root / "alias.json"
        try:
            alias.symlink_to(self.input)
            self.output.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("symlink fixtures unavailable")
        self.assertEqual(self.call().returncode, 2)
        self.assertTrue(self.output.is_symlink())
        self.assertEqual(target.read_bytes(), b"SYNTHETIC")
        self.output.unlink()
        self.verify_invalid(self.call(source=alias))
        self.assertEqual(target.read_bytes(), b"SYNTHETIC")

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO unavailable")
    def test_fifo_input_refused_without_blocking(self):
        source = self.root / "queue"
        os.mkfifo(source)
        self.verify_invalid(self.call(source=source))

    def test_staged_failure_does_not_publish_partial(self):
        self.write(self.doc)
        # Test only generator's own local temporary I/O on a synthetic directory.
        spec = importlib.util.spec_from_file_location("cashflow_workbook_test", GENERATOR)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        self.addCleanup(sys.modules.pop, spec.name, None)
        spec.loader.exec_module(module)
        with patch.object(module.os, "link", side_effect=OSError("synthetic denied publication")):
            with self.assertRaises(OSError):
                module.publish_new(self.output, b"complete synthetic payload")
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.root.glob(".cashflow-*.tmp")))

    def test_optional_reader_sees_real_formulas_and_cash_caches(self):
        try:
            import openpyxl
        except ImportError:
            self.skipTest("optional XLSX reader unavailable")
        formulas = openpyxl.load_workbook(WORKBOOK, data_only=False)
        cached = openpyxl.load_workbook(WORKBOOK, data_only=True)
        self.assertEqual(formulas["CashFlow"]["B3"].value, "=F2")
        self.assertTrue(formulas["Summary"]["B9"].value.startswith("=IF(COUNTIF("))
        expected_rows, expected_summary = expectations(self.doc)
        self.assertEqual(tuple(tuple(row) for row in cached["CashFlow"].iter_rows(
            min_row=2, max_row=13, values_only=True)), tuple(expected_rows))
        self.assertEqual(tuple(cached["Summary"].cell(i, 2).value for i in range(2, 13)), expected_summary)
        formulas.close()
        cached.close()


if __name__ == "__main__":
    unittest.main()
