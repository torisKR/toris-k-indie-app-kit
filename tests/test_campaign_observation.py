"""Actual local campaign observation CLI, synthetic aggregate-only fixtures."""
import copy
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP, localcontext
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/validation-growth-strategy"
SCRIPT = SKILL / "scripts/summarize_campaign.py"
EXAMPLE = SKILL / "assets/campaign-input.json"
PARTIAL = SKILL / "assets/campaign-partial-input.json"


class CampaignObservation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="kindie observation ")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "PRIVATE_PATH input.json"
        self.doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.save()

    def save(self, value=None):
        self.path.write_text(json.dumps(self.doc if value is None else value, ensure_ascii=True),
                             encoding="utf-8")

    def call(self, output="json", path=None, extra=(), env=None):
        args = [sys.executable, "-B", str(SCRIPT), "--input", str(self.path if path is None else path)]
        if output is not None:
            args += ["--output", output]
        return subprocess.run([*args, *extra], cwd=ROOT, capture_output=True,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})},
                              timeout=20)

    def snap(self):
        return {p.name: (p.lstat().st_mode, p.lstat().st_mtime_ns,
                         hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() and not p.is_symlink() else None)
                for p in self.root.iterdir()}

    def report(self, result, expected):
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertEqual(result.stderr, b"")
        self.assertTrue(result.stdout.endswith(b"\n"))
        self.assertNotIn(b"PRIVATE_PATH", result.stdout)
        self.assertNotIn(b"\r", result.stdout)
        out = json.loads(result.stdout)
        self.assertEqual(out["schema_version"], 1)
        self.assertEqual(out["scope"], "local_declared_install_cohort_aggregates")
        self.assertEqual(out["status"], "complete_input" if expected == 0 else "incomplete_input")
        self.assertIs(out["data_verified"], False)
        self.assertIs(out["external_actions_performed"], False)
        return out

    def invalid(self, result):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertTrue(result.stderr)
        for marker in (b"Traceback", b"PRIVATE_PATH", b"PRIVATE_VALUE"):
            self.assertNotIn(marker, result.stderr)

    def model(self, doc, report):
        m = doc["measurement"]
        self.assertEqual(report["measurement"], m)
        start, end = map(date.fromisoformat, (m["start_date"], m["end_date"]))
        dates = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
        channels = sorted(doc["channels"])
        rows = {(v["date"], v["channel"]): v for v in doc["rows"]}
        cells = [(d, c) for d in dates for c in channels]

        def ratio(n, d, scale=1):
            with localcontext() as ctx:
                ctx.prec = 60
                return (format((Decimal(n) * scale / d).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")
                        if d else None)

        def check(group, keys, prefix=None):
            found = [rows[k] for k in keys if k in rows]
            count = len(found)
            self.assertEqual(group["coverage"], {"expected_rows": len(keys), "observed_rows": count,
                                                  "missing_rows": len(keys) - count})
            totals = {k: sum(v[k] for v in found) if found else None
                      for k in ("installs", "paid_users", "spend_krw")}
            self.assertEqual(group["observed_totals"], totals)
            i, p, s = [totals[k] for k in ("installs", "paid_users", "spend_krw")]
            self.assertEqual(group["ratios"], {
                "install_to_paid_percent": ratio(p, i, 100) if found else None,
                "spend_per_install_krw": ratio(s, i) if found else None,
                "spend_per_paid_user_krw": ratio(s, p) if found else None,
            })
            self.assertEqual(set(group), {"coverage", "observed_totals", "ratios"} | (prefix or set()))

        check(report["overall"], cells)
        self.assertEqual([x["channel"] for x in report["by_channel"]], channels)
        for group in report["by_channel"]:
            check(group, [k for k in cells if k[1] == group["channel"]], {"channel"})
        self.assertEqual([x["date"] for x in report["by_date"]], dates)
        for group in report["by_date"]:
            check(group, [k for k in cells if k[0] == group["date"]], {"date"})
        self.assertEqual([(x["date"], x["channel"]) for x in report["by_cell"]], [k for k in cells if k in rows])
        for group in report["by_cell"]:
            check(group, [(group["date"], group["channel"])], {"date", "channel"})
        self.assertEqual(report["missing_cells"], [{"date": d, "channel": c} for d, c in cells if (d, c) not in rows])

    def test_documented_complete_actual_numbers_and_no_write(self):
        before = self.snap()
        report = self.report(self.call(), 0)
        self.model(self.doc, report)
        self.assertEqual(report["overall"]["observed_totals"],
                         {"installs": 200, "paid_users": 19, "spend_krw": 35000})
        self.assertEqual(report["overall"]["ratios"], {"install_to_paid_percent": "9.50",
                         "spend_per_install_krw": "175.00", "spend_per_paid_user_krw": "1842.11"})
        paid = report["by_channel"][1]
        self.assertEqual(paid["ratios"], {"install_to_paid_percent": "13.33",
                         "spend_per_install_krw": "583.33", "spend_per_paid_user_krw": "4375.00"})
        self.assertEqual(self.snap(), before)

    def test_documented_partial_no_fabrication(self):
        self.doc = json.loads(PARTIAL.read_text(encoding="utf-8"))
        self.save()
        report = self.report(self.call(), 1)
        self.model(self.doc, report)
        self.assertEqual(report["overall"]["coverage"], {"expected_rows": 9, "observed_rows": 4, "missing_rows": 5})
        self.assertEqual(report["overall"]["observed_totals"],
                         {"installs": 180, "paid_users": 15, "spend_krw": 25000})
        self.assertEqual(report["overall"]["ratios"], {"install_to_paid_percent": "8.33",
                         "spend_per_install_krw": "138.89", "spend_per_paid_user_krw": "1666.67"})
        self.assertEqual(report["by_channel"][0]["channel"], "newsletter")
        self.assertEqual(set(report["by_channel"][0]["observed_totals"].values()), {None})
        self.assertEqual(set(report["by_date"][-1]["ratios"].values()), {None})
        text = self.call("text")
        self.assertEqual(text.returncode, 1)
        self.assertIn("누락 날짜×채널 (측정값 없음)".encode(), text.stdout)
        self.assertIn(b"2027-01-06 / paid-social", text.stdout)

    def test_no_rows_is_missing_not_zero(self):
        self.doc["rows"] = []
        self.save()
        report = self.report(self.call(), 1)
        self.model(self.doc, report)
        self.assertEqual(set(report["overall"]["observed_totals"].values()), {None})
        self.assertEqual(set(report["overall"]["ratios"].values()), {None})
        self.assertFalse(report["by_cell"])

    def test_zero_denominators_actual_zero_and_spend_without_installs(self):
        for row in self.doc["rows"]:
            row.update(installs=0, paid_users=0, spend_krw=0)
        self.doc["rows"][0]["spend_krw"] = 500
        self.save()
        report = self.report(self.call(), 0)
        self.model(self.doc, report)
        self.assertEqual(report["overall"]["observed_totals"],
                         {"installs": 0, "paid_users": 0, "spend_krw": 500})
        self.assertEqual(set(report["overall"]["ratios"].values()), {None})
        self.doc["rows"][0].update(installs=20, paid_users=3, spend_krw=0)
        self.save()
        report = self.report(self.call(), 0)
        self.model(self.doc, report)
        self.assertEqual(report["overall"]["ratios"], {"install_to_paid_percent": "15.00",
                         "spend_per_install_krw": "0.00", "spend_per_paid_user_krw": "0.00"})

    def test_rounding_half_up_and_weighting_not_average(self):
        self.doc["rows"] = [
            {"date": "2027-01-04", "channel": "organic", "installs": 32, "paid_users": 1, "spend_krw": 1},
            {"date": "2027-01-05", "channel": "paid-social", "installs": 8, "paid_users": 8, "spend_krw": 1},
        ]
        self.save()
        report = self.report(self.call(), 1)
        self.model(self.doc, report)
        self.assertEqual(report["by_cell"][0]["ratios"]["install_to_paid_percent"], "3.13")
        self.assertEqual(report["by_cell"][1]["ratios"]["spend_per_install_krw"], "0.13")
        self.assertEqual(report["overall"]["ratios"]["install_to_paid_percent"], "22.50")

    def test_default_utf8_and_order_independence(self):
        text = self.call("text", env={"PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"})
        self.assertEqual(text.returncode, 0, text.stderr)
        self.assertEqual(self.call(None).stdout, text.stdout)
        self.assertIn("설치→결제(%) 9.50".encode(), text.stdout)
        exact_unordered = self.call().stdout
        self.doc = dict(reversed(list(self.doc.items())))
        self.doc["measurement"] = dict(reversed(list(self.doc["measurement"].items())))
        self.doc["channels"].reverse()
        self.doc["rows"] = [dict(reversed(list(row.items()))) for row in reversed(self.doc["rows"])]
        self.save()
        self.assertEqual(self.call().stdout, exact_unordered)
        self.assertEqual(self.call("text").stdout, text.stdout)

    def test_max_matrix_integer_totals_and_bounds(self):
        self.doc["measurement"].update(start_date="2028-02-01", end_date="2028-03-02",
                                       paid_window_days=30, observed_through="2028-03-31")
        self.doc["channels"] = [f"channel-{i:02}" for i in reversed(range(16))]
        self.doc["rows"] = [
            {"date": (date(2028, 2, 1)+timedelta(days=i)).isoformat(),
             "channel": channel, "installs": 1_000_000_000, "paid_users": 999_999_999,
             "spend_krw": 1_000_000_000_000}
            for i in reversed(range(31)) for channel in self.doc["channels"]]
        self.save()
        report = self.report(self.call(), 0)
        self.model(self.doc, report)
        self.assertEqual(report["overall"]["observed_totals"], {"installs": 496_000_000_000,
                         "paid_users": 495_999_999_504, "spend_krw": 496_000_000_000_000})
        self.assertEqual(report["overall"]["ratios"]["install_to_paid_percent"], "100.00")
        self.doc["rows"].append(copy.deepcopy(self.doc["rows"][0]))
        self.save()
        self.invalid(self.call())

    def test_observation_window_edges_and_calendar(self):
        for start, end, window, through in (
            ("1900-01-01", "1900-01-01", 1, "1900-01-01"),
            ("2028-02-29", "2028-02-29", 2, "2028-03-01"),
            ("9999-12-02", "9999-12-02", 30, "9999-12-31"),
            ("9999-12-31", "9999-12-31", 1, "9999-12-31"),
        ):
            with self.subTest(start=start, end=end, window=window, through=through):
                self.doc["measurement"].update(start_date=start, end_date=end, paid_window_days=window,
                                               observed_through=through)
                self.doc["channels"] = ["organic"]
                self.doc["rows"] = [{"date": start, "channel": "organic",
                                     "installs": 1, "paid_users": 1, "spend_krw": 1}]
                self.save()
                self.model(self.doc, self.report(self.call(), 0))
        self.doc["measurement"]["paid_window_days"] = 2
        self.save()
        self.invalid(self.call())

    def test_seeded_arithmetic_varied_partial_and_complete(self):
        rng = random.Random(932)
        for iteration in range(12):
            channels = [f"source-{i}" for i in range(1 + iteration % 4)]
            days = 1 + iteration % 5
            start = date(2030, 11, 28)
            end = start + timedelta(days=days - 1)
            self.doc["measurement"].update(start_date=start.isoformat(), end_date=end.isoformat(),
                                           paid_window_days=3, observed_through=(end + timedelta(days=2)).isoformat())
            self.doc["channels"] = channels
            rows = []
            for i in range(days):
                for channel in channels:
                    installs = rng.choice([0, 1, 8, 200, rng.randrange(1_000_000_001)])
                    if iteration % 3 == 0 or rng.randrange(3):
                        rows.append({"date": (start + timedelta(days=i)).isoformat(), "channel": channel,
                                     "installs": installs, "paid_users": rng.randrange(installs + 1),
                                     "spend_krw": rng.choice([0, 1, rng.randrange(1_000_000_000_001)])})
            self.doc["rows"] = rows
            rng.shuffle(rows)
            self.save()
            code = int(len(rows) != days * len(channels))
            self.model(self.doc, self.report(self.call(), code))

    def test_invalid_schema_dates_counts_and_late_rows_atomic(self):
        edits = [
            lambda d: d.update(schema_version=True), lambda d: d.update(schema_version=2),
            lambda d: d.update(PRIVATE_VALUE="PRIVATE_VALUE"), lambda d: d.pop("measurement"),
            lambda d: d["measurement"].update(timezone="UTC"), lambda d: d["measurement"].update(currency="USD"),
            lambda d: d["measurement"].update(spend_unit="KRW_CENTS"), lambda d: d["measurement"].update(count_scope="unclear"),
            lambda d: d["measurement"].update(start_date="2027-1-04"), lambda d: d["measurement"].update(start_date="2027-02-29"),
            lambda d: d["measurement"].update(start_date="1899-12-31"), lambda d: d["measurement"].update(end_date="2027-01-03"),
            lambda d: d["measurement"].update(end_date="2027-02-04", observed_through="2027-03-01"),
            lambda d: d["measurement"].update(observed_through="2027-01-11"),
            lambda d: d["measurement"].update(paid_window_days=0), lambda d: d["measurement"].update(paid_window_days=31),
            lambda d: d["measurement"].update(paid_window_days=True), lambda d: d["measurement"].update(paid_window_days="7"),
            lambda d: d.update(channels=[]), lambda d: d["channels"].append(d["channels"][0]),
            lambda d: d.update(channels=[f"c{i}" for i in range(17)]), lambda d: d["channels"].__setitem__(0,"1abc"),
            lambda d: d["channels"].__setitem__(0,"A"), lambda d: d["channels"].__setitem__(0,"a--b"),
            lambda d: d["channels"].__setitem__(0,"a"*33), lambda d: d["channels"].__setitem__(0,"한글"),
            lambda d: d.update(rows={}),
            lambda d: d["rows"][-1].update(date="2027-01-07"),
            lambda d: d["rows"][-1].update(channel="private-value"),
            lambda d: d["rows"][-1].update(channel="organic"),  # duplicate date/channel
            lambda d: d["rows"][-1].update(installs=1_000_000_001),
            lambda d: d["rows"][-1].update(paid_users=21),
            lambda d: d["rows"][-1].update(spend_krw=1_000_000_000_001),
            lambda d: d["rows"][-1].update(spend_krw=-1), lambda d: d["rows"][-1].update(installs=True),
            lambda d: d["rows"][-1].update(paid_users=1.0),
            lambda d: d["rows"][-1].update(spend_krw="10000"),
            lambda d: d["rows"][-1].update(person="PRIVATE_VALUE"),
            lambda d: d["rows"][-1].pop("spend_krw"),
        ]
        for index, edit in enumerate(edits):
            with self.subTest(index=index):
                doc = copy.deepcopy(self.doc)
                edit(doc)
                self.save(doc)
                before = self.snap()
                self.invalid(self.call())
                self.assertEqual(self.snap(), before)

    def test_bounded_utf8_json(self):
        for raw in (b"{}", b"[]", b"{", b'{"schema_version":1,"schema_version":1}',
                    b'{"x":NaN}', b'{"x":Infinity}', b'{"x":-0}', b'{"x":1e2}',
                    b'{"x":12345678901234}', b"\xef\xbb\xbf{}", b"\xff",
                    b'['*3000 + b']'*3000, b' '*(131073)):
            self.path.write_bytes(raw)
            self.invalid(self.call())
        self.save()
        raw = self.path.read_bytes()
        self.path.write_bytes(raw + b" "*(131072-len(raw)))
        self.report(self.call(), 0)
        self.path.write_bytes(self.path.read_bytes() + b" ")
        self.invalid(self.call())

    def test_regular_explicit_path_and_options(self):
        for path in (self.root, self.root / "PRIVATE_PATH missing.json", ""):
            self.invalid(self.call(path=path))
        for extra in (("--input", str(self.path)), ("--output", "json"), ("--out", "json"),
                      ("--unknown", "PRIVATE_VALUE")):
            self.invalid(self.call(extra=extra))
        alias = self.root / "PRIVATE_PATH alias.json"
        try:
            alias.symlink_to(self.path)
        except (OSError, NotImplementedError):
            return
        self.invalid(self.call(path=alias))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO unavailable")
    def test_fifo_input_refused(self):
        fifo = self.root / "PRIVATE_PATH fifo"
        os.mkfifo(fifo)
        self.invalid(self.call(path=fifo))

    def test_actual_explicit_input_no_discovery_writes_or_external_calls(self):
        other = self.root / "OTHER_PRIVATE"
        other.write_bytes(b"unselected contents")
        before = self.snap()
        code = r"""
import json, os, runpy, sys
script, inp, root = sys.argv[1:4]
def key(path):
    return os.path.normcase(os.path.abspath(os.fsdecode(path)))
selected, scope = key(inp), key(root)
opens = []
def observe(event, args):
    if event in ("socket.__new__", "socket.connect", "socket.getaddrinfo",
                 "subprocess.Popen", "os.mkdir", "os.remove", "os.rename", "os.rmdir"):
        raise RuntimeError("unexpected operation")
    if event in ("os.listdir", "os.scandir") and isinstance(args[0], (str, bytes)):
        path = key(args[0])
        if path == scope or path.startswith(scope + os.sep):
            raise RuntimeError("unexpected project discovery")
    if event == "open" and isinstance(args[0], (str, bytes)):
        path = key(args[0])
        if path == scope or path.startswith(scope + os.sep):
            if path != selected or args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
                raise RuntimeError("unexpected file access")
            opens.append(path)
sys.addaudithook(observe)
sys.argv = [script, "--input", inp, "--output", "json"]
try:
    runpy.run_path(script, run_name="__main__")
except SystemExit:
    print(json.dumps(opens), file=sys.stderr)
    raise
"""
        observed = subprocess.run([sys.executable, "-B", "-c", code,
                                   str(SCRIPT), str(self.path), str(self.root)], cwd=ROOT,
                                  capture_output=True, timeout=20)
        self.assertEqual(observed.returncode, 0, observed.stderr)
        self.assertEqual(observed.stdout, self.call().stdout)
        self.assertEqual(json.loads(observed.stderr), [os.path.normcase(os.path.abspath(self.path))])
        self.assertEqual(self.snap(), before)

    def test_closed_stdout_no_traceback(self):
        r, w = os.pipe()
        os.close(r)
        with os.fdopen(w, "wb", buffering=0) as sink:
            p = subprocess.run([sys.executable, "-B", str(SCRIPT), "--input", str(self.path), "--output", "json"],
                               cwd=ROOT, stdout=sink, stderr=subprocess.PIPE, timeout=20)
        self.assertEqual(p.returncode, 2)
        self.assertIn(b"unable to write report", p.stderr)
        self.assertNotIn(b"Traceback", p.stderr)
        self.assertNotIn(b"Exception ignored", p.stderr)


if __name__ == "__main__":
    unittest.main()
