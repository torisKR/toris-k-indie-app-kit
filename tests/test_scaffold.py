"""Actual CLI checks for explicit dry-run and exclusive local scaffolds."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from kindie_kit import scaffold


REPO = Path(__file__).resolve().parents[1]
ENTRY = [sys.executable, "-B", "-m", "kindie_kit"]
FILES = {
    "LICENSE", "README.md", "index.html", "app.js", "styles.css",
    "assets/icon.svg", "evidence/asset-rights.md", "manifest.json",
}


class ScaffoldTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="kindie scaffold [synthetic] & ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "workspace with spaces"
        self.root.mkdir()
        (self.root / "apps").mkdir()
        (self.root / "elsewhere").mkdir()
        (self.root / "manifest.json").write_bytes(b"existing owner manifest must not change")
        (self.root / "apps" / "existing.txt").write_bytes(b"existing source")
        self.original = self.snapshot()

    def snapshot(self):
        result = {}
        for current, dirs, files in os.walk(self.root, followlinks=False):
            for name in dirs + files:
                path = Path(current) / name
                rel = path.relative_to(self.root).as_posix()
                st = path.lstat()
                if path.is_symlink():
                    result[rel] = ("link", os.readlink(path))
                elif path.is_file():
                    result[rel] = ("file", hashlib.sha256(path.read_bytes()).hexdigest(), st.st_mtime_ns)
                elif path.is_dir():
                    result[rel] = ("dir",)
                else:
                    result[rel] = ("special", st.st_mode)
        return result

    def args(self, destination="apps/starter", kind="productivity",
             name="하루 노트", targets=("android",), output="json", apply=False, root=None, extra=()):
        args = ENTRY + [
            "scaffold", "--workspace", str(self.root if root is None else root),
            "--destination", destination, "--kind", kind, "--name", name,
        ]
        for target in targets:
            args.extend(["--target", target])
        if output is not None:
            args.extend(["--output", output])
        if apply:
            args.append("--apply")
        return args + list(extra)

    def cli(self, **kwargs):
        return subprocess.run(self.args(**kwargs), cwd=REPO, capture_output=True, timeout=20)

    def assert_refused(self, result):
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertTrue(result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)

    def report(self, result, status):
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(result.stderr, b"")
        report = json.loads(result.stdout)
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual((report["command"], report["status"], report["prototype"]),
                         ("scaffold", status, "offline_web"))
        self.assertIs(report["release_approved"], False)
        self.assertEqual(report["native_verification"], "not_run")
        self.assertEqual([x["path"] for x in report["files"]], sorted(FILES))
        return report

    def assert_project(self, report):
        dest = self.root / report["destination"]
        self.assertTrue(dest.is_dir())
        self.assertEqual({p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}, FILES)
        self.assertEqual({p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_dir()},
                         {"assets", "evidence"})
        for item in report["files"]:
            path = dest / item["path"]
            data = path.read_bytes()
            self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), (item["bytes"], item["sha256"]))
        manifest = json.loads((dest / "manifest.json").read_bytes())
        app = manifest["apps"][0]
        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(app["source_root"], report["destination"])
        self.assertEqual(app["slug"], report["slug"])
        self.assertEqual(app["name"], report["name"])
        self.assertEqual(app["kind"], report["kind"])
        self.assertEqual(app["targets"], report["intended_targets"])
        self.assertEqual(app["verification"], {
            target: {"state": "not_run", "evidence": None} for target in app["targets"]
        })
        self.assertEqual(app["assets"], [{
            "path": "assets/icon.svg", "provenance": "original", "license": "MIT",
            "evidence": "evidence/asset-rights.md", "review_state": "pending",
        }])
        self.assertEqual((dest / "LICENSE").read_bytes(), (REPO / "LICENSE").read_bytes())
        return dest

    def check_plan(self, report):
        for command in ("check", "plan"):
            result = subprocess.run(ENTRY + [
                command, "--workspace", str(self.root), "--manifest", report["manifest"], "--output", "json",
            ], cwd=REPO, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertEqual(result.stderr, b"")
            parsed = json.loads(result.stdout)
            self.assertEqual(parsed["status"], "findings")
            self.assertIs(parsed["release_approved"], False)
            self.assertEqual(parsed["summary"], {
                "apps": 1, "targets": len(report["intended_targets"]), "assets": 1,
                "path_checks": 3, "findings": 1 + len(report["intended_targets"]),
            })
            self.assertEqual([f["code"] for f in parsed["findings"]],
                             ["asset_review_not_complete"] + ["test_not_passed"] * len(report["intended_targets"]))
            if command == "plan":
                for plan in parsed["plans"]:
                    self.assertEqual(plan["declared_test_state"], "not_run")
                    self.assertEqual([g["gate"] for g in plan["manual_gates"]],
                                     ["store_readiness", "publication", "transfer"])
                    self.assertTrue(all(g["state"] == "manual_required" for g in plan["manual_gates"]))

    def test_dry_run_and_apply_both_actual_prototypes_byte_exact(self):
        for kind, dest, targets in (
            ("productivity", "apps/notes", ("android",)),
            ("game", "apps/grid", ("ios", "android")),
        ):
            with self.subTest(kind=kind):
                before = self.snapshot()
                args = dict(kind=kind, destination=dest, targets=targets)
                planned = self.report(self.cli(**args), "planned")
                self.assertEqual(self.snapshot(), before)
                self.assertFalse((self.root / dest).exists())
                created = self.report(self.cli(**args, apply=True), "created")
                self.assertEqual(planned, dict(created, status="planned"))
                self.assert_project(created)
                self.check_plan(created)
                after = self.snapshot()
                for key, value in before.items():
                    self.assertEqual(after[key], value, key)
                after_creation = self.snapshot()
                self.assert_refused(self.cli(**args, apply=True))
                self.assertEqual(self.snapshot(), after_creation)

    def test_default_text_is_plan_and_target_order_deterministic(self):
        args = dict(kind="game", targets=("ios", "android"), name="별빛 격자")
        result = self.cli(**args, output=None)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith(b"K-Indie App Kit scaffold: planned"))
        self.assertIn(b"Dry-run: no destination files created.", result.stdout)
        self.assertTrue(result.stdout.isascii())
        one = self.cli(**args)
        two = self.cli(**dict(args, targets=("android", "ios")))
        self.assertEqual(one.stdout, two.stdout)
        self.assertEqual(self.snapshot(), self.original)

    def test_display_name_is_data_not_html(self):
        name = '한국어 <b>이름</b> & "따옴표"'
        planned = self.report(self.cli(name=name, apply=False), "planned")
        created = self.report(self.cli(name=name, apply=True), "created")
        self.assertEqual(planned, dict(created, status="planned"))
        dest = self.assert_project(created)
        page = (dest / "index.html").read_text(encoding="utf-8")
        self.assertIn('한국어 &lt;b&gt;이름&lt;/b&gt; &amp; &quot;따옴표&quot;', page)
        self.assertNotIn("<b>이름</b>", page)
        self.assertNotIn(name, (dest / "app.js").read_text(encoding="utf-8"))
        self.check_plan(created)

    def test_existing_target_file_directory_and_case_alias_untouched(self):
        (self.root / "apps" / "notes").mkdir()
        (self.root / "apps" / "grid").write_bytes(b"existing")
        (self.root / "apps" / "Alias").mkdir()
        before = self.snapshot()
        for dest in ("apps/notes", "apps/grid", "apps/alias", "apps/existing.txt"):
            for apply in (False, True):
                with self.subTest(dest=dest, apply=apply):
                    self.assert_refused(self.cli(destination=dest, apply=apply))
                    self.assertEqual(self.snapshot(), before)

    def test_missing_wrong_case_or_non_directory_parent_no_creation(self):
        (self.root / "not-dir").write_bytes(b"parent")
        before = self.snapshot()
        for dest in ("missing/starter", "apps/missing/starter", "APPS/starter", "not-dir/starter"):
            for apply in (False, True):
                with self.subTest(dest=dest, apply=apply):
                    self.assert_refused(self.cli(destination=dest, apply=apply))
                    self.assertEqual(self.snapshot(), before)

    def test_ambiguous_casefold_ancestry_if_filesystem_permits(self):
        try:
            (self.root / "APPS").mkdir()
        except FileExistsError:
            self.skipTest("filesystem does not allow distinct case aliases")
        before = self.snapshot()
        self.assert_refused(self.cli(destination="apps/starter", apply=True))
        self.assertEqual(self.snapshot(), before)

    def test_unsafe_and_nonportable_destinations_refused(self):
        (self.root / ".git").mkdir()
        (self.root / ".git" / "sentinel").write_bytes(b"do not write metadata")
        before = self.snapshot()
        bad = [
            "", ".", "..", "../outside", "apps/../outside", "/absolute",
            "C:/drive", "apps\\starter", "apps//starter", "apps/starter/",
            "apps/Upper", "apps/name with space", "apps/has.dot",
            "apps/a--b", "apps/-bad", "apps/123", "apps/CON", "apps/con",
            "apps/a:stream", "apps/final.", "apps/final ",
            ".git/starter", "apps/.hidden/starter",
            "apps/line\nbreak", "apps/\u202eweird", "e\u0301/starter", "x" * 64,
            "/".join(["x"] * 33), "x" * 513,
        ]
        for dest in bad:
            for apply in (False, True):
                with self.subTest(dest=repr(dest), apply=apply):
                    self.assert_refused(self.cli(destination=dest, apply=apply))
                    self.assertEqual(self.snapshot(), before)

    def test_invalid_or_repeated_options_do_not_write(self):
        cases = [
            dict(kind="other"),
            dict(name=""),
            dict(name=" trailing "),
            dict(name="control\ntext"),
            dict(name="x" * 121),
            dict(targets=()),
            dict(targets=("unknown",)),
            dict(targets=("android", "android")),
            dict(extra=["--workspace", str(self.root / "elsewhere")]),
            dict(extra=["--destination", "apps/other"]),
            dict(extra=["--kind", "game"]),
            dict(extra=["--name", "Other"]),
            dict(extra=["--output", "text"]),
            dict(extra=["--apply"]),
            dict(extra=["--dest", "apps/surprise"]),
        ]
        for kwargs in cases:
            with self.subTest(kwargs=kwargs):
                self.assert_refused(self.cli(apply=True, **kwargs))
                self.assertEqual(self.snapshot(), self.original)
        # Explicit option abbreviation alone is not accepted.
        abbreviated = self.args(apply=True)
        abbreviated[abbreviated.index("--destination")] = "--dest"
        r = subprocess.run(abbreviated, cwd=REPO, capture_output=True, timeout=20)
        self.assert_refused(r)
        self.assertEqual(self.snapshot(), self.original)

    def test_workspace_must_be_actual_existing_directory(self):
        before = self.snapshot()
        for root in (self.root / "absent", self.root / "manifest.json", ""):
            self.assert_refused(self.cli(root=root, apply=True))
            self.assertEqual(self.snapshot(), before)

    def test_symlink_and_dangling_destination_refused_when_supported(self):
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        sentinel = outside / "sentinel.txt"
        sentinel.write_bytes(b"outside protected")
        try:
            (self.root / "link").symlink_to(outside, target_is_directory=True)
            (self.root / "apps" / "dangling").symlink_to(outside / "absent")
            (self.root / "apps" / "existing-link").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlink privilege not available")
        before = self.snapshot()
        for args in (
            dict(destination="link/starter"),
            dict(destination="apps/dangling"),
            dict(destination="apps/existing-link"),
            dict(root=self.root / "link", destination="starter"),
        ):
            for apply in (False, True):
                with self.subTest(args=args, apply=apply):
                    self.assert_refused(self.cli(**args, apply=apply))
                    self.assertEqual(self.snapshot(), before)
                    self.assertEqual(list(outside.iterdir()), [sentinel])
                    self.assertEqual(sentinel.read_bytes(), b"outside protected")

    def test_fifo_destination_refused_when_supported(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFO not supported")
        os.mkfifo(self.root / "apps" / "fifo")
        self.assert_refused(self.cli(destination="apps/fifo", apply=True))

    def test_portable_fallback_exclusive_creation_and_manifest(self):
        # Native Windows CI uses this path. Also exercise the real filesystem
        # fallback on POSIX, separate from the actual normal CLI entrypoint.
        destination = "apps/fallback"
        _, files = scaffold.build_files(destination, "fallback", "폴백", "productivity", ["android"])
        with mock.patch.object(scaffold, "_dirfd_available", return_value=False):
            scaffold.create_project(self.root, destination, files)
            before = self.snapshot()
            with self.assertRaises(scaffold.ScaffoldError):
                scaffold.create_project(self.root, destination, files)
        self.assertEqual(self.snapshot(), before)
        report = scaffold.make_report(destination, "fallback", "폴백", "productivity", ["android"], files, True)
        self.assert_project(report)
        self.check_plan(report)

    def test_template_reader_rejects_nonregular_and_bounded_input(self):
        path = self.root / "template-fixture"
        path.mkdir()
        with self.assertRaises(scaffold.ScaffoldError):
            scaffold._read_template(path)
        path.rmdir()
        path.write_bytes(b"x" * 17)
        with mock.patch.object(scaffold, "_MAX_TEMPLATE_BYTES", 16):
            with self.assertRaises(scaffold.ScaffoldError):
                scaffold._read_template(path)
        self.assertEqual(scaffold._read_template(path), b"x" * 17)
        symlink = self.root / "template-link"
        try:
            symlink.symlink_to(path)
        except (OSError, NotImplementedError):
            return
        with self.assertRaises(scaffold.ScaffoldError):
            scaffold._read_template(symlink)

    def test_bounded_parent_listing_and_normalized_alias(self):
        with mock.patch.object(scaffold, "_MAX_PARENT_ENTRIES", 1):
            with self.assertRaises(scaffold.ScaffoldError):
                scaffold.validate_destination(self.root, "apps/starter")
        self.assertEqual(self.snapshot(), self.original)

    def test_report_output_failure_after_apply_preserves_project(self):
        # A closed stdout cannot turn a successful creation into permission to
        # retry/overwrite. The caller gets exit 2 and must inspect the path.
        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        with os.fdopen(write_fd, "wb", buffering=0) as out:
            result = subprocess.run(self.args(apply=True), cwd=REPO, stdout=out,
                                    stderr=subprocess.PIPE, timeout=20)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(b"inspect the destination", result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)
        self.assertEqual({p.relative_to(self.root / "apps/starter").as_posix()
                          for p in (self.root / "apps/starter").rglob("*") if p.is_file()}, FILES)
        before = self.snapshot()
        self.assert_refused(self.cli(apply=True))
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
