#!/usr/bin/env python3
"""Review anonymized, self-declared Play closed-test observations locally."""
import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import stat
import sys

MAX_BYTES = 64 * 1024
MAX_FEATURES = 32
MAX_FEEDBACK = 64
MAX_BUILD = 2_147_483_647  # bounded observation label, not a store limit
SLUG = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", re.ASCII)
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
CHANNELS = ("play-feedback", "email", "conversation", "other")
NOTE_GROUPS = {
    "recruitment": "closed_test",
    "target_audience": "app_game",
    "app_value": "app_game",
    "first_year_install_estimate": "app_game",
    "readiness_basis": "production_readiness",
}
SOURCE = "https://support.google.com/googleplay/android-developer/answer/14151465"
NOTICE = (
    "입력한 비식별 자체 신고만 검토합니다. 연속 참여·실제 테스터·정책 준수·제출·승인을 검증하지 않습니다. "
    "Local self-declarations only. No verification of tester participation, continuity, policy compliance, "
    "eligibility, submission, or approval."
)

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
    if len(token) > 10 or token.startswith("-"):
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
            raise InputError("input exceeds 64 KiB")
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
                raise InputError("input exceeds 64 KiB")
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
        raise InputError("input exceeds 64 KiB")
    try:
        return json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=reject_duplicates,
                          parse_int=bounded_integer, parse_float=reject_number,
                          parse_constant=reject_number)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise InputError("input must be valid UTF-8 JSON without a BOM") from None


def exact(value, fields, label):
    if type(value) is not dict or set(value) != set(fields):
        raise InputError(f"{label}: expected exactly {', '.join(sorted(fields))}")


def day(value, label):
    if type(value) is not str or not DATE.fullmatch(value):
        raise InputError(f"{label}: expected actual YYYY-MM-DD date")
    try:
        result = date.fromisoformat(value)
    except ValueError:
        raise InputError(f"{label}: expected actual YYYY-MM-DD date") from None
    if result.year < 1900:
        raise InputError(f"{label}: expected year 1900 through 9999")
    return result


def choice(value, options, label):
    if type(value) is not str or value not in options:
        raise InputError(f"{label}: expected one of {', '.join(options)}")


def slug(value, label):
    if type(value) is not str or not 1 <= len(value) <= 40 or not SLUG.fullmatch(value):
        raise InputError(f"{label}: expected an anonymous lowercase ASCII label")


def optional_day(value, label):
    if value is not None:
        day(value, label)


def build(value, label):
    if value is not None and (type(value) is not int or not 1 <= value <= MAX_BUILD):
        raise InputError(f"{label}: expected null or positive bounded integer")


def sequence(value, limit, label):
    if type(value) is not list or len(value) > limit:
        raise InputError(f"{label}: expected array of at most {limit} rows")
    return value


def validate_stage(value, label, statuses, observed):
    if value is None:
        return
    exact(value, ("status", "date", "build"), label)
    choice(value["status"], statuses, label + ".status")
    optional_day(value["date"], label + ".date")
    build(value["build"], label + ".build")
    if value["status"] not in observed and value["build"] is not None:
        raise InputError(f"{label}: unobserved stage must have null build")
    if value["status"] in ("unknown", "not_run") and value["date"] is not None:
        raise InputError(f"{label}: unknown/unrun stage must have null date")


