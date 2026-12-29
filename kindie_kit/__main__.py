"""Run with python -B -m kindie_kit; no build or store operation is executed."""

import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata

from . import __version__


MAX_MANIFEST = 1024 * 1024
MAX_APPS = 128
MAX_ASSETS = 10_000
MAX_PATH_CHARS = 512
MAX_PATH_SEGMENTS = 32
APP_KINDS = {"productivity", "game"}
TARGETS = {"android", "ios"}
PROVENANCE = {"original", "generated", "third_party", "unknown"}
REVIEW_STATES = {"reviewed", "pending", "blocked"}
TEST_STATES = {"not_run", "passed", "failed"}
SLUG = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*\Z", re.ASCII)
VERSION = re.compile(r"(?:0|[1-9][0-9]{0,8})\.(?:0|[1-9][0-9]{0,8})\.(?:0|[1-9][0-9]{0,8})\Z", re.ASCII)
WINDOWS_DEVICES = {
    "CON", "PRN", "AUX", "NUL", "CLOCK$", "CONIN$", "CONOUT$",
    *("COM" + n for n in "123456789¹²³"),
    *("LPT" + n for n in "123456789¹²³"),
}
MANUAL_GATES = (
    ("store_readiness", "Check current official store and account requirements; review test and rights evidence."),
    ("publication", "A human must verify the build, signing, listing, policy declarations and release approval."),
    ("transfer", "If needed, review official transfer eligibility and both accounts; never use transfers to bypass required testing."),
)


class InvalidInput(ValueError):
    """Invalid or unsafe input. No report is emitted."""


def reject_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidInput("manifest contains a duplicate JSON key")
        result[key] = value
    return result


def reject_nonfinite(_value):
    raise InvalidInput("manifest contains a non-standard JSON number")


def exact_fields(value, fields, where):
    if type(value) is not dict or set(value) != set(fields):
        raise InvalidInput(f"{where} must be an object with exactly: {', '.join(sorted(fields))}")
    return value


def bounded_text(value, where, limit):
    if (
        type(value) is not str
        or not (1 <= len(value) <= limit)
        or value.strip() != value
        or any(unicodedata.category(ch) in {"Cc", "Cf", "Cs"} for ch in value)
    ):
        raise InvalidInput(f"{where} must be nonempty bounded text without control characters")
    return value


def enum(value, allowed, where):
    if type(value) is not str or value not in allowed:
        raise InvalidInput(f"{where} must be one of: {', '.join(sorted(allowed))}")
    return value


def portable_path(value, where):
    """Accept relative NFC slash paths, excluding common unsafe/nonportable names."""
    if type(value) is not str or not 1 <= len(value) <= MAX_PATH_CHARS:
        raise InvalidInput(f"{where} must be a bounded relative path")
    parts = value.split("/")
    if len(parts) > MAX_PATH_SEGMENTS or unicodedata.normalize("NFC", value) != value:
        raise InvalidInput(f"{where} must use NFC slash-separated path components")
    for part in parts:
        if (
            not part
            or part in {".", ".."}
            or part.startswith(" ")
            or part.endswith((" ", "."))
            or any(ch in '<>:"\\|?*' or unicodedata.category(ch) in {"Cc", "Cf", "Cs"} for ch in part)
        ):
            raise InvalidInput(f"{where} has an invalid or nonportable path component")
        if len(part.encode("utf-8")) > 255:
            raise InvalidInput(f"{where} contains an overlong path component")
        # DOS device names may remain reserved when followed by an extension.
        if part.split(".", 1)[0].rstrip(" ").upper() in WINDOWS_DEVICES:
            raise InvalidInput(f"{where} contains a reserved device name")
    return value


def optional_path(value, where):
    return None if value is None else portable_path(value, where)


def optional_license(value, where):
    return None if value is None else bounded_text(value, where, 160)


def folded_parts(path):
    return tuple(unicodedata.normalize("NFC", p.casefold()) for p in path.split("/"))


