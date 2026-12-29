"""Actual one-release operational handoff entrypoint and refusal tests."""

import copy
import hashlib
import itertools
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
TASKS = (
    "privacy_review", "release_notes", "support_contact", "monitoring_plan",
    "incident_triage", "rollback_plan", "release_candidate_review",
)
GATES = ["store_readiness", "publication", "transfer"]


class LaunchChecklistTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="kindie launch ")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "workspace"
        shutil.copytree(REPO / "examples/workspace", self.root)
        self.manifest_path = self.root / "manifest.json"
        self.checklist_path = self.root / "launch-checklist.json"
        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self.checklist = json.loads(self.checklist_path.read_text(encoding="utf-8"))
        self.app = self.manifest["apps"][1]
        self.app_root = self.root / self.app["source_root"]
        self.assertEqual(self.app["slug"], "orbit-puzzle")

    def save(self):
        self.manifest_path.write_text(json.dumps(self.manifest, ensure_ascii=True), encoding="utf-8")
        self.checklist_path.write_text(json.dumps(self.checklist, ensure_ascii=True), encoding="utf-8")

    def call(self, output="json", *, manifest="manifest.json", checklist="launch-checklist.json", extra=()):
        args = [
            "launch-checklist", "--workspace", str(self.root),
            "--manifest", manifest, "--checklist", checklist,
        ]
        if output is not None:
            args += ["--output", output]
        return self.run_args(args + list(extra))

    def run_args(self, args):
        return subprocess.run([sys.executable, "-B", "-m", "kindie_kit", *args],
                              cwd=REPO, env={**os.environ, "PYTHONUTF8": "1",
                                            "PYTHONDONTWRITEBYTECODE": "1"},
                              capture_output=True, timeout=20)

    def assert_report(self, result, code):
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual(result.stderr, b"")
        doc = json.loads(result.stdout)
        self.assertEqual(doc["status"], "clean" if code == 0 else "findings")
        self.assertEqual(doc["command"], "launch-checklist")
        self.assertEqual(doc["schema_version"], 1)
        self.assertEqual(doc["scope"], "selected_release_declarations_and_explicit_path_metadata_only")
        self.assertIs(doc["release_approved"], False)
        self.assertIs(doc["local_check"]["release_approved"], False)
        self.assertEqual([g["gate"] for g in doc["manual_gates"]], GATES)
        self.assertTrue(all(g["state"] == "manual_required" for g in doc["manual_gates"]))
        self.assertIn("never use transfers to bypass required testing", doc["manual_gates"][-1]["description"])
        self.assertEqual([r["task"] for r in doc["operational_tasks"]], list(TASKS))
        self.assertEqual(doc["summary"]["tasks"], len(TASKS))
        self.assertEqual(doc["summary"]["operational_findings"], len(doc["operational_findings"]))
        self.assertEqual(doc["summary"]["local_findings"], len(doc["local_check"]["findings"]))
        self.assertEqual(sum(doc["summary"][key] for key in (
            "recorded_path_present", "recorded_without_present_path", "declared_pending", "declared_blocked",
        )), len(TASKS))
        return doc

    def invalid(self, result):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertTrue(result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)

    def snapshot(self):
        entries = []
        for p in sorted(self.root.rglob("*")):
            st = p.lstat()
            content = hashlib.sha256(p.read_bytes()).hexdigest() if stat.S_ISREG(st.st_mode) else None
            entries.append((p.relative_to(self.root).as_posix(), st.st_mode, st.st_mtime_ns, content))
        return entries

    def clean_local(self):
        self.app["assets"][0]["review_state"] = "reviewed"
        self.app["verification"]["ios"] = {"state": "passed", "evidence": "evidence/ios.txt"}
        (self.app_root / "evidence/ios.txt").write_bytes(b"synthetic local test result")

    def recorded_operational(self):
        for task in TASKS:
            self.checklist["tasks"][task] = {"state": "recorded", "evidence": "evidence/NOT-A-PROOF.txt"}
        # Existence is explicitly not validation. Empty/invalid content is not read.
        (self.app_root / "evidence/NOT-A-PROOF.txt").write_bytes(b"\xff\x00PRIVATE_EVIDENCE_BODY")

    def test_sample_exact_pending_and_scope(self):
        before = self.snapshot()
        doc = self.assert_report(self.call(), 1)
        self.assertEqual(doc["release"], {"app": "orbit-puzzle", "kind": "game", "version": "0.1.0", "target": "ios"})
        self.assertEqual(doc["summary"], {
            "tasks": 7, "recorded_path_present": 0, "recorded_without_present_path": 0,
            "declared_pending": 7, "declared_blocked": 0, "operational_path_checks": 0,
            "local_findings": 2, "operational_findings": 7,
        })
        self.assertEqual(doc["operational_findings"], [
            {"task": key, "code": "task_not_recorded"} for key in sorted(TASKS)
        ])
        self.assertEqual(doc["local_check"]["findings"], [
            {"app": "orbit-puzzle", "code": "asset_review_not_complete", "asset": "assets/token.svg"},
            {"app": "orbit-puzzle", "code": "test_not_passed", "target": "ios"},
        ])
        text = self.call("text")
        self.assertEqual((text.returncode, text.stderr), (1, b""))
        self.assertTrue(text.stdout.isascii())
        self.assertEqual(text.stdout, self.call(None).stdout)
        self.assertIn(b"Release approved: false", text.stdout)
        self.assertIn(b"Operational declarations: 0/7 recorded with path present", text.stdout)
        self.assertEqual(self.snapshot(), before)

    def test_clean_only_means_declared_and_paths_present(self):
        self.clean_local()
        self.recorded_operational()
        self.save()
        before = self.snapshot()
        raw = self.call()
        doc = self.assert_report(raw, 0)
        self.assertEqual(doc["summary"], {
            "tasks": 7, "recorded_path_present": 7, "recorded_without_present_path": 0,
            "declared_pending": 0, "declared_blocked": 0, "operational_path_checks": 7,
            "local_findings": 0, "operational_findings": 0,
        })
        self.assertTrue(all(row["declared_state"] == "recorded" and row["evidence_path_state"] == "present"
                            for row in doc["operational_tasks"]))
        self.assertEqual(doc["local_check"]["summary"]["path_checks"], 4)
        text = self.call("text")
        self.assertEqual(text.returncode, 0)
        for output in (raw.stdout, text.stdout):
            self.assertNotIn(b"NOT-A-PROOF", output)
            self.assertNotIn(b"PRIVATE_EVIDENCE_BODY", output)
            self.assertNotIn(b"workspace", output)
        self.assertEqual(self.snapshot(), before)

    def test_local_check_matches_original_selected_manifest(self):
        local_manifest = copy.deepcopy(self.manifest)
        local = local_manifest["apps"][1]
        local["targets"] = ["ios"]
        local["verification"] = {"ios": local["verification"]["ios"]}
        local_manifest["apps"] = [local]
        (self.root / "selected.json").write_text(json.dumps(local_manifest), encoding="utf-8")
        res = self.run_args(["check", "--workspace", str(self.root), "--manifest", "selected.json", "--output", "json"])
        self.assertEqual(res.returncode, 1)
        self.assertEqual(self.assert_report(self.call(), 1)["local_check"], json.loads(res.stdout))

    def test_unrelated_paths_not_inspected_but_full_schema_validated(self):
        # An unrelated source root or other target can be unusable without
        # altering the requested release's local/operational decision.
        before = self.call()
        unrelated = self.root / self.manifest["apps"][0]["source_root"]
        shutil.rmtree(unrelated)
        unrelated.write_bytes(b"not a directory")
        self.app["verification"]["android"]["evidence"] = "assets"
        self.save()
        after = self.call()
        self.assertEqual((after.returncode, after.stdout, after.stderr),
                         (before.returncode, before.stdout, before.stderr))
        self.manifest["apps"][0]["targets"] = ["unknown"]
        self.save()
        self.invalid(self.call())

    def test_other_target_and_productivity_are_real_choices(self):
        for target in ("android", "ios"):
            self.checklist["target"] = target
            self.save()
            doc = self.assert_report(self.call(), 1)
            self.assertEqual(doc["release"]["target"], target)
            self.assertEqual([f["target"] for f in doc["local_check"]["findings"] if "target" in f], [target])
        self.checklist.update(app="focus-note", target="android")
        self.save()
        doc = self.assert_report(self.call(), 1)
        self.assertEqual(doc["release"]["kind"], "productivity")
        self.assertEqual({f["app"] for f in doc["local_check"]["findings"]}, {"focus-note"})

    def test_all_state_and_evidence_combinations(self):
        self.clean_local()
        good = "evidence/synthetic-record.txt"
        missing = "evidence/missing.txt"
        (self.app_root / good).write_bytes(b"")
        for state, evidence in itertools.product(("recorded", "blocked", "pending"), (None, good, missing)):
            with self.subTest(state=state, evidence=evidence):
                self.recorded_operational()
                self.checklist["tasks"][TASKS[0]] = {"state": state, "evidence": evidence}
                self.save()
                expected_codes = []
                if state != "recorded":
                    expected_codes.append("task_not_recorded")
                if evidence == missing or (state == "recorded" and evidence is None):
                    expected_codes.append("task_evidence_missing")
                doc = self.assert_report(self.call(), 1 if expected_codes else 0)
                self.assertEqual(doc["operational_findings"], [
                    {"task": TASKS[0], "code": c} for c in sorted(expected_codes)
                ])
                self.assertEqual(doc["operational_tasks"][0]["evidence_path_state"], {
                    None: "not_declared", good: "present", missing: "missing",
                }[evidence])
                self.assertEqual(doc["summary"]["operational_path_checks"], 6 + (evidence is not None))

    def test_missing_app_root_is_not_a_checked_evidence_path(self):
        self.clean_local()
        self.recorded_operational()
        self.save()
        shutil.rmtree(self.app_root)
        doc = self.assert_report(self.call(), 1)
        self.assertEqual(doc["local_check"]["findings"], [{"app": "orbit-puzzle", "code": "source_root_missing"}])
        self.assertEqual(doc["summary"]["operational_path_checks"], 0)
        self.assertEqual(doc["summary"]["recorded_without_present_path"], 7)
        self.assertEqual(doc["operational_findings"], [])
        self.assertTrue(all(row["evidence_path_state"] == "not_checked_source_root_missing"
                            for row in doc["operational_tasks"]))

    def test_old_version_app_or_target_never_reassigned(self):
        for edits in (
            {"app": "no-app"}, {"version": "0.1.1"}, {"app": "focus-note", "target": "ios"},
            {"target": "web"}, {"version": "01.1.0"}, {"app": "UPPER"}, {"schema_version": True},
        ):
            with self.subTest(edits=edits):
                original = self.checklist.copy()
                self.checklist.update(edits)
                self.save()
                self.invalid(self.call())
                self.checklist = original

    def test_malformed_schema_and_bytes(self):
        cases = (
            lambda c: c.update(other="ignored?"),
            lambda c: c["tasks"].pop(TASKS[0]),
            lambda c: c["tasks"].update(extra={"state": "recorded", "evidence": None}),
            lambda c: c["tasks"][TASKS[0]].update(state="approved"),
            lambda c: c["tasks"][TASKS[0]].update(state=True),
            lambda c: c["tasks"][TASKS[0]].update(evidence=5),
            lambda c: c["tasks"][TASKS[0]].update(evidence=""),
            lambda c: c["tasks"][TASKS[0]].update(secret="NO-LEAK"),
            lambda c: c["tasks"][TASKS[0]].pop("evidence"),
        )
        for edit in cases:
            value = copy.deepcopy(self.checklist)
            edit(value)
            self.checklist_path.write_text(json.dumps(value), encoding="utf-8")
            res = self.call()
            self.invalid(res)
            self.assertNotIn(b"NO-LEAK", res.stderr)
        for raw in (
            b'{"schema_version":1,"schema_version":1}', b'{"tasks":{"x":NaN}}',
            b"\xef\xbb\xbf{}", b"\xff", b"{", b"[]" , b"[" * 5000 + b"]" * 5000,
            b" " * (1024 * 1024 + 1),
        ):
            with self.subTest(size=len(raw)):
                self.checklist_path.write_bytes(raw)
                self.invalid(self.call())

    def test_bad_portable_evidence_paths_and_nonregular_files(self):
        for path in ("../secret", "/absolute", "C:/secret", "foo\\bar", "evidence/NUL.txt",
                     "evidence/a:stream", "evidence/./a", "evidence/a.", "evidence/\u202eX", "evidence/e\u0301"):
            with self.subTest(path=path):
                self.checklist["tasks"][TASKS[0]]["evidence"] = path
                self.save()
                self.invalid(self.call())
        self.checklist["tasks"][TASKS[0]]["evidence"] = "evidence"
        self.save()
        self.invalid(self.call())
        self.assertFalse((self.root.parent / "secret").exists())
        self.invalid(self.call(checklist="../outside.json"))
        self.invalid(self.call(checklist="does-not-exist.json"))
        self.invalid(self.call(checklist="apps"))

    def test_links_and_nonregular_evidence_are_rejected_without_report(self):
        evidence = self.app_root / "evidence"
        outside = self.root.parent / "private"
        outside.write_bytes(b"PRIVATE")
        linked = evidence / "linked-file"
        try:
            linked.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        self.checklist["tasks"][TASKS[0]]["evidence"] = "evidence/linked-file"
        self.save()
        self.invalid(self.call())
        linked.unlink()
        linked.symlink_to(evidence, target_is_directory=True)
        self.checklist["tasks"][TASKS[0]]["evidence"] = "evidence/linked-file/asset-rights.md"
        self.save()
        self.invalid(self.call())
        alias = self.root / "alias.json"
        alias.symlink_to(self.checklist_path)
        self.invalid(self.call(checklist="alias.json"))
        self.assertEqual(outside.read_bytes(), b"PRIVATE")

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO unavailable")
    def test_fifo_never_opened(self):
        path = self.app_root / "evidence" / "fifo"
        os.mkfifo(path)
        self.checklist["tasks"][TASKS[0]]["evidence"] = "evidence/fifo"
        self.save()
        self.invalid(self.call())
        os.mkfifo(self.root / "checklist.fifo")
        self.invalid(self.call(checklist="checklist.fifo"))

    def test_exact_byte_cap_and_fatal_refusal_after_valid_task(self):
        raw = self.checklist_path.read_bytes()
        self.checklist_path.write_bytes(raw + b" " * (1024 * 1024 - len(raw)))
        self.assert_report(self.call(), 1)
        self.checklist_path.write_bytes(self.checklist_path.read_bytes() + b" ")
        self.invalid(self.call())
        self.recorded_operational()
        self.checklist["tasks"][TASKS[-1]]["evidence"] = "evidence"
        self.save()
        before = self.snapshot()
        self.invalid(self.call("text"))
        self.invalid(self.call("json"))
        self.assertEqual(self.snapshot(), before)

    def test_root_help_and_legacy_argument_diagnostic(self):
        help_result = self.run_args(["--help"])
        self.assertEqual(help_result.returncode, 0)
        self.assertIn(b"launch-checklist", help_result.stdout)
        bad_root = self.run_args(["does-not-exist"])
        self.invalid(bad_root)
        self.assertIn(b"launch-checklist", bad_root.stderr)
        bad_old = self.run_args(["check", "--workspace", str(self.root),
                                 "--manifest", "manifest.json", "--unknown"])
        self.invalid(bad_old)
        self.assertIn(b"{check,plan,scaffold}", bad_old.stderr)
        self.assertNotIn(b"launch-checklist", bad_old.stderr)

    def test_reordered_records_and_cli_option_refusals(self):
        first = self.call()
        self.checklist["tasks"] = dict(reversed(list(self.checklist["tasks"].items())))
        self.manifest["apps"].reverse()
        self.save()
        self.assertEqual(self.call().stdout, first.stdout)
        for extra in (("--workspace", str(self.root)), ("--manifest", "manifest.json"),
                      ("--checklist", "launch-checklist.json"), ("--output", "json"),
                      ("--apply",), ("--other",), ("--check", "launch-checklist.json")):
            with self.subTest(extra=extra):
                self.invalid(self.call(extra=extra))


if __name__ == "__main__":
    unittest.main()