def validate(doc):
    exact(doc, ("schema_version", "source_status", "app", "window", "notes",
                "features", "feedback_collection", "feedback"), "input")
    if type(doc["schema_version"]) is not int or doc["schema_version"] != 1:
        raise InputError("schema_version: expected integer 1")
    choice(doc["source_status"], ("synthetic_demo", "self_reported"), "source_status")
    slug(doc["app"], "app")
    window = doc["window"]
    exact(window, ("start_date", "end_date"), "window")
    optional_day(window["start_date"], "window.start_date")
    optional_day(window["end_date"], "window.end_date")
    if all(window.values()) and window["start_date"] > window["end_date"]:
        raise InputError("window: start_date follows end_date")
    exact(doc["notes"], NOTE_GROUPS, "notes")
    for key in NOTE_GROUPS:
        choice(doc["notes"][key], ("recorded", "missing", "unknown"), "notes." + key)
    feature_ids = set()
    for row in sequence(doc["features"], MAX_FEATURES, "features"):
        exact(row, ("feature", "usage", "behavior"), "feature row")
        slug(row["feature"], "feature")
        if row["feature"] in feature_ids:
            raise InputError("duplicate feature label")
        feature_ids.add(row["feature"])
        choice(row["usage"], ("observed", "not_observed", "unknown"), "feature.usage")
        choice(row["behavior"], ("matches", "differs", "unknown"), "feature.behavior")
        if row["usage"] != "observed" and row["behavior"] != "unknown":
            raise InputError("feature: unobserved usage cannot declare observed behavior")
    collection = doc["feedback_collection"]
    exact(collection, ("status", "channels"), "feedback_collection")
    choice(collection["status"], ("observed", "none_observed", "unknown"), "feedback_collection.status")
    channels = sequence(collection["channels"], len(CHANNELS), "feedback_collection.channels")
    for channel in channels:
        choice(channel, CHANNELS, "feedback channel")
    if len(channels) != len(set(channels)):
        raise InputError("duplicate feedback channel")
    theme_ids = set()
    for row in sequence(doc["feedback"], MAX_FEEDBACK, "feedback"):
        exact(row, ("theme", "feature", "kind", "channel", "date", "build",
                    "change", "recheck"), "feedback row")
        slug(row["theme"], "feedback.theme")
        if row["theme"] in theme_ids:
            raise InputError("duplicate feedback theme")
        theme_ids.add(row["theme"])
        if row["feature"] is not None:
            slug(row["feature"], "feedback.feature")
            if row["feature"] not in feature_ids:
                raise InputError("feedback: unknown feature reference")
        choice(row["kind"], ("bug", "usability", "request", "praise", "other"), "feedback.kind")
        choice(row["channel"], CHANNELS + ("unknown",), "feedback.channel")
        optional_day(row["date"], "feedback.date")
        build(row["build"], "feedback.build")
        validate_stage(row["change"], "change",
                       ("changed", "not_needed", "pending", "unknown"), ("changed",))
        validate_stage(row["recheck"], "recheck",
                       ("passed", "failed", "not_run", "unknown"), ("passed", "failed"))
    if doc["feedback"] and collection["status"] != "observed":
        raise InputError("feedback rows conflict with collection status")
    return doc


def canonical_stage(stage):
    if stage is None:
        return None
    return {key: stage[key] for key in ("status", "date", "build")}


def canonical_feedback(row):
    return {
        **{key: row[key] for key in ("theme", "feature", "kind", "channel", "date", "build")},
        "change": canonical_stage(row["change"]),
        "recheck": canonical_stage(row["recheck"]),
    }