def check_source_aliases(roots):
    ordered = sorted(folded_parts(root) for root in roots)
    for left, right in zip(ordered, ordered[1:]):
        if right[:len(left)] == left:
            raise InvalidInput("app source_root paths overlap or have case-insensitive aliases")


def parse_manifest(value):
    obj = exact_fields(value, {"schema_version", "apps"}, "manifest")
    if type(obj["schema_version"]) is not int or obj["schema_version"] != 1:
        raise InvalidInput("manifest.schema_version must be integer 1")
    apps = obj["apps"]
    if type(apps) is not list or not 1 <= len(apps) <= MAX_APPS:
        raise InvalidInput(f"manifest.apps must contain 1..{MAX_APPS} apps")
    seen_slugs = set()
    roots = []
    total_assets = 0
    for index, raw in enumerate(apps):
        where = f"manifest.apps[{index}]"
        app = exact_fields(raw, {
            "slug", "name", "kind", "source_root", "version", "targets",
            "assets", "verification",
        }, where)
        slug = bounded_text(app["slug"], f"{where}.slug", 63)
        if not SLUG.fullmatch(slug):
            raise InvalidInput(f"{where}.slug must use lowercase ASCII letters, digits and single hyphens")
        if slug in seen_slugs:
            raise InvalidInput("manifest contains duplicate app slugs")
        seen_slugs.add(slug)
        bounded_text(app["name"], f"{where}.name", 120)
        enum(app["kind"], APP_KINDS, f"{where}.kind")
        roots.append(portable_path(app["source_root"], f"{where}.source_root"))
        version = app["version"]
        if type(version) is not str or not VERSION.fullmatch(version):
            raise InvalidInput(f"{where}.version must be canonical major.minor.patch")
        targets = app["targets"]
        if type(targets) is not list or not 1 <= len(targets) <= len(TARGETS):
            raise InvalidInput(f"{where}.targets must contain one or two targets")
        for target in targets:
            enum(target, TARGETS, f"{where}.targets")
        if len(set(targets)) != len(targets):
            raise InvalidInput(f"{where}.targets must not repeat targets")
        verification = exact_fields(app["verification"], set(targets), f"{where}.verification")
        for target in targets:
            check = exact_fields(verification[target], {"state", "evidence"}, f"{where}.verification.{target}")
            enum(check["state"], TEST_STATES, f"{where}.verification.{target}.state")
            optional_path(check["evidence"], f"{where}.verification.{target}.evidence")

        assets = app["assets"]
        if type(assets) is not list:
            raise InvalidInput(f"{where}.assets must be an array")
        total_assets += len(assets)
        if total_assets > MAX_ASSETS:
            raise InvalidInput(f"manifest.assets exceeds {MAX_ASSETS} total entries")
        seen_assets = set()
        for i, raw_asset in enumerate(assets):
            item = f"{where}.assets[{i}]"
            asset = exact_fields(raw_asset, {"path", "provenance", "license", "evidence", "review_state"}, item)
            path = portable_path(asset["path"], f"{item}.path")
            alias = folded_parts(path)
            if alias in seen_assets:
                raise InvalidInput(f"{where}.assets contains duplicate or case-insensitive alias paths")
            seen_assets.add(alias)
            enum(asset["provenance"], PROVENANCE, f"{item}.provenance")
            optional_license(asset["license"], f"{item}.license")
            optional_path(asset["evidence"], f"{item}.evidence")
            enum(asset["review_state"], REVIEW_STATES, f"{item}.review_state")
    check_source_aliases(roots)
    return apps


def unsafe_link(st):
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & reparse_flag)


def workspace_directory(raw):
    """Treat the explicitly chosen workspace and outside ancestors as trusted."""
    if not raw:
        raise InvalidInput("workspace must be an explicit existing actual directory")
    try:
        path = Path(os.path.abspath(raw))
        st = path.lstat()
    except (OSError, ValueError):
        raise InvalidInput("workspace must be an accessible existing actual directory") from None
    if unsafe_link(st) or not stat.S_ISDIR(st.st_mode):
        raise InvalidInput("workspace must be an actual directory, not a link or reparse point")
    return path


