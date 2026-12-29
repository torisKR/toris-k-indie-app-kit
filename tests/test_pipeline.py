"""Exercise the public CLI with isolated, synthetic workspaces."""

import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]
ENTRY = [sys.executable, "-B", "-m", "kindie_kit"]
EXPECTED_GATE_NAMES = ["store_readiness", "publication", "transfer"]


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="kindie-harness-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "workspace with spaces"
        self.root.mkdir()
        self.manifest = {
            "schema_version": 1,
            "apps": [
                {
                    "slug": "orbit-game",
                    "name": "오비트 퍼즐",
                    "kind": "game",
                    "source_root": "apps/orbit-game",
                    "version": "1.0.0",
                    "targets": ["ios", "android"],
                    "assets": [{
                        "path": "assets/원본 icon.svg",
                        "provenance": "original",
                        "license": "MIT",
                        "evidence": "evidence/asset.txt",
                        "review_state": "reviewed",
                    }],
                    "verification": {
                        "android": {"state": "passed", "evidence": "evidence/android.txt"},
                        "ios": {"state": "passed", "evidence": "evidence/ios.txt"},
                    },
                },
                {
                    "slug": "focus-note",
                    "name": "집중 노트",
                    "kind": "productivity",
                    "source_root": "apps/focus-note",
                    "version": "0.1.0",
                    "targets": ["android"],
                    "assets": [{
                        "path": "assets/icon.svg",
                        "provenance": "generated",
                        "license": "Project-specific permission",
                        "evidence": "evidence/asset.txt",
                        "review_state": "reviewed",
                    }],
                    "verification": {
                        "android": {"state": "passed", "evidence": "evidence/test.txt"},
                    },
                },
            ],
        }
        # Intentionally invented data. The CLI checks path metadata, not contents.
        for app in self.manifest["apps"]:
            base = self.root / app["source_root"]
            for asset in app["assets"]:
                for key in ("path", "evidence"):
                    p = base / asset[key]
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(b"\x00\xffsynthetic not a real asset or evidence")
            for verification in app["verification"].values():
                p = base / verification["evidence"]
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"synthetic declaration")
        self.write_manifest()

    def write_manifest(self, manifest=None):
        document = self.manifest if manifest is None else manifest
        (self.root / "manifest.json").write_text(json.dumps(document, ensure_ascii=True), encoding="utf-8")

    def cli(self, command="check", output="json", root=None, manifest="manifest.json", extra=()):
        return subprocess.run(
            ENTRY + [
                command, "--workspace", str(self.root if root is None else root),
                "--manifest", manifest, "--output", output, *extra,
            ],
            cwd=REPO,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"},
            capture_output=True, text=True, encoding="utf-8", timeout=20,
        )

    def assert_report(self, result, code):
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertEqual(result.stderr, "")
        parsed = json.loads(result.stdout)
        self.assertEqual(parsed["status"], "clean" if code == 0 else "findings")
        self.assertEqual(parsed["schema_version"], 1)
        self.assertIs(parsed["release_approved"], False)
        self.assertEqual(parsed["scope"], "declarations_and_explicit_path_metadata_only")
        self.assertEqual(parsed["summary"]["findings"], len(parsed["findings"]))
        return parsed

    def assert_invalid(self, result):
        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
        self.assertEqual(result.stdout, "")
        self.assertIn("Invalid input:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def snapshot(self):
        results = []
        for path in sorted(self.root.rglob("*")):
            if path.is_file() and not path.is_symlink():
                results.append((
                    path.relative_to(self.root).as_posix(),
                    hashlib.sha256(path.read_bytes()).hexdigest(),
                    path.stat().st_mtime_ns,
                ))
            else:
                results.append((path.relative_to(self.root).as_posix(), None, None))
        return results

    def test_clean_declarations_and_read_only(self):
        before = self.snapshot()
        parsed = self.assert_report(self.cli(), 0)
        self.assertEqual(parsed["summary"], {
            "apps": 2, "targets": 3, "assets": 2, "path_checks": 9, "findings": 0,
        })
        self.assertEqual(parsed["findings"], [])
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / "__pycache__").exists())

    def test_plan_always_requires_human_review_even_when_clean(self):
        before = self.snapshot()
        parsed = self.assert_report(self.cli("plan"), 0)
        self.assertEqual(
            [(p["app"], p["target"]) for p in parsed["plans"]],
            [("focus-note", "android"), ("orbit-game", "android"), ("orbit-game", "ios")],
        )
        for plan in parsed["plans"]:
            self.assertEqual([g["gate"] for g in plan["manual_gates"]], EXPECTED_GATE_NAMES)
            self.assertEqual([g["state"] for g in plan["manual_gates"]], ["manual_required"] * 3)
            self.assertIn("never use transfers to bypass required testing", plan["manual_gates"][-1]["description"])
        self.assertEqual(self.snapshot(), before)

    def test_findings_report_all_pending_and_missing_declarations(self):
        first = self.manifest["apps"][0]
        asset = first["assets"][0]
        (self.root / first["source_root"] / asset["path"]).unlink()
        asset.update(provenance="unknown", license=None, review_state="pending", evidence=None)
        first["verification"]["android"] = {"state": "failed", "evidence": "evidence/not-there.txt"}
        first["verification"]["ios"] = {"state": "passed", "evidence": None}
        self.write_manifest()
        before = self.snapshot()
        report = self.assert_report(self.cli(), 1)
        self.assertEqual(
            {i["code"] for i in report["findings"]},
            {
                "asset_file_missing", "asset_provenance_unknown", "asset_license_missing",
                "asset_review_not_complete", "asset_evidence_missing", "test_not_passed",
                "test_evidence_missing",
            },
        )
        self.assertEqual(len(report["findings"]), 8)
        self.assertEqual(self.assert_report(self.cli("plan"), 1)["findings"], report["findings"])
        self.assertEqual(self.snapshot(), before)

    def test_missing_source_root_no_child_probe(self):
        root = self.root / self.manifest["apps"][0]["source_root"]
        shutil.rmtree(root)
        parsed = self.assert_report(self.cli(), 1)
        self.assertEqual(parsed["findings"], [{"app": "orbit-game", "code": "source_root_missing"}])
        self.assertEqual(parsed["summary"]["path_checks"], 5)

    def test_pending_without_test_evidence_is_finding_not_invalid(self):
        app = self.manifest["apps"][0]
        app["verification"]["ios"] = {"state": "not_run", "evidence": None}
        self.write_manifest()
        self.assertEqual(self.assert_report(self.cli(), 1)["findings"], [
            {"app": "orbit-game", "code": "test_not_passed", "target": "ios"},
        ])

    def test_asset_evidence_and_not_reviewed_reported(self):
        asset = self.manifest["apps"][1]["assets"][0]
        asset["review_state"] = "blocked"
        asset["evidence"] = "evidence/missing.txt"
        self.write_manifest()
        parsed = self.assert_report(self.cli(), 1)
        self.assertEqual([f["code"] for f in parsed["findings"]], [
            "asset_evidence_missing", "asset_review_not_complete",
        ])

    def test_input_order_does_not_change_report(self):
        app = self.manifest["apps"][0]
        asset = app["assets"][0]
        second = dict(asset, path="assets/another.svg", evidence=None, license=None)
        app["assets"].append(second)
        self.write_manifest()
        original = self.cli("plan")
        self.assert_report(original, 1)
        self.manifest["apps"].reverse()
        for app in self.manifest["apps"]:
            app["targets"].reverse()
            app["assets"].reverse()
            app["verification"] = dict(reversed(list(app["verification"].items())))
        self.write_manifest()
        reordered = self.cli("plan")
        self.assert_report(reordered, 1)
        self.assertEqual(reordered.stdout, original.stdout)

    def test_text_report_ascii_safe_and_manual_gates(self):
        self.manifest["apps"][0]["assets"][0]["evidence"] = None
        self.write_manifest()
        result = self.cli("plan", output="text")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertTrue(result.stdout.isascii())
        self.assertIn("asset_evidence_missing", result.stdout)
        self.assertIn("MANUAL store_readiness:", result.stdout)
        self.assertIn("MANUAL publication:", result.stdout)
        self.assertIn("MANUAL transfer:", result.stdout)
        self.assertIn("No builds, tests, rights verification", result.stdout)

    def test_invalid_json_inputs(self):
        path = self.root / "manifest.json"
        bad = [
            b'{"schema_version":1,"schema_version":1,"apps":[]}',
            b'{"schema_version":1,"apps":[{"slug":"a","slug":"b"}]}',
            b'{"schema_version":NaN,"apps":[]}',
            b'\xff',
            b'\xef\xbb\xbf{"schema_version":1,"apps":[]}',
            b'{',
            b'[]',
            b'{"schema_version":1,"apps":[]}',
            b'[' * 5000 + b']' * 5000,
            b' ' * (1024 * 1024 + 1),
        ]
        for raw in bad:
            with self.subTest(size=len(raw), prefix=raw[:24]):
                path.write_bytes(raw)
                self.assert_invalid(self.cli())

    def test_invalid_schema_and_fields(self):
        cases = [
            ("wrong schema", lambda m: m.update(schema_version=True)),
            ("unknown top field", lambda m: m.update(info="extra")),
            ("non-list apps", lambda m: m.update(apps={})),
            ("duplicate slug", lambda m: m["apps"][1].update(slug=m["apps"][0]["slug"])),
            ("invalid slug", lambda m: m["apps"][0].update(slug="Cannot--Use")),
            ("bad version", lambda m: m["apps"][0].update(version="01.1.0")),
            ("bad kind", lambda m: m["apps"][0].update(kind="misc")),
            ("control name", lambda m: m["apps"][0].update(name="abc\n")),
            ("duplicate target", lambda m: m["apps"][0].update(targets=["android", "android"])),
            ("unknown target", lambda m: m["apps"][0].update(targets=["other"])),
            ("non-list targets", lambda m: m["apps"][0].update(targets="android")),
            ("missing target check", lambda m: m["apps"][0]["verification"].pop("ios")),
            ("invalid test state", lambda m: m["apps"][0]["verification"]["ios"].update(state="done")),
            ("extra verification field", lambda m: m["apps"][0]["verification"]["ios"].update(command="echo unsafe")),
            ("non-list assets", lambda m: m["apps"][0].update(assets={})),
            ("invalid provenance", lambda m: m["apps"][0]["assets"][0].update(provenance="free")),
            ("invalid review", lambda m: m["apps"][0]["assets"][0].update(review_state=True)),
            ("empty license", lambda m: m["apps"][0]["assets"][0].update(license="")),
            ("unknown asset field", lambda m: m["apps"][0]["assets"][0].update(description="extra")),
            ("duplicate case asset", lambda m: m["apps"][0]["assets"].append(dict(m["apps"][0]["assets"][0], path="Assets/원본 icon.svg"))),
            ("overlap root", lambda m: m["apps"][1].update(source_root="apps/orbit-game/subdir")),
            ("equal case root", lambda m: m["apps"][1].update(source_root="Apps/Orbit-Game")),
        ]
        for name, mutate in cases:
            with self.subTest(name=name):
                new = copy.deepcopy(self.manifest)
                mutate(new)
                self.write_manifest(new)
                result = self.cli()
                self.assert_invalid(result)

    def test_nonportable_paths_are_atomically_invalid(self):
        bad_paths = [
            "", ".", "..", "../outside", "assets/../outside", "/etc/passwd",
            "C:/drive/file", "assets/file:alternate", "assets\\file", "assets//file",
            "assets/file/", "assets/CON.txt", "assets/CON .txt", "assets/COM¹",
            "assets/LPT2.txt", "assets/final.", "assets/final ", " assets/name",
            "assets/line\nbreak", "assets/\x00bad", "assets/\u202eweird", "assets/\ud800",
            "assets/e\u0301.svg", "assets/a?b", "assets/" + "가" * 86,
            "/".join(["a"] * 33), "x" * 513,
        ]
        for bad in bad_paths:
            with self.subTest(path=repr(bad)):
                new = copy.deepcopy(self.manifest)
                new["apps"][0]["assets"][0]["path"] = bad
                self.write_manifest(new)
                self.assert_invalid(self.cli())
        self.write_manifest()
        for bad in ("../manifest.json", "C:/manifest.json", "/manifest.json"):
            with self.subTest(manifest=bad):
                self.assert_invalid(self.cli(manifest=bad))

    def test_empty_asset_list_allowed_because_manifest_is_explicit_inventory(self):
        self.manifest["apps"][0]["assets"] = []
        self.write_manifest()
        self.assertEqual(self.assert_report(self.cli(), 0)["summary"]["assets"], 1)

    def test_wrong_filesystem_types_are_invalid(self):
        app = self.manifest["apps"][0]
        asset = self.root / app["source_root"] / app["assets"][0]["path"]
        asset.unlink()
        asset.mkdir()
        self.assert_invalid(self.cli())
        asset.rmdir()
        asset.write_text("fixture", encoding="utf-8")
        evidence = self.root / app["source_root"] / "evidence"
        shutil.rmtree(evidence)
        evidence.write_text("not a directory", encoding="utf-8")
        self.assert_invalid(self.cli())

    def test_missing_manifest_and_workspace_are_invalid(self):
        self.assert_invalid(self.cli(manifest="missing.json"))
        self.assert_invalid(self.cli(root=self.root / "absent"))
        self.assert_invalid(self.cli(root=""))

    def test_manifest_size_boundary(self):
        path = self.root / "manifest.json"
        encoded = path.read_bytes()
        full = encoded + b" " * (1024 * 1024 - len(encoded))
        path.write_bytes(full)
        self.assert_report(self.cli(), 0)
        path.write_bytes(full + b" ")
        self.assert_invalid(self.cli())

    def test_app_count_boundary(self):
        apps = [
            {
                "slug": f"app-{i}",
                "name": "Synthetic pending project",
                "kind": "game" if i % 2 else "productivity",
                "source_root": f"apps/app-{i}",
                "version": "0.1.0",
                "targets": ["android"],
                "assets": [],
                "verification": {"android": {"state": "not_run", "evidence": None}},
            }
            for i in range(129)
        ]
        self.write_manifest({"schema_version": 1, "apps": apps[:-1]})
        report = self.assert_report(self.cli(), 1)
        self.assertEqual(report["summary"]["apps"], 128)
        self.assertEqual(report["summary"]["findings"], 256)
        self.assertEqual(report["summary"]["path_checks"], 128)
        self.write_manifest({"schema_version": 1, "apps": apps})
        self.assert_invalid(self.cli())

    def test_symlinks_refused_when_supported(self):
        outside = Path(self.tmp.name) / "outside.txt"
        outside.write_bytes(b"outside not to read")
        link = self.root / "link.json"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlink privilege not available on this platform")
        self.assert_invalid(self.cli(manifest="link.json"))
        app = self.manifest["apps"][1]
        path = self.root / app["source_root"] / app["assets"][0]["path"]
        path.unlink()
        path.symlink_to(outside)
        self.assert_invalid(self.cli())
        self.assertEqual(outside.read_bytes(), b"outside not to read")

    def test_intermediate_directory_and_workspace_link_refused_when_supported(self):
        outside = Path(self.tmp.name) / "real"
        outside.mkdir()
        (outside / "manifest.json").write_text(json.dumps(self.manifest), encoding="utf-8")
        link = self.root / "link"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("directory symlink privilege not available")
        self.assert_invalid(self.cli(manifest="link/manifest.json"))
        self.assert_invalid(self.cli(root=link))
        self.assertTrue((outside / "manifest.json").is_file())

    def test_fifo_refused_without_opening_when_supported(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFO unsupported")
        path = self.root / "pipe"
        os.mkfifo(path)
        self.assert_invalid(self.cli(manifest="pipe"))

    def test_example_has_two_real_declared_pending_targets_not_store_ready(self):
        workspace = REPO / "examples" / "workspace"
        parsed = self.assert_report(self.cli("plan", root=workspace), 1)
        self.assertEqual(parsed["summary"]["apps"], 2)
        self.assertEqual(parsed["summary"]["assets"], 2)
        self.assertEqual({p["kind"] for p in parsed["plans"]}, {"game", "productivity"})
        self.assertEqual({i["code"] for i in parsed["findings"]}, {"test_not_passed", "asset_review_not_complete"})
        self.assertEqual({p["declared_test_state"] for p in parsed["plans"]}, {"not_run"})


if __name__ == "__main__":
    unittest.main()
