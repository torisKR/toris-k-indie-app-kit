#!/usr/bin/env python3
"""Plan human review of declared asset uses; local anonymous records only."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys

MAX_BYTES = 256 * 1024
MAX_ASSETS = 256
SLUG = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", re.ASCII)
VERSION = re.compile(r"(?:0|[1-9][0-9]{0,8})\.(?:0|[1-9][0-9]{0,8})\.(?:0|[1-9][0-9]{0,8})", re.ASCII)
ASSET_ID = re.compile(r"asset-[0-9]{1,6}", re.ASCII)
SOURCE_ID = re.compile(r"source-[0-9]{1,6}", re.ASCII)
EVIDENCE_ID = re.compile(r"evidence-[0-9]{1,6}", re.ASCII)
KINDS = ("audio", "font", "image", "other", "sprite", "video")
ORIGINS = ("original", "generated", "third_party", "unknown")
CHANNELS = ("embedded_app", "public_promotion", "source_redistribution")
USE_STATES = ("unreviewed", "recorded_allow", "recorded_deny")
CONDITION_STATES = ("unknown", "not_required", "outstanding", "recorded_complete")
REASON_GUIDANCE = {
    "origin_unknown": "제작 주체·원출처와 사용한 입력 자료의 권리 근거를 사람에게 확인받기.",
    "source_reference_missing": "출처 또는 제작 기록의 별도 로컬 관리 번호를 확인하기.",
    "use_unreviewed": "이 사용 용도 자체의 최신 적용 조건과 실제 권리 범위를 사람이 검토하기.",
    "use_declared_denied": "이 용도에 사용하지 말고 권리 있는 대체 자료 또는 별도 허락을 검토하기.",
    "conditions_unknown": "이 용도의 표시·고지·수정·기타 조건을 별도 확인하기.",
    "conditions_outstanding": "사람이 확인한 조건의 이행 기록을 검토하고 미완료 상태를 보류하기.",
    "use_evidence_missing": "해당 용도의 별도 권리/조건 검토 기록을 확인하기.",
}
CHANNEL_GUIDANCE = {
    "embedded_app": "앱·게임에 포함하여 배포할 실제 파일·상업적 이용 범위와 조건을 확인하기.",
    "public_promotion": "공개 홍보 이미지·영상 등 실제 공개 매체의 별도 이용 범위와 조건을 확인하기.",
    "source_redistribution": "편집 가능한 원본 및 공개 소스 재배포에 적용되는 별도 이용 범위와 조건을 확인하기.",
}


class InputError(ValueError):
    """Invalid or unreadable input; no report is emitted."""


class SafeParser(argparse.ArgumentParser):
    def error(self, _message):
        self.print_usage(sys.stderr)
        self.exit(2, "error: invalid arguments; see --help\n")


def reject_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError("duplicate JSON key")
        result[key] = value
    return result


def bounded_integer(token):
    if token != "1":
        raise InputError("unsupported integer")
    return int(token)


def reject_number(_value):
    raise InputError("unsupported numeric value")


def regular(st):
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return stat.S_ISREG(st.st_mode) and not (getattr(st, "st_file_attributes", 0) & reparse)


def read_input(path):
    # Explicit regular leaf, trusted stationary parent; not a sandbox.
    fd = None
    try:
        original = path.lstat()
        if not regular(original):
            raise InputError("input must be a regular file, not a link or reparse point")
        if original.st_size > MAX_BYTES:
            raise InputError("input exceeds 256 KiB")
        flags = (os.O_RDONLY | getattr(os, "O_BINARY", 0)
                 | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as stream:
            fd = None
            opened = os.fstat(stream.fileno())
            if (not regular(opened) or (opened.st_dev, opened.st_ino)
                    != (original.st_dev, original.st_ino)):
                raise InputError("input changed or is not a regular file")
            if opened.st_size > MAX_BYTES:
                raise InputError("input exceeds 256 KiB")
            raw = stream.read(MAX_BYTES + 1)
    except InputError:
        raise
    except (OSError, ValueError):
        raise InputError("cannot read input") from None
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
    if len(raw) > MAX_BYTES:
        raise InputError("input exceeds 256 KiB")
    try:
        return json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=reject_duplicates,
                          parse_int=bounded_integer, parse_float=reject_number,
                          parse_constant=reject_number)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise InputError("input must be valid UTF-8 JSON without a BOM") from None


def exact(value, fields, label):
    if type(value) is not dict or set(value) != set(fields):
        raise InputError(f"{label}: expected exactly {', '.join(sorted(fields))}")


def member(value, choices, label):
    if type(value) is not str or value not in choices:
        raise InputError(f"{label}: expected one of {', '.join(choices)}")
    return value


def token(value, pattern, label, optional=False):
    if optional and value is None:
        return False
    if type(value) is not str or not pattern.fullmatch(value):
        raise InputError(f"{label}: expected an anonymous local numbered token")
    return True


def validate(value):
    exact(value, ("schema_version", "release", "assets"), "input")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise InputError("schema_version: expected integer 1")
    release = value["release"]
    exact(release, ("app", "target", "version"), "release")
    app, version = release["app"], release["version"]
    if type(app) is not str or len(app) > 63 or not SLUG.fullmatch(app):
        raise InputError("release.app: expected local lowercase ASCII slug")
    target = member(release["target"], ("android", "ios"), "release.target")
    if type(version) is not str or not VERSION.fullmatch(version):
        raise InputError("release.version: expected X.Y.Z with 1 through 9 digits per component")
    assets = value["assets"]
    if type(assets) is not list or len(assets) > MAX_ASSETS:
        raise InputError("assets: expected 0 through 256 asset objects")
    observed = {}
    for asset in assets:
        exact(asset, ("id", "media_kind", "origin", "source_ref", "uses"), "asset")
        token(asset["id"], ASSET_ID, "asset.id")
        ident = asset["id"]
        if ident in observed:
            raise InputError("assets: duplicate asset id")
        kind = member(asset["media_kind"], KINDS, "asset.media_kind")
        origin = member(asset["origin"], ORIGINS, "asset.origin")
        source_recorded = token(asset["source_ref"], SOURCE_ID, "asset.source_ref", optional=True)
        uses = asset["uses"]
        if type(uses) is not list or not 1 <= len(uses) <= len(CHANNELS):
            raise InputError("asset.uses: expected 1 through 3 requested use objects")
        seen = {}
        for use in uses:
            exact(use, ("channel", "review_state", "condition_state", "evidence_ref"), "use")
            channel = member(use["channel"], CHANNELS, "use.channel")
            if channel in seen:
                raise InputError("asset.uses: duplicate use channel")
            review = member(use["review_state"], USE_STATES, "use.review_state")
            condition = member(use["condition_state"], CONDITION_STATES, "use.condition_state")
            evidence = token(use["evidence_ref"], EVIDENCE_ID, "use.evidence_ref", optional=True)
            seen[channel] = (review, condition, evidence)
        observed[ident] = (kind, origin, source_recorded, seen)
    return {"app": app, "target": target, "version": version}, observed


def build_report(value):
    release, observed = validate(value)
    rows = []
    queue = []
    channel_counts = {channel: {"requested": 0, "review_items": 0} for channel in CHANNELS}
    for ident, (kind, origin, source_recorded, uses) in sorted(observed.items()):
        use_rows = []
        for channel, (review, condition, evidence) in sorted(uses.items()):
            reasons = []
            if origin == "unknown":
                reasons.append("origin_unknown")
            if not source_recorded:
                reasons.append("source_reference_missing")
            if review == "unreviewed":
                reasons.append("use_unreviewed")
            elif review == "recorded_deny":
                reasons.append("use_declared_denied")
            if condition == "unknown":
                reasons.append("conditions_unknown")
            elif condition == "outstanding":
                reasons.append("conditions_outstanding")
            if not evidence:
                reasons.append("use_evidence_missing")
            row = {"channel": channel, "review_state": review, "condition_state": condition,
                   "evidence_reference_declared": evidence, "review_reasons": reasons}
            use_rows.append(row)
            channel_counts[channel]["requested"] += 1
            if reasons:
                channel_counts[channel]["review_items"] += 1
                queue.append({"asset_id": ident, "media_kind": kind, "origin": origin, **row,
                              "internal_review_ko": [CHANNEL_GUIDANCE[channel],
                                                     *(REASON_GUIDANCE[reason] for reason in reasons)]})
        rows.append({"asset_id": ident, "media_kind": kind, "origin": origin,
                     "source_reference_declared": source_recorded, "requested_uses": use_rows,
                     "unrequested_channels": [key for key in CHANNELS if key not in uses]})
    status = ("no_records" if not rows else
              "review_required" if queue else "no_declared_review_items")
    return {
        "schema_version": 1, "scope": "local_declared_asset_use_review",
        "status": status, "data_verified": False, "rights_verified": False,
        "publication_approved": False, "external_actions_performed": False,
        "release": release,
        "summary": {
            "provided_assets": len(rows),
            "requested_uses": sum(x["requested"] for x in channel_counts.values()),
            "review_queue_items": len(queue),
            "assets_with_review_items": len({x["asset_id"] for x in queue}),
            "per_channel": channel_counts,
        },
        "assets": rows, "review_queue": queue,
    }


def render_text(report):
    release, summary = report["release"], report["summary"]
    lines = [
        f"에셋 사용 용도별 내부 검토: {report['status']}",
        f"{release['app']} / {release['target']} / v{release['version']}",
        f"제공 에셋 {summary['provided_assets']} | 요청 용도 {summary['requested_uses']}"
        f" | 검토 항목 {summary['review_queue_items']} | 검토 대상 에셋 {summary['assets_with_review_items']}",
        "제공한 익명 선언만 사용. 실제 파일·출처·권리·고지·조건·증거의 존재나 내용 검증 없음.",
        "용도별 선언만 비교하며 다른 용도에 사용 권한을 전이하지 않음. 순서는 에셋 ID와 용도 코드 순.",
        "저작권·라이선스·법률 판단, 계약/약관 해석·권한 부여, 공개/출시 승인 또는 실제 실행 없음.",
        "",
        "요청 용도별 집계:",
    ]
    for channel, counts in summary["per_channel"].items():
        lines.append(f"- {channel}: 요청 {counts['requested']} / 검토 {counts['review_items']}")
    lines += ["", "제공 에셋별 선언:"]
    for asset in report["assets"]:
        source = "있음(선언)" if asset["source_reference_declared"] else "미제공"
        lines.append(f"- {asset['asset_id']} | {asset['media_kind']} | 출처 {asset['origin']} | 출처 참조 {source}")
        for row in asset["requested_uses"]:
            evidence = "있음(선언)" if row["evidence_reference_declared"] else "미제공"
            lines.append(f"  {row['channel']}: 검토 {row['review_state']} / 조건 {row['condition_state']}"
                         f" / 증거 참조 {evidence}")
        if asset["unrequested_channels"]:
            lines.append("  미요청(미판정): " + ", ".join(asset["unrequested_channels"]))
    lines += ["", "사람의 내부 검토 큐:"]
    for row in report["review_queue"]:
        lines.append(f"- {row['asset_id']} / {row['channel']}: {', '.join(row['review_reasons'])}")
        lines.extend("  확인: " + text for text in row["internal_review_ko"])
    if not report["review_queue"]:
        lines.append("제공 자료의 검토 조건에 해당하는 항목 없음. 실제 권리·자료 완전성·공개 가능성 검증은 별도.")
    if report["status"] == "no_records":
        lines.append("제공 에셋이 없어 검토할 선언 근거 없음.")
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
    parser.add_argument("--input", action="append", required=True, help="explicit local UTF-8 JSON file")
    parser.add_argument("--output", action="append", choices=("text", "json"), help="stdout format (default: text)")
    args = parser.parse_args()
    try:
        if len(args.input) != 1 or not args.input[0]:
            raise InputError("provide --input exactly once with a nonempty pathname")
        if args.output is not None and len(args.output) != 1:
            raise InputError("provide --output at most once")
        report = build_report(read_input(Path(args.input[0])))
        fmt = args.output[0] if args.output else "text"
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
    return 0 if report["status"] == "no_declared_review_items" else 1


if __name__ == "__main__":
    raise SystemExit(main())
