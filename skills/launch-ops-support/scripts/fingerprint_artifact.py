#!/usr/bin/env python3
"""Draft local artifact byte evidence; no artifact execution or release approval."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

MIB = 1024 * 1024
DEFAULT_MAX = 512 * MIB
HARD_MAX = 2048 * MIB
CHUNK = MIB
_WINDOWS = os.name == "nt"
SLUG = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", re.ASCII)
COMPONENT = r"(?:0|[1-9][0-9]{0,8})"
VERSION = re.compile(rf"{COMPONENT}\.{COMPONENT}\.{COMPONENT}", re.ASCII)
BUILD_ID = re.compile(rf"{COMPONENT}(?:\.{COMPONENT}){{0,2}}", re.ASCII)
COMMIT = re.compile(r"[0-9a-f]{40}", re.ASCII)
SHA256 = re.compile(r"[0-9a-f]{64}", re.ASCII)
DECIMAL = re.compile(r"[1-9][0-9]{0,9}", re.ASCII)
TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", re.ASCII)


class InputError(ValueError):
    """Invalid input or unreadable/changed artifact; no evidence is emitted."""


class SafeParser(argparse.ArgumentParser):
    def error(self, _message):
        self.print_usage(sys.stderr)
        self.exit(2, "error: invalid arguments; see --help\n")


def one(value, label):
    if value is None:
        return None
    if len(value) != 1 or not value[0]:
        raise InputError(f"provide {label} exactly once with a nonempty value")
    return value[0]


def matching(value, pattern, label):
    if not pattern.fullmatch(value):
        raise InputError(f"invalid {label}")
    return value


def bounded_bytes(value, label):
    if not DECIMAL.fullmatch(value):
        raise InputError(f"{label}: expected ASCII integer from 1 through {HARD_MAX}")
    n = int(value)
    if n > HARD_MAX:
        raise InputError(f"{label}: expected ASCII integer from 1 through {HARD_MAX}")
    return n


def timestamp(value):
    matching(value, TIMESTAMP, "--recorded-at UTC timestamp")
    try:
        observed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        raise InputError("invalid --recorded-at UTC timestamp") from None
    if observed.year < 1900:
        raise InputError("--recorded-at year must be 1900 through 9999")
    return value


def validate(args):
    path = one(args.artifact, "--artifact")
    app = matching(one(args.app, "--app"), SLUG, "--app slug")
    if len(app) > 63:
        raise InputError("--app: expected slug up to 63 characters")
    declared = {
        "app": app, "target": one(args.target, "--target"),
        "version": matching(one(args.version, "--version"), VERSION, "--version"),
        "build_id": matching(one(args.build_id, "--build-id"), BUILD_ID, "--build-id"),
        "source_commit": matching(one(args.source_commit, "--source-commit"), COMMIT,
                                  "--source-commit lowercase 40-hex Git ID"),
        "recorded_at": timestamp(one(args.recorded_at, "--recorded-at")),
    }
    sha = one(args.expect_sha256, "--expect-sha256")
    if sha is not None:
        matching(sha, SHA256, "--expect-sha256 lowercase 64-hex digest")
    size = one(args.expect_bytes, "--expect-bytes")
    if size is not None:
        size = bounded_bytes(size, "--expect-bytes")
    cap = one(args.max_bytes, "--max-bytes")
    cap = DEFAULT_MAX if cap is None else bounded_bytes(cap, "--max-bytes")
    fmt = one(args.output, "--output") or "text"
    return Path(path), declared, sha, size, cap, fmt


def regular(st):
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return stat.S_ISREG(st.st_mode) and not (getattr(st, "st_file_attributes", 0) & reparse)


def identity(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


def signature(st):
    # Same-kind path/path or descriptor/descriptor observations retain
    # ctime, with the separate creation time on Windows where available.
    # These are metadata consistency checks, not an attestation or sandbox.
    value = identity(st) + (st.st_ctime_ns,)
    if _WINDOWS:
        value += (getattr(st, "st_birthtime_ns", None),)
    return value


def cross_signature(st):
    # CPython 3.12 Windows path stat/lstat reports creation time as ctime
    # for compatibility, whereas fstat may report FileBasicInfo.ChangeTime
    # as ctime. They are different quantities, not evidence of a mutation.
    # Separate the field names so a missing birthtime on one observation
    # cannot be compared as if it were the same timestamp. Earlier Windows
    # Python (3.11) lacks birthtime and both APIs use legacy creation time.
    if _WINDOWS:
        birth = getattr(st, "st_birthtime_ns", None)
        if birth is not None:
            return identity(st) + ("birthtime", birth)
        return identity(st) + ("ctime", st.st_ctime_ns)
    return signature(st)


def require_regular(st):
    if not regular(st):
        raise InputError("artifact must be a regular file, not a link or reparse point")


def count_allowed(size, cap):
    if not 1 <= size <= cap:
        raise InputError("artifact size must be nonempty and within the configured byte cap")


def fingerprint(path, cap):
    """Stream one explicit regular leaf; never read more than cap + 1 bytes."""
    fd = None
    try:
        initial = path.lstat()
        require_regular(initial)
        count_allowed(initial.st_size, cap)
        flags = (os.O_RDONLY | getattr(os, "O_BINARY", 0)
                 | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb", buffering=0) as stream:
            fd = None
            opened = os.fstat(stream.fileno())
            require_regular(opened)
            count_allowed(opened.st_size, cap)
            if cross_signature(opened) != cross_signature(initial):
                raise InputError("artifact metadata changed before reading")
            hasher = hashlib.sha256()
            count = 0
            while True:
                block = stream.read(min(CHUNK, cap + 1 - count))
                if not block:
                    break
                count += len(block)
                if count > cap:
                    raise InputError("artifact exceeded the configured byte cap while reading")
                hasher.update(block)
            after = os.fstat(stream.fileno())
            final = path.lstat()
            require_regular(after)
            require_regular(final)
            if (count != opened.st_size or signature(after) != signature(opened)
                    or signature(final) != signature(initial)
                    or cross_signature(final) != cross_signature(after)):
                raise InputError("artifact changed while reading")
            return count, hasher.hexdigest()
    except InputError:
        raise
    except (OSError, ValueError):
        raise InputError("cannot read artifact") from None
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass


def comparison(actual, expected):
    return {"expected": expected, "status": "not_requested" if expected is None else
            ("match" if actual == expected else "mismatch")}


def make_report(declared, count, digest, sha, size, cap):
    checks = {"sha256": comparison(digest, sha), "bytes": comparison(count, size)}
    statuses = {item["status"] for item in checks.values()}
    status = ("expected_values_mismatch" if "mismatch" in statuses else
              "expected_values_match" if "match" in statuses else "fingerprinted")
    return {
        "schema_version": 1,
        "scope": "local_explicit_artifact_byte_fingerprint_draft",
        "status": status,
        "release_approved": False, "declared_metadata_verified": False,
        "artifact_format_or_signing_verified": False, "external_actions_performed": False,
        "declared": declared,
        "observed": {"bytes": count, "sha256": digest},
        "max_bytes": cap,
        "comparison": checks,
    }


def render_text(report):
    d = report["declared"]
    o = report["observed"]
    lines = [
        f"출시 산출물 바이트 기록 초안: {report['status']}",
        f"사용자 선언(검증 안 됨): {d['app']} / {d['target']} / v{d['version']} / build {d['build_id']}",
        f"선언 소스 커밋: {d['source_commit']} | 선언 기록 시각(UTC): {d['recorded_at']}",
        f"관측 바이트: {o['bytes']} (최대 {report['max_bytes']})",
        f"관측 SHA-256: {o['sha256']}",
    ]
    for field, label in (("sha256", "기대 SHA-256"), ("bytes", "기대 바이트")):
        check = report["comparison"][field]
        expected = check["expected"] if check["expected"] is not None else "미지정"
        lines.append(f"{label}: {expected} | {check['status']}")
    lines.append("실제 포맷·서명·소스·버전·테스트·스토어 제출/승인 검증 없음. 출시 승인: false.")
    lines.append("해시는 읽은 바이트의 기록입니다. 정확한 대상·신뢰한 기준값·검토를 사람이 따로 확인하세요.")
    return "\n".join(lines)


def discard_failed_stdout():
    try:
        fd = sys.stdout.fileno()
        null_fd = os.open(os.devnull, os.O_WRONLY)
        if null_fd != fd:
            try:
                os.dup2(null_fd, fd)
            finally:
                os.close(null_fd)
    except (OSError, ValueError, AttributeError):
        pass


def main():
    parser = SafeParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--artifact", required=True, action="append", help="explicit local regular file")
    parser.add_argument("--app", required=True, action="append", help="declared app slug")
    parser.add_argument("--target", required=True, action="append", choices=("android", "ios"))
    parser.add_argument("--version", required=True, action="append", help="declared X.Y.Z version")
    parser.add_argument("--build-id", required=True, action="append", help="declared numeric build ID")
    parser.add_argument("--source-commit", required=True, action="append", help="declared lowercase 40-hex source commit")
    parser.add_argument("--recorded-at", required=True, action="append", help="declared UTC YYYY-MM-DDTHH:MM:SSZ")
    parser.add_argument("--expect-sha256", action="append", help="optional trusted lowercase 64-hex reference")
    parser.add_argument("--expect-bytes", action="append", help="optional trusted reference byte count")
    parser.add_argument("--max-bytes", action="append", help="read cap, default 536870912, max 2147483648")
    parser.add_argument("--output", action="append", choices=("text", "json"), help="stdout format (default: text)")
    args = parser.parse_args()
    try:
        path, declared, sha, size, cap, fmt = validate(args)
        count, digest = fingerprint(path, cap)
        report = make_report(declared, count, digest, sha, size, cap)
        payload = json.dumps(report, ensure_ascii=False, indent=2) if fmt == "json" else render_text(report)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        sys.stdout.buffer.write((payload + "\n").encode("utf-8"))
        sys.stdout.buffer.flush()
    except (OSError, ValueError):
        discard_failed_stdout()
        print("error: unable to write report", file=sys.stderr)
        return 2
    return 1 if report["status"] == "expected_values_mismatch" else 0


if __name__ == "__main__":
    raise SystemExit(main())