def build_report(doc):
    validate(doc)
    items = []

    def add(group, label, code):
        items.append({"group": group, "label": label, "code": code})

    def check_date(value, group, label, stage):
        if value is None:
            add(group, label, stage + "_date_unknown")
        elif ((doc["window"]["start_date"] is not None and value < doc["window"]["start_date"])
              or (doc["window"]["end_date"] is not None and value > doc["window"]["end_date"])):
            add(group, label, stage + "_outside_window")

    for key in ("start_date", "end_date"):
        if doc["window"][key] is None:
            add("closed_test", "window", key + "_unknown")
    for note, group in NOTE_GROUPS.items():
        if doc["notes"][note] != "recorded":
            add(group, note, "note_" + doc["notes"][note])
    if not doc["features"]:
        add("closed_test", "features", "no_declared_features")
    for row in sorted(doc["features"], key=lambda r: r["feature"]):
        label = row["feature"]
        if row["usage"] != "observed":
            add("closed_test", label, "usage_" + row["usage"])
        elif row["behavior"] != "matches":
            add("closed_test", label, "behavior_" + row["behavior"])
    collection = doc["feedback_collection"]
    if collection["status"] != "observed":
        add("closed_test", "feedback", "collection_" + collection["status"])
    elif not doc["feedback"]:
        add("closed_test", "feedback", "no_declared_feedback_themes")
    if not collection["channels"]:
        add("closed_test", "feedback", "collection_channels_unknown")
    trace = []
    for row in sorted(doc["feedback"], key=lambda r: r["theme"]):
        label = row["theme"]
        before = len(items)
        if row["channel"] == "unknown":
            add("closed_test", label, "feedback_channel_unknown")
        elif row["channel"] not in collection["channels"]:
            add("closed_test", label, "feedback_channel_not_declared")
        check_date(row["date"], "closed_test", label, "feedback")
        if row["build"] is None:
            add("closed_test", label, "feedback_build_unknown")
        change = row["change"]
        recheck = row["recheck"]
        group = "production_readiness"
        if change is None:
            add(group, label, "change_not_recorded")
        elif change["status"] != "changed":
            if change["status"] in ("pending", "unknown"):
                add(group, label, "change_" + change["status"])
            elif row["kind"] != "praise":
                add(group, label, "no_change_decision_review")
            if change["status"] != "unknown":
                check_date(change["date"], group, label, "change")
        else:
            check_date(change["date"], group, label, "change")
            if change["build"] is None:
                add(group, label, "change_build_unknown")
            if (change["build"] is not None and row["build"] is not None
                    and change["build"] <= row["build"]):
                add(group, label, "change_build_not_later")
            if recheck is None:
                add(group, label, "recheck_not_recorded")
            elif recheck["status"] in ("unknown", "not_run"):
                add(group, label, "recheck_" + recheck["status"])
        if change is not None and change["date"] is not None and row["date"] is not None:
            if change["date"] < row["date"]:
                add(group, label, "change_before_feedback")
        if recheck is not None and recheck["status"] in ("passed", "failed"):
            if change is None or change["status"] != "changed":
                add(group, label, "recheck_without_changed_build")
            check_date(recheck["date"], group, label, "recheck")
            if recheck["build"] is None:
                add(group, label, "recheck_build_unknown")
            elif (change is not None and change["build"] is not None
                  and recheck["build"] != change["build"]):
                add(group, label, "recheck_build_mismatch")
            if (row["date"] is not None and recheck["date"] is not None
                    and recheck["date"] < row["date"]):
                add(group, label, "recheck_before_feedback")
            if (change is not None and change["date"] is not None and recheck["date"] is not None
                    and recheck["date"] < change["date"]):
                add(group, label, "recheck_before_change")
            if recheck["status"] == "failed":
                add(group, label, "recheck_failed")
        codes = [item["code"] for item in items[before:]]
        trace.append({**canonical_feedback(row), "review_codes": codes})
    # Stable presentation; app notes are not generated answers or verified documents.
    return {
        "schema_version": 1,
        "source_status": doc["source_status"],
        "app": doc["app"],
        "observation_window": {key: doc["window"][key] for key in ("start_date", "end_date")},
        "status": "declared_review_needed" if items else "no_declared_review_items",
        "data_verified": False,
        "eligibility_verified": False,
        "production_access_approved": False,
        "official_requirement_checked": False,
        "official_source": SOURCE,
        "notice": NOTICE,
        "summary": {
            "declared_features": len(doc["features"]),
            "feedback_themes": len(trace),
            "themes_with_declared_change_and_pass": sum(
                not row["review_codes"] and row["change"] is not None
                and row["change"]["status"] == "changed" and row["recheck"] is not None
                and row["recheck"]["status"] == "passed" for row in trace
            ),
            "review_items": len(items),
        },
        "question_notes": {key: doc["notes"][key] for key in NOTE_GROUPS},
        "declared_features": [
            {key: row[key] for key in ("feature", "usage", "behavior")}
            for row in sorted(doc["features"], key=lambda r: r["feature"])
        ],
        "feedback_collection": {
            "status": collection["status"], "channels": sorted(collection["channels"]),
        },
        "feedback_trace": trace,
        "review_items": items,
    }


def fmt(value):
    return "?" if value is None else str(value)


def stage(value):
    if value is None:
        return "not_recorded"
    return f"{value['status']} [{fmt(value['date'])}; build {fmt(value['build'])}]"