def inspect_relative(root, relative, final_type):
    """lstat every component within a trusted, quiescent workspace.

    Return the actual path and stat if present; absent returns (path, None).
    This is not a race-proof filesystem sandbox.
    """
    full = root.joinpath(*relative.split("/"))
    current = root
    pieces = relative.split("/")
    for i, component in enumerate(pieces):
        current = current / component
        try:
            st = current.lstat()
        except FileNotFoundError:
            return full, None
        except OSError:
            raise InvalidInput("could not inspect an explicitly declared path") from None
        expected = final_type if i == len(pieces) - 1 else "directory"
        valid_kind = stat.S_ISDIR(st.st_mode) if expected == "directory" else stat.S_ISREG(st.st_mode)
        if unsafe_link(st) or not valid_kind:
            raise InvalidInput("declared path has a link, reparse point or incorrect filesystem type")
    return full, st


def read_json_manifest(root, relative, option):
    relative = portable_path(relative, option)
    path, st = inspect_relative(root, relative, "file")
    if st is None:
        raise InvalidInput("manifest file does not exist")
    if st.st_size > MAX_MANIFEST:
        raise InvalidInput("manifest exceeds 1 MiB")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as handle:
            opened = os.fstat(handle.fileno())
            if (
                unsafe_link(opened)
                or not stat.S_ISREG(opened.st_mode)
                or (opened.st_dev, opened.st_ino) != (st.st_dev, st.st_ino)
            ):
                raise InvalidInput("manifest changed or is not a regular file")
            data = handle.read(MAX_MANIFEST + 1)
    except OSError:
        raise InvalidInput("could not read manifest") from None
    if len(data) > MAX_MANIFEST:
        raise InvalidInput("manifest exceeds 1 MiB")
    try:
        obj = json.loads(
            data.decode("utf-8", errors="strict"),
            object_pairs_hook=reject_duplicates,
            parse_constant=reject_nonfinite,
        )
    except InvalidInput:
        raise
    except (ValueError, UnicodeError, RecursionError):
        raise InvalidInput("manifest must be valid UTF-8 JSON") from None
    return obj


def read_manifest(root, relative):
    return parse_manifest(read_json_manifest(root, relative, "--manifest"))


def make_report(command, root, apps):
    findings = []
    app_plans = []
    paths_checked = 0

    def add(app, code, asset=None, target=None):
        entry = {"app": app["slug"], "code": code}
        if asset is not None:
            entry["asset"] = asset
        if target is not None:
            entry["target"] = target
        findings.append(entry)

    def file_exists(app_root, relative):
        nonlocal paths_checked
        paths_checked += 1
        return inspect_relative(app_root, relative, "file")[1] is not None

    for app in sorted(apps, key=lambda item: item["slug"]):
        paths_checked += 1
        app_root, root_stat = inspect_relative(root, app["source_root"], "directory")
        root_exists = root_stat is not None
        if not root_exists:
            add(app, "source_root_missing")
        for asset in sorted(app["assets"], key=lambda item: item["path"]):
            path = asset["path"]
            if root_exists and not file_exists(app_root, path):
                add(app, "asset_file_missing", asset=path)
            if asset["provenance"] == "unknown":
                add(app, "asset_provenance_unknown", asset=path)
            if asset["license"] is None:
                add(app, "asset_license_missing", asset=path)
            if asset["review_state"] != "reviewed":
                add(app, "asset_review_not_complete", asset=path)
            evidence = asset["evidence"]
            if evidence is None:
                add(app, "asset_evidence_missing", asset=path)
            elif root_exists and not file_exists(app_root, evidence):
                add(app, "asset_evidence_missing", asset=path)
        for target in sorted(app["targets"]):
            verification = app["verification"][target]
            if verification["state"] != "passed":
                add(app, "test_not_passed", target=target)
            evidence = verification["evidence"]
            if evidence is None:
                if verification["state"] == "passed":
                    add(app, "test_evidence_missing", target=target)
            elif root_exists and not file_exists(app_root, evidence):
                add(app, "test_evidence_missing", target=target)
            if command == "plan":
                app_plans.append({
                    "app": app["slug"],
                    "kind": app["kind"],
                    "version": app["version"],
                    "target": target,
                    "declared_test_state": verification["state"],
                    "steps": [
                        "Review manifest and declared asset rights evidence",
                        "Run the project's own local build and required tests; this tool does not run them",
                        "Record real test evidence and re-run check",
                    ],
                    "manual_gates": [
                        {"gate": gate, "state": "manual_required", "description": desc}
                        for gate, desc in MANUAL_GATES
                    ],
                })

    findings.sort(key=lambda item: (item["app"], item.get("target", ""), item["code"], item.get("asset", "")))
    report = {
        "schema_version": 1,
        "command": command,
        "status": "findings" if findings else "clean",
        "scope": "declarations_and_explicit_path_metadata_only",
        "release_approved": False,
        "summary": {
            "apps": len(apps),
            "targets": sum(len(app["targets"]) for app in apps),
            "assets": sum(len(app["assets"]) for app in apps),
            "path_checks": paths_checked,
            "findings": len(findings),
        },
        "findings": findings,
    }
    if command == "plan":
        report["plans"] = app_plans
    return report


