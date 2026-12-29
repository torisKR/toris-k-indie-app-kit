"""Actual local marketing calendar CLI contract using synthetic fixtures."""
import copy
from datetime import date, timedelta
import hashlib
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/marketing-content"
SCRIPT = SKILL / "scripts/generate_calendar.py"
EXAMPLE = SKILL / "assets/calendar-input.json"
CHANNELS = ("x", "threads", "instagram", "youtube", "blog", "newsletter")


class MarketingCalendarTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="kindie marketing ")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "PRIVATE_PATH input.json"
        self.doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.save()

    def save(self, value=None):
        self.path.write_text(json.dumps(self.doc if value is None else value, ensure_ascii=True),
                             encoding="utf-8")

    def call(self, output="json", path=None, extra=()):
        args = [sys.executable, "-B", str(SCRIPT), "--input", str(self.path if path is None else path)]
        if output is not None:
            args += ["--output", output]
        return subprocess.run([*args, *extra], cwd=ROOT, capture_output=True,
                              env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
                              timeout=20)

    def snap(self):
        return {p.name: (p.lstat().st_mode, p.lstat().st_mtime_ns,
                         hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() and not p.is_symlink() else None)
                for p in self.root.iterdir()}

    def report(self, result, expected):
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertEqual(result.stderr, b"")
        self.assertTrue(result.stdout.endswith(b"\n"))
        doc = json.loads(result.stdout)
        self.assertEqual(doc["schema_version"], 1)
        self.assertEqual(doc["scope"], "local_date_only_draft_calendar")
        self.assertEqual(doc["status"], "drafts_available" if expected == 0 else "needs_input")
        self.assertIs(doc["publication_approved"], False)
        self.assertIs(doc["external_actions_performed"], False)
        self.assertEqual(doc["calendar"]["timezone"], "Asia/Seoul")
        self.assertEqual(doc["summary"]["slots"], len(doc["items"]))
        self.assertEqual(doc["summary"]["drafts"], sum(x["draft"] is not None for x in doc["items"]))
        for item in doc["items"]:
            self.assertEqual(item["weekday"], date.fromisoformat(item["date"]).isoweekday())
            self.assertIn("사람에게 확인받기", item["manual_review"][3])
            self.assertIn(item["status"], {"draft_review_required", "claim_review_required"})
            self.assertTrue(item["content_format"] and item["visual_brief"])
        return doc

    def invalid(self, result):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertTrue(result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)
        self.assertNotIn(b"PRIVATE_PATH", result.stderr)
        self.assertNotIn(b"PRIVATE_PENDING", result.stderr)

    def test_documented_sample_exact_and_input_invariance(self):
        before = self.snap()
        result = self.call()
        doc = self.report(result, 0)
        self.assertEqual(doc["summary"], {"days": 7, "channels": 4, "active_dates": 3, "slots": 8,
                                          "drafts": 8, "draft_allowed_claims": 2, "needs_review_claims": 1})
        self.assertEqual([(i["date"], i["channel"], i["claim_id"]) for i in doc["items"]], [
            ("2027-01-04", "x", "c01-manual"), ("2027-01-04", "threads", "c01-manual"),
            ("2027-01-06", "x", "c02-filter"), ("2027-01-06", "threads", "c02-filter"),
            ("2027-01-06", "instagram", "c02-filter"),
            ("2027-01-09", "x", "c01-manual"), ("2027-01-09", "instagram", "c01-manual"),
            ("2027-01-09", "youtube", "c01-manual"),
        ])
        allowed = {c["id"]: c["text"] for c in self.doc["claims"] if c["state"] == "draft_allowed"}
        for item in doc["items"]:
            text = allowed[item["claim_id"]]
            self.assertEqual(item["draft"], {"title": self.doc["app"]["name"] + ": " + text,
                                             "body": text, "cta": None})
        for marker in ("AI 요약", "c03-possible-ai", "PRIVATE_PATH"):
            self.assertNotIn(marker.encode(), result.stdout + result.stderr)
        self.assertEqual(self.snap(), before)

    def test_text_utf8_default_and_draft_exact(self):
        text = self.call("text")
        self.assertEqual(text.returncode, 0)
        self.assertEqual(text.stderr, b"")
        self.assertEqual(self.call(None).stdout, text.stdout)
        decoded = text.stdout.decode("utf-8")
        self.assertIn("발행 승인: false", decoded)
        self.assertIn("게시 후보 8개 / 초안 8개 / 활동 날짜 3일", decoded)
        self.assertNotIn("AI 요약", decoded)
        self.assertNotIn("c03-possible-ai", decoded)
        self.assertEqual(decoded.count("본문: "), 8)
        self.assertNotIn("\r", decoded)

    def test_order_independence(self):
        before = self.call().stdout
        self.doc = dict(reversed(list(self.doc.items())))
        self.doc["claims"].reverse()
        self.doc["channels"].reverse()
        for c in self.doc["channels"]:
            c["weekdays"].reverse()
        self.save()
        self.assertEqual(self.call().stdout, before)

    def test_all_channels_and_max_date_range_claim_rotation(self):
        self.doc["app"]["kind"] = "game"
        self.doc["campaign"].update(start_date="2028-02-01", end_date="2028-03-02",
                                    objective="launch", cta="실제 링크 확인 후 자세히 보기")
        self.doc["channels"] = [{"channel": c, "weekdays": list(range(1, 8))}
                                for c in reversed(CHANNELS)]
        self.doc["claims"] = [{"id": f"c{i:02}", "state": "draft_allowed",
                               "text": f"합성 사용 가능 주장 {i}"} for i in reversed(range(24))]
        self.save()
        doc = self.report(self.call(), 0)
        self.assertEqual(doc["summary"]["days"], 31)
        self.assertEqual(doc["summary"]["slots"], 186)
        self.assertEqual(doc["summary"]["active_dates"], 31)
        for d in range(31):
            items = doc["items"][d * 6:(d + 1) * 6]
            self.assertEqual([v["channel"] for v in items], list(CHANNELS))
            self.assertEqual({v["claim_id"] for v in items}, {f"c{d % 24:02}"})
            self.assertEqual({v["date"] for v in items}, {(date(2028, 2, 1) + timedelta(days=d)).isoformat()})
            self.assertTrue(all(v["draft"]["cta"] == self.doc["campaign"]["cta"] for v in items))
            self.assertIn("수신 동의", " ".join(items[-1]["manual_review"]))

    def test_pending_claims_never_emitted_or_used(self):
        self.doc["claims"] = [{"id": "private-pending", "text": "PRIVATE_PENDING 아직 확인 안 된 기능",
                               "state": "needs_review"}]
        self.save()
        for fmt in ("json", "text", None):
            result = self.call(fmt)
            self.assertEqual(result.returncode, 1)
            self.assertNotIn(b"PRIVATE_PENDING", result.stdout + result.stderr)
            self.assertNotIn(b"private-pending", result.stdout + result.stderr)
        doc = self.report(self.call(), 1)
        self.assertEqual(doc["summary"]["slots"], 8)
        self.assertEqual(doc["summary"]["drafts"], 0)
        self.assertEqual(doc["findings"], [{"code": "no_draft_allowed_claim"}])
        self.assertTrue(all(v["draft"] is None and v["claim_id"] is None and
                            v["status"] == "claim_review_required" for v in doc["items"]))
        self.doc["claims"] = []
        self.save()
        self.assertEqual(self.report(self.call(), 1)["summary"]["needs_review_claims"], 0)

    def test_some_channels_without_dates_report_remaining_drafts(self):
        self.doc["campaign"].update(start_date="2027-01-04", end_date="2027-01-04")
        self.save()
        doc = self.report(self.call(), 1)
        self.assertEqual(doc["summary"]["slots"], 2)
        self.assertEqual(doc["summary"]["drafts"], 2)
        self.assertEqual(doc["findings"], [{"code": "channel_has_no_dates", "channel": "instagram"},
                                           {"code": "channel_has_no_dates", "channel": "youtube"}])
        self.doc["channels"] = [{"channel": "newsletter", "weekdays": [7]}]
        self.save()
        doc = self.report(self.call(), 1)
        self.assertEqual(doc["summary"]["slots"], 0)
        self.assertEqual(doc["items"], [])

    def test_calendar_year_end_and_date_max(self):
        for start, end in (("1900-01-01", "1900-01-01"), ("2027-12-30", "2028-01-02"),
                           ("9999-12-30", "9999-12-31")):
            with self.subTest(start=start, end=end):
                self.doc["campaign"].update(start_date=start, end_date=end)
                self.doc["channels"] = [{"channel": "blog", "weekdays": list(range(1, 8))}]
                self.save()
                report = self.report(self.call(), 0)
                self.assertEqual(report["items"][0]["date"], start)
                self.assertEqual(report["items"][-1]["date"], end)

    def test_schema_date_cadence_claim_and_text_invalid(self):
        edits = [
            lambda d: d.update(schema_version=True), lambda d: d.update(schema_version=2),
            lambda d: d.update(extra="PRIVATE_PENDING"), lambda d: d.pop("app"),
            lambda d: d["app"].update(kind="other"), lambda d: d["app"].update(name=" "),
            lambda d: d["app"].update(name="x"*121), lambda d: d["app"].update(name="x\u202ey"),
            lambda d: d["app"].update(audience="x\nsecret"), lambda d: d["app"].update(audience="x"*161),
            lambda d: d["campaign"].update(start_date="2027-1-04"), lambda d: d["campaign"].update(start_date="2027-02-29"),
            lambda d: d["campaign"].update(start_date="1899-01-01"), lambda d: d["campaign"].update(end_date="2027-01-03"),
            lambda d: d["campaign"].update(end_date="2027-02-04"), lambda d: d["campaign"].update(objective="false"),
            lambda d: d["campaign"].update(cta=""), lambda d: d["campaign"].update(cta="x"*301),
            lambda d: d["campaign"].update(cta=True), lambda d: d["campaign"].update(cta="foo\u2028bar"),
            lambda d: d.update(channels=[]), lambda d: d["channels"].append(copy.deepcopy(d["channels"][0])),
            lambda d: d["channels"][0].update(channel="unknown"), lambda d: d["channels"][0].update(weekdays=[]),
            lambda d: d["channels"][0].update(weekdays=[0]), lambda d: d["channels"][0].update(weekdays=[8]),
            lambda d: d["channels"][0].update(weekdays=[True]), lambda d: d["channels"][0].update(weekdays=[1, 1]),
            lambda d: d["channels"][0].update(weekdays=[1.0]), lambda d: d["channels"][0].update(weekdays="2"),
            lambda d: d["claims"].append(copy.deepcopy(d["claims"][0])),
            lambda d: d["claims"][0].update(id="not safe"), lambda d: d["claims"][0].update(id="a"*64),
            lambda d: d["claims"][0].update(state="published"), lambda d: d["claims"][0].update(text=""),
            lambda d: d["claims"][0].update(text="x"*301), lambda d: d["claims"][0].update(text="\ud800"),
            lambda d: d["claims"][0].update(text="PRIVATE_PENDING\nnew line"),
            lambda d: d.update(claims=[{"id": f"c{i}", "state":"draft_allowed","text":"synthetic"} for i in range(25)]),
        ]
        for i, edit in enumerate(edits):
            with self.subTest(index=i):
                doc = copy.deepcopy(self.doc)
                edit(doc)
                self.save(doc)
                before = self.snap()
                self.invalid(self.call())
                self.assertEqual(self.snap(), before)

    def test_json_bound_and_invalid_bytes(self):
        for raw in (b"{}", b"[]", b"{", b'{"schema_version":1,"schema_version":1}',
                    b'{"private":NaN}', b'{"private":1e2}', b"\xef\xbb\xbf{}", b"\xff",
                    b'['*3000 + b']'*3000, b' '*(65537)):
            self.path.write_bytes(raw)
            self.invalid(self.call())
        self.save()
        raw = self.path.read_bytes()
        self.path.write_bytes(raw + b" "*(65536-len(raw)))
        self.report(self.call(), 0)
        self.path.write_bytes(self.path.read_bytes() + b" ")
        self.invalid(self.call())

    def test_explicit_regular_path_and_option_refusals(self):
        for path in (self.root, self.root / "PRIVATE_PATH missing.json"):
            self.invalid(self.call(path=path))
        for extra in (("--input", str(self.path)), ("--output", "json"),
                      ("--out", "json"), ("--unknown", "PRIVATE_PENDING")):
            self.invalid(self.call(extra=extra))
        self.invalid(self.call(path=""))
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

    def test_actual_single_explicit_input_no_discovery_or_external_actions(self):
        other = self.root / "UNSELECTED_PRIVATE"
        other.write_bytes(b"not a calendar")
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

    def test_closed_stdout_failed_without_traceback(self):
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
