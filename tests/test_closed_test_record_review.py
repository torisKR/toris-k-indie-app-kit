"""Exercise only the same public CLI used by a solo developer."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "kr-play-console"
CLI = SKILL / "scripts" / "review_closed_test.py"
DEMO = SKILL / "assets" / "closed-test-demo.json"
BLANK = SKILL / "assets" / "closed-test-blank.json"


class ClosedTestRecordReview(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="closed test 관측 ")
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.input = self.home / "observations.json"
        self.doc = json.loads(DEMO.read_text(encoding="utf-8"))
        self.save()

    def save(self):
        self.input.write_text(json.dumps(self.doc, ensure_ascii=False), encoding="utf-8")

    def call(self, output="json", path=None, extra=()):
        args = [sys.executable, "-B", str(CLI), "--input", str(path or self.input)]
        if output is not None:
            args.extend(("--output", output))
        args.extend(extra)
        return subprocess.run(args, cwd=self.home, capture_output=True, timeout=10)

    def report(self, result, expected=1):
        self.assertEqual(result.returncode, expected, (result.stdout, result.stderr))
        self.assertFalse(result.stderr)
        report = json.loads(result.stdout)
        for state in ("data_verified", "eligibility_verified", "production_access_approved",
                      "official_requirement_checked"):
            self.assertIs(report[state], False)
        self.assertIn("No verification", report["notice"])
        self.assertEqual(report["summary"]["review_items"], len(report["review_items"]))
        self.assertEqual(report["status"], "declared_review_needed" if expected else "no_declared_review_items")
        return report

    def codes(self, result):
        return [(i["label"], i["code"]) for i in self.report(result)["review_items"]]

    def complete(self):
        self.doc["notes"] = dict.fromkeys(self.doc["notes"], "recorded")
        self.doc["features"] = [{"feature": "settings", "usage": "observed", "behavior": "matches"}]
        self.doc["feedback"] = [copy.deepcopy(self.doc["feedback"][0])]
        self.doc["feedback_collection"] = {"status": "observed", "channels": ["play-feedback"]}
        self.save()
        return self.doc["feedback"][0]

    def assert_invalid(self, result, secret=b"secret-email"):
        self.assertEqual(result.returncode, 2, (result.stdout, result.stderr))
        self.assertFalse(result.stdout)
        self.assertIn(b"error:", result.stderr)
        self.assertNotIn(secret, result.stderr)

    def test_demo_and_blank_public_examples(self):
        result = self.report(self.call(path=DEMO))
        self.assertEqual(result["source_status"], "synthetic_demo")
        self.assertEqual(result["summary"], {"declared_features": 3, "feedback_themes": 3,
                                            "themes_with_declared_change_and_pass": 1, "review_items": 5})
        self.assertEqual(self.codes(self.call(path=DEMO)),
                         [("first_year_install_estimate", "note_unknown"),
                          ("readiness_basis", "note_missing"), ("offline-mode", "usage_unknown"),
                          ("settings", "behavior_differs"), ("offline-save", "change_pending")])
        self.assertEqual([r["theme"] for r in result["feedback_trace"]],
                         ["offline-save", "puzzle-flow", "settings-back"])
        raw = self.call(output=None, path=DEMO)
        self.assertEqual(raw.returncode, 1)
        text = raw.stdout.decode("utf-8")
        for token in ("SYNTHETIC DEMO - NOT REAL EVIDENCE", "의견 → 변경 → 재검증",
                      "build 101 -> changed [2026-12-06; build 102] -> passed [2026-12-08; build 102]",
                      "change_pending: 실제 수정 또는 미해결 상태 확인"):
            self.assertIn(token, text)
        blank = self.report(self.call(path=BLANK))
        self.assertEqual(blank["source_status"], "self_reported")
        self.assertEqual(blank["summary"], {"declared_features": 0, "feedback_themes": 0,
                                           "themes_with_declared_change_and_pass": 0, "review_items": 10})
        self.assertFalse(blank["feedback_trace"])

    def test_linked_declared_trace_does_not_prove_eligibility(self):
        row = self.complete()
        self.doc["source_status"] = "self_reported"
        row["date"] = row["change"]["date"] = row["recheck"]["date"] = "2026-12-06"
        self.save()
        before = self.input.read_bytes()
        report = self.report(self.call(), 0)
        self.assertEqual(report["summary"]["themes_with_declared_change_and_pass"], 1)
        self.assertEqual(report["feedback_trace"][0]["review_codes"], [])
        text = self.call(output="text")
        self.assertEqual(text.returncode, 0)
        self.assertIn("SELF-REPORTED - UNVERIFIED", text.stdout.decode())
        self.assertIn("not approval", text.stdout.decode())
        self.assertEqual(self.input.read_bytes(), before)
        self.assertEqual(list(self.home.iterdir()), [self.input])

    def test_empty_feedback_is_not_reported_as_clear(self):
        self.complete()
        self.doc["feedback"] = []
        for status, code in (("observed", "no_declared_feedback_themes"),
                             ("none_observed", "collection_none_observed"),
                             ("unknown", "collection_unknown")):
            with self.subTest(status=status):
                self.doc["feedback_collection"]["status"] = status
                self.save()
                self.assertEqual(self.codes(self.call()), [("feedback", code)])
                self.assertEqual(self.report(self.call())["feedback_collection"]["status"], status)

    def test_declared_difference_and_unknown_do_not_hide_linked_trace(self):
        self.complete()
        self.doc["features"] = [
            {"feature": "settings", "usage": "observed", "behavior": "differs"},
            {"feature": "first-run", "usage": "not_observed", "behavior": "unknown"},
            {"feature": "score", "usage": "observed", "behavior": "unknown"},
            {"feature": "sync", "usage": "unknown", "behavior": "unknown"},
        ]
        self.save()
        report = self.report(self.call())
        self.assertEqual(report["summary"]["themes_with_declared_change_and_pass"], 1)
        self.assertEqual(self.codes(self.call()), [
            ("first-run", "usage_not_observed"), ("score", "behavior_unknown"),
            ("settings", "behavior_differs"), ("sync", "usage_unknown"),
        ])

    def test_missing_dates_builds_on_all_stages(self):
        row = self.complete()
        row["date"] = row["build"] = None
        row["change"]["date"] = row["change"]["build"] = None
        row["recheck"]["date"] = row["recheck"]["build"] = None
        row["channel"] = "unknown"
        self.doc["window"] = {"start_date": None, "end_date": None}
        self.doc["feedback_collection"]["channels"] = []
        self.save()
        self.assertEqual(self.codes(self.call()), [
            ("window", "start_date_unknown"), ("window", "end_date_unknown"),
            ("feedback", "collection_channels_unknown"), ("settings-back", "feedback_channel_unknown"),
            ("settings-back", "feedback_date_unknown"), ("settings-back", "feedback_build_unknown"),
            ("settings-back", "change_date_unknown"), ("settings-back", "change_build_unknown"),
            ("settings-back", "recheck_date_unknown"), ("settings-back", "recheck_build_unknown"),
        ])
        text = self.call(output="text")
        self.assertEqual(text.returncode, 1)
        self.assertFalse(text.stderr)
        self.assertEqual(self.report(self.call())["summary"]["themes_with_declared_change_and_pass"], 0)

    def test_all_chronology_and_build_errors_remain_visible(self):
        row = self.complete()
        row["date"], row["build"] = "2026-12-22", 101
        row["change"] = {"status": "changed", "date": "2026-11-29", "build": 100}
        row["recheck"] = {"status": "failed", "date": "2026-11-28", "build": 103}
        row["channel"] = "email"
        self.save()
        self.assertEqual(self.codes(self.call()), [("settings-back", code) for code in
                         ("feedback_channel_not_declared", "feedback_outside_window",
                          "change_outside_window", "change_build_not_later", "change_before_feedback",
                          "recheck_outside_window", "recheck_build_mismatch", "recheck_before_feedback",
                          "recheck_before_change", "recheck_failed")])
        self.assertFalse(self.call(output="text").stderr)

    def test_missing_change_pending_unknown_and_no_change_decision(self):
        row = self.complete()
        for stage, code in (
            (None, "change_not_recorded"),
            ({"status": "pending", "date": "2026-12-05", "build": None}, "change_pending"),
            ({"status": "unknown", "date": None, "build": None}, "change_unknown"),
            ({"status": "not_needed", "date": "2026-12-05", "build": None}, "no_change_decision_review"),
        ):
            with self.subTest(stage=stage):
                row["change"] = stage
                # Contradictory declared recheck must not erase missing change.
                self.save()
                self.assertEqual(self.codes(self.call()), [("settings-back", code),
                                                          ("settings-back", "recheck_without_changed_build")])
        row["change"] = {"status": "not_needed", "date": "2026-12-05", "build": None}
        row["kind"] = "praise"
        row["recheck"] = None
        self.save()
        self.assertEqual(self.report(self.call(), 0)["summary"]["themes_with_declared_change_and_pass"], 0)

    def test_recheck_statuses_never_count_as_pass_except_consistent_pass(self):
        row = self.complete()
        for stage, code in (
            (None, "recheck_not_recorded"),
            ({"status": "not_run", "date": None, "build": None}, "recheck_not_run"),
            ({"status": "unknown", "date": None, "build": None}, "recheck_unknown"),
            ({"status": "failed", "date": "2026-12-08", "build": 102}, "recheck_failed"),
            ({"status": "passed", "date": "2026-12-08", "build": 103}, "recheck_build_mismatch"),
        ):
            with self.subTest(stage=stage):
                row["recheck"] = stage
                self.save()
                self.assertEqual(self.codes(self.call()), [("settings-back", code)])
                self.assertEqual(self.report(self.call())["summary"]["themes_with_declared_change_and_pass"], 0)

    def test_semantically_equal_shuffled_inputs_byte_identical(self):
        baseline = self.call()
        def reversed_keys(value):
            if isinstance(value, dict):
                return {k: reversed_keys(v) for k, v in reversed(list(value.items()))}
            if isinstance(value, list):
                return [reversed_keys(x) for x in reversed(value)]
            return value
        self.doc = reversed_keys(self.doc)
        self.save()
        result = self.call()
        self.assertEqual(result.returncode, baseline.returncode)
        self.assertEqual(result.stdout, baseline.stdout)

    def test_max_rows_and_unique_theme_accounting(self):
        row = self.complete()
        self.doc["features"] = [
            {"feature": f"feature-{i}", "usage": "observed", "behavior": "matches"}
            for i in range(32)
        ]
        self.doc["feedback"] = []
        for i in range(64):
            new = copy.deepcopy(row)
            new["theme"] = f"theme-{i}"
            new["feature"] = f"feature-{i % 32}"
            self.doc["feedback"].append(new)
        self.save()
        report = self.report(self.call(), 0)
        self.assertEqual(report["summary"]["declared_features"], 32)
        self.assertEqual(report["summary"]["feedback_themes"], 64)
        self.assertEqual(report["summary"]["themes_with_declared_change_and_pass"], 64)
        self.doc["feedback"].append(copy.deepcopy(self.doc["feedback"][0]))
        self.save()
        self.assert_invalid(self.call())
        self.doc["feedback"].pop()
        self.doc["features"].append({"feature": "too-many", "usage": "unknown", "behavior": "unknown"})
        self.save()
        self.assert_invalid(self.call())

    def test_invalid_schema_cannot_echo_sensitive_fields(self):
        base = copy.deepcopy(self.doc)
        cases = [
            ("schema bool", lambda x: x.update(schema_version=True)),
            ("extra tester", lambda x: x.update(tester_email="secret-email@example.invalid")),
            ("bad source", lambda x: x.update(source_status="verified")),
            ("bad label", lambda x: x.update(app="secret-email@example.invalid")),
            ("bad date", lambda x: x["window"].update(start_date="2026-02-29")),
            ("reversed dates", lambda x: x["window"].update(start_date="2027-01-01")),
            ("invalid notes", lambda x: x["notes"].update(recruitment="secret-email@example.invalid")),
            ("duplicate feature", lambda x: x["features"].append(copy.deepcopy(x["features"][0]))),
            ("unobserved match", lambda x: x["features"][0].update(usage="unknown")),
            ("duplicate channel", lambda x: x["feedback_collection"]["channels"].append("play-feedback")),
            ("collection conflict", lambda x: x["feedback_collection"].update(status="none_observed")),
            ("duplicate theme", lambda x: x["feedback"].append(copy.deepcopy(x["feedback"][0]))),
            ("unknown feature ref", lambda x: x["feedback"][0].update(feature="secret-email")),
            ("feedback extras", lambda x: x["feedback"][0].update(raw_note="secret-email")),
            ("bool build", lambda x: x["feedback"][0].update(build=True)),
            ("zero build", lambda x: x["feedback"][0].update(build=0)),
            ("build above bound", lambda x: x["feedback"][0].update(build=2147483648)),
            ("unknown change with build", lambda x: x["feedback"][0]["change"].update(status="unknown")),
            ("unrun recheck with date", lambda x: x["feedback"][0]["recheck"].update(status="not_run", build=None)),
        ]
        for name, mutate in cases:
            with self.subTest(name=name):
                self.doc = copy.deepcopy(base)
                mutate(self.doc)
                self.save()
                self.assert_invalid(self.call())

    def test_invalid_json_regular_file_and_arguments(self):
        cases = [
            b'{"secret-email":1,"secret-email":2}', b'\xff', b'\xef\xbb\xbf{}',
            b'{"x":NaN}', b'{"x":1.0}', b'{"x":-1}', b'{"x":12345678901}',
            b"[" * 2000 + b"]" * 2000, b"{}", b" " * (64 * 1024 + 1),
        ]
        for raw in cases:
            self.input.write_bytes(raw)
            self.assert_invalid(self.call())
        self.save()
        self.assert_invalid(self.call(path=self.home))
        self.assert_invalid(self.call(path=self.home / "missing"))
        self.assert_invalid(self.call(extra=("--input", str(self.input))))
        self.assert_invalid(self.call(extra=("--output", "text")))
        self.assert_invalid(self.call(extra=("--unknown", "secret-email@example.invalid")))
        target = self.home / "link"
        try:
            target.symlink_to(self.input)
        except (OSError, NotImplementedError):
            pass
        else:
            self.assert_invalid(self.call(path=target))
        if hasattr(os, "mkfifo"):
            fifo = self.home / "fifo"
            os.mkfifo(fifo)
            self.assert_invalid(self.call(path=fifo))
        raw = self.input.read_bytes()
        self.input.write_bytes(raw + b" " * (64 * 1024 - len(raw)))
        self.report(self.call())
        self.input.write_bytes(raw + b" " * (64 * 1024 + 1 - len(raw)))
        self.assert_invalid(self.call())


if __name__ == "__main__":
    unittest.main()