def review_action(code):
    # Short bilingual next steps; the codes remain machine-readable in JSON.
    if code.endswith("_date_unknown"):
        return "실제 날짜 확인 / Confirm observed date"
    if code.endswith("_outside_window") or code in ("start_date_unknown", "end_date_unknown"):
        return "실제 관측기간 확인 / Check observation window"
    if code.endswith("_build_unknown"):
        return "실제 빌드 기록 확인 / Confirm recorded build"
    if code == "change_build_not_later":
        return "의견 이전 빌드와 변경 빌드 확인 / Check feedback and changed builds"
    if code == "recheck_build_mismatch":
        return "변경 빌드에서 재검증했는지 확인 / Confirm recheck on changed build"
    if "_before_" in code:
        return "의견·변경·재검증 날짜 순서 확인 / Review event chronology"
    if code == "note_unknown" or code == "note_missing":
        return "본인의 기록을 확인·정리 / Review your own notes"
    if code.startswith("usage_") or code.startswith("behavior_") or code == "no_declared_features":
        return "실제 사용 범위·예상과 다른 점 확인 / Review actual feature use and differences"
    if code.startswith("collection_") or code.startswith("feedback_channel") or code == "no_declared_feedback_themes":
        return "실제 받은 의견·수집 경로 확인 / Review real feedback and channels"
    if code == "no_change_decision_review":
        return "변경하지 않은 실제 이유 검토 / Review the decision not to change"
    if code.startswith("change_"):
        return "실제 수정 또는 미해결 상태 확인 / Review change or pending state"
    if code.startswith("recheck_"):
        return "실제 재검증 결과 또는 미실행 상태 확인 / Review retest outcome or absence"
    raise AssertionError("unknown review code")


def render_text(report):
    window = report["observation_window"]
    summary = report["summary"]
    source = ("합성 실습 / SYNTHETIC DEMO - NOT REAL EVIDENCE"
              if report["source_status"] == "synthetic_demo"
              else "자체 신고 / SELF-REPORTED - UNVERIFIED")
    lines = [
        "Google Play 비공개 테스트 기록 검토 / Closed-test record review",
        source, NOTICE,
        f"앱 / App: {report['app']} | 관측기간 / Observation window: "
        f"{fmt(window['start_date'])} .. {fmt(window['end_date'])}",
        f"상태 / Status: {report['status']} | "
        f"검토 항목 / Review items: {summary['review_items']}",
        "1. 비공개 테스트 / Closed test",
        f"  모집 기록 / Recruitment: {report['question_notes']['recruitment']}",
        f"  피드백 수집 / Feedback collection: {report['feedback_collection']['status']} | "
        + (", ".join(report["feedback_collection"]["channels"]) or "?"),
    ]
    for row in report["declared_features"]:
        lines.append(f"  기능 / Feature {row['feature']}: {row['usage']} / {row['behavior']}")
    lines.extend(["2. 앱·게임 맥락 / App or game", *(
        f"  {key}: {report['question_notes'][key]}" for key in
        ("target_audience", "app_value", "first_year_install_estimate")
    ), "3. 출시 준비 기록 / Production readiness record",
        f"  준비 근거 / Readiness basis: {report['question_notes']['readiness_basis']}",
        "  의견 → 변경 → 재검증 / Feedback -> change -> recheck"])
    for row in report["feedback_trace"]:
        lines.append(f"  {row['theme']} ({row['kind']}, {row['channel']}, "
                     f"feature {fmt(row['feature'])}): {fmt(row['date'])}; build {fmt(row['build'])}"
                     f" -> {stage(row['change'])} -> {stage(row['recheck'])}")
    lines.append("검토 필요 / Review needed:")
    for item in report["review_items"]:
        lines.append(f"  {item['group']} | {item['label']} | {item['code']}: "
                     + review_action(item["code"]))
    if not report["review_items"]:
        lines.append("  선언 검토 항목 없음 / No declared review items; not approval.")
    lines.append("실제 질문·요건·상태는 Console에서 직접 확인 / Check current requirements and actual status in Console: " + SOURCE)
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
        output = args.output[0] if args.output else "text"
        payload = json.dumps(report, ensure_ascii=False, indent=2) if output == "json" else render_text(report)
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