def as_text(report):
    summary = report["summary"]
    lines = [
        f"K-Indie App Kit {report['command']}: {report['status']}",
        f"Apps: {summary['apps']} | Targets: {summary['targets']} | Assets: {summary['assets']}"
        f" | Path checks: {summary['path_checks']} | Findings: {summary['findings']}",
    ]
    for item in report["findings"]:
        target = f" / {item['target']}" if "target" in item else ""
        asset = f" / {json.dumps(item['asset'], ensure_ascii=True)}" if "asset" in item else ""
        lines.append(f"- {item['app']}{target}{asset}: {item['code']}")
    if "plans" in report:
        for plan in report["plans"]:
            lines.append(
                f"\nPlan: {plan['app']} / {plan['target']} ({plan['kind']}, v{plan['version']})"
                f" [declared tests: {plan['declared_test_state']}]"
            )
            lines.extend(f"  {i}. {step}" for i, step in enumerate(plan["steps"], 1))
            lines.extend(f"  MANUAL {gate['gate']}: {gate['description']}" for gate in plan["manual_gates"])
    lines.append("\nDeclaration/path metadata check only. No builds, tests, rights verification, store eligibility, publication or transfers executed or approved.")
    return "\n".join(lines) + "\n"


class _SingleOption(argparse.Action):
    """Refuse repeated options in commands with explicit single-value inputs."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error(f"{option_string} may only be provided once")
        setattr(namespace, self.dest, values)


def _scaffold_cli(args):
    # Import writable functionality only when this new command was selected.
    from . import scaffold
    try:
        root = workspace_directory(args.workspace)
        destination = portable_path(args.destination, "--destination")
        slug = destination.split("/")[-1]
        if len(slug) > 63 or not SLUG.fullmatch(slug):
            raise InvalidInput("scaffold destination leaf must be a lowercase app slug")
        name = bounded_text(args.name, "--name", 120)
        if len(args.target) != len(set(args.target)):
            raise InvalidInput("scaffold --target must not repeat a target")
        if args.apply > 1:
            raise InvalidInput("scaffold --apply may only be provided once")
        targets = sorted(args.target)
        scaffold.validate_destination(root, destination)
        declaration, files = scaffold.build_files(destination, slug, name, args.kind, targets)
        # Validate the exact emitted declaration through the existing
        # baseline parser, before writing anything in the selected workspace.
        parse_manifest(declaration)
        report = scaffold.make_report(destination, slug, name, args.kind, targets, files, bool(args.apply))
        if args.apply:
            scaffold.create_project(root, destination, files)
    except (InvalidInput, scaffold.ScaffoldError) as error:
        print(f"Invalid input: {error}", file=sys.stderr)
        return 2
    output = (json.dumps(report, ensure_ascii=True, indent=2) + "\n"
              if args.output == "json" else scaffold.as_text(report))
    try:
        sys.stdout.write(output)
        sys.stdout.flush()
    except OSError:
        # Suppress a second buffered stdout failure at interpreter shutdown.
        try:
            stdout_fd = sys.stdout.fileno()
            null_fd = os.open(os.devnull, os.O_WRONLY)
            if null_fd != stdout_fd:
                try:
                    os.dup2(null_fd, stdout_fd)
                finally:
                    os.close(null_fd)
        except (OSError, ValueError, AttributeError):
            pass
        print("Could not write scaffold report; if --apply was used, inspect the destination", file=sys.stderr)
        return 2
    return 0


def main(argv=None):
    actual_argv = sys.argv[1:] if argv is None else list(argv)
    # The parser's root usage is part of previous commands' diagnostics.
    # Keep its original command list for an explicit old command; advertise
    # the new command in root help and all other root invocations.
    legacy_command = bool(actual_argv and actual_argv[0] in {"check", "plan", "scaffold"})
    parser = argparse.ArgumentParser(
        prog="python -B -m kindie_kit",
        description="Offline declaration checks and explicit local web-prototype scaffolding.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, purpose in (
        ("check", "Check declarations and explicit local paths"),
        ("plan", "Check and emit read-only human action plan with manual gates"),
    ):
        child = sub.add_parser(name, help=purpose, description=purpose)
        child.add_argument("--workspace", required=True, help="Explicit trusted workspace directory")
        child.add_argument("--manifest", required=True, help="Relative slash path to UTF-8 JSON manifest")
        child.add_argument("--output", choices=("text", "json"), default="text")
    create = sub.add_parser("scaffold", allow_abbrev=False,
                            help="Plan or explicitly create a new local web prototype")
    create.add_argument("--workspace", action=_SingleOption, required=True,
                        help="Explicit trusted existing workspace")
    create.add_argument("--destination", action=_SingleOption, required=True,
                        help="New relative directory; its parent must already exist")
    create.add_argument("--kind", action=_SingleOption, choices=sorted(APP_KINDS), required=True)
    create.add_argument("--name", action=_SingleOption, required=True,
                        help="Prototype display name")
    create.add_argument("--target", action="append", choices=sorted(TARGETS), required=True,
                        help="Intended future native target; repeat for two targets")
    create.add_argument("--apply", action="count", default=0,
                        help="Actually create the absent destination (default: dry-run)")
    create.add_argument("--output", action=_SingleOption, choices=("text", "json"),
                        help="Report format (default: text)")
    if not legacy_command:
        checklist = sub.add_parser(
            "launch-checklist", allow_abbrev=False,
            help="Review one release's local operational evidence declarations",
        )
        checklist.add_argument("--workspace", action=_SingleOption, required=True,
                               help="Explicit trusted existing workspace")
        checklist.add_argument("--manifest", action=_SingleOption, required=True,
                               help="Relative path to the existing app manifest")
        checklist.add_argument("--checklist", action=_SingleOption, required=True,
                               help="Relative path to a launch checklist JSON manifest")
        checklist.add_argument("--output", action=_SingleOption, choices=("text", "json"),
                               help="Report format (default: text)")
    args = parser.parse_args(actual_argv)
    if args.command == "scaffold":
        return _scaffold_cli(args)
    if args.command == "launch-checklist":
        from . import launch_checklist
        return launch_checklist.run(args, sys.modules[__name__])
    try:
        root = workspace_directory(args.workspace)
        apps = read_manifest(root, args.manifest)
        report = make_report(args.command, root, apps)
    except InvalidInput as error:
        print(f"Invalid input: {error}", file=sys.stderr)
        return 2
    output = json.dumps(report, ensure_ascii=True, indent=2) + "\n" if args.output == "json" else as_text(report)
    try:
        sys.stdout.write(output)
        sys.stdout.flush()
    except OSError:
        print("Could not write report", file=sys.stderr)
        return 2
    return 1 if report["findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
