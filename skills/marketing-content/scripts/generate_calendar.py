#!/usr/bin/env python3
"""Generate a local date-only Korean marketing draft calendar from explicit facts."""
import argparse
from datetime import date, timedelta
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata

MAX_BYTES = 64 * 1024
MAX_DAYS = 31
MAX_CLAIMS = 24
ID = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", re.ASCII)
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)

# Editorial suggestions, not current platform requirements or limits.
CHANNELS = {
    "x": ("짧은 게시글 초안", "해당 주장과 일치하는 실제 화면이나 원본 이미지 한 장을 검토합니다."),
    "threads": ("대화형 소개 게시글 초안", "실제 사용 장면을 준비하고 미확인 후기·반응을 넣지 않습니다."),
    "instagram": ("원본 화면 캐러셀 또는 릴스 캡션 초안", "같은 주장의 실제 앱 화면·원본 시각 자료를 검토합니다."),
    "youtube": ("실제 데모 영상 제목·설명문 초안", "해당 주장을 보여주는 실제 동작과 사용 권리가 있는 영상·자막을 준비합니다."),
    "blog": ("소개 글 제목·요약문 초안", "실제 사용 예시 및 출처가 확인된 원본 화면을 검토합니다."),
    "newsletter": ("뉴스레터 제목·도입부 초안", "실제 기능 소개 자료와 수신 동의·해지 안내를 검토합니다."),
}
OBJECTIVES = {"awareness", "waitlist", "launch", "retention"}
CLAIM_STATES = {"draft_allowed", "needs_review"}
WEEKDAY_NAMES = ("월", "화", "수", "목", "금", "토", "일")
REVIEW = (
    "실제 기능·제공 단계·가격/무료 범위와 문구의 사실 일치 확인",
    "공개 가능한 원본 화면·이미지·음원·자막 및 사용 권리·접근성 확인",
    "실제 CTA·링크와 채널의 현재 형식·표시 조건 확인",
    "정확한 버전·대상·문구·공개 범위를 사람에게 확인받기",
)


class InputError(ValueError):
    """Invalid input; no calendar is emitted."""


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


def small_integer(token):
    # Numeric fields are the schema version and ISO weekdays only.
    if token not in ("1", "2", "3", "4", "5", "6", "7"):
        raise InputError("unsupported integer")
    return int(token)


def reject_number(_value):
    raise InputError("unsupported numeric value")


def regular(st):
    flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return stat.S_ISREG(st.st_mode) and not (getattr(st, "st_file_attributes", 0) & flag)


def read_input(path):
    # Explicit regular leaf; trusted stationary parent, not a sandbox.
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
        value = json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=reject_duplicates,
                           parse_int=small_integer, parse_float=reject_number,
                           parse_constant=reject_number)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise InputError("input must be valid UTF-8 JSON without a BOM") from None
    return validate(value)


def exact(value, fields, label):
    if type(value) is not dict or set(value) != set(fields):
        raise InputError(f"{label}: expected exactly {', '.join(sorted(fields))}")


def text(value, label, limit):
    if (type(value) is not str or not 1 <= len(value) <= limit
            or value.strip() != value
            or any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp") for c in value)):
        raise InputError(f"{label}: expected bounded single-line nonempty text")


def enum(value, allowed, label):
    if type(value) is not str or value not in allowed:
        raise InputError(f"{label}: expected one of {', '.join(sorted(allowed))}")


def parse_date(value, label):
    if type(value) is not str or DATE.fullmatch(value) is None:
        raise InputError(f"{label}: expected a real YYYY-MM-DD date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise InputError(f"{label}: expected a real YYYY-MM-DD date") from None
    if parsed.year < 1900:
        raise InputError(f"{label}: year must be between 1900 and 9999")
    return parsed


def validate(value):
    exact(value, ("schema_version", "app", "campaign", "channels", "claims"), "input")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise InputError("schema_version must be integer 1")
    app = value["app"]
    exact(app, ("name", "kind", "audience"), "app")
    text(app["name"], "app.name", 120)
    enum(app["kind"], {"productivity", "game"}, "app.kind")
    text(app["audience"], "app.audience", 160)
    campaign = value["campaign"]
    exact(campaign, ("start_date", "end_date", "objective", "cta"), "campaign")
    start = parse_date(campaign["start_date"], "campaign.start_date")
    end = parse_date(campaign["end_date"], "campaign.end_date")
    if not 0 <= (end - start).days < MAX_DAYS:
        raise InputError("campaign must cover 1 to 31 consecutive inclusive dates")
    enum(campaign["objective"], OBJECTIVES, "campaign.objective")
    if campaign["cta"] is not None:
        text(campaign["cta"], "campaign.cta", 300)

    channels = value["channels"]
    if type(channels) is not list or not 1 <= len(channels) <= len(CHANNELS):
        raise InputError("channels must contain 1 to 6 entries")
    seen = set()
    for channel in channels:
        exact(channel, ("channel", "weekdays"), "channel")
        name = channel["channel"]
        enum(name, CHANNELS, "channel")
        if name in seen:
            raise InputError("channels must not repeat")
        seen.add(name)
        weekdays = channel["weekdays"]
        if (type(weekdays) is not list or not 1 <= len(weekdays) <= 7
                or any(type(day) is not int or not 1 <= day <= 7 for day in weekdays)
                or len(set(weekdays)) != len(weekdays)):
            raise InputError("weekdays must contain 1 to 7 unique ISO weekday integers 1 through 7")

    claims = value["claims"]
    if type(claims) is not list or len(claims) > MAX_CLAIMS:
        raise InputError("claims must contain 0 to 24 entries")
    seen = set()
    for claim in claims:
        exact(claim, ("id", "text", "state"), "claim")
        ident = claim["id"]
        if type(ident) is not str or len(ident) > 63 or ID.fullmatch(ident) is None:
            raise InputError("claim.id must use 1 to 63 lowercase ASCII slug characters")
        if ident in seen:
            raise InputError("claim IDs must be unique")
        seen.add(ident)
        text(claim["text"], "claim.text", 300)
        enum(claim["state"], CLAIM_STATES, "claim.state")
    return value


def build_report(value):
    app = value["app"]
    campaign = value["campaign"]
    start, end = map(date.fromisoformat, (campaign["start_date"], campaign["end_date"]))
    weekdays = {c["channel"]: sorted(c["weekdays"]) for c in value["channels"]}
    allowed = sorted((c for c in value["claims"] if c["state"] == "draft_allowed"),
                     key=lambda c: c["id"])
    items = []
    active_dates = 0
    counts = dict.fromkeys((c for c in CHANNELS if c in weekdays), 0)
    # Same draft claim per active local date; no posting/time inference.
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        selected = [c for c in counts if day.isoweekday() in weekdays[c]]
        if not selected:
            continue
        claim = allowed[active_dates % len(allowed)] if allowed else None
        active_dates += 1
        for channel in selected:
            counts[channel] += 1
            content_format, visual_brief = CHANNELS[channel]
            review = list(REVIEW)
            if channel == "newsletter":
                review.append("실제 수신 동의 및 해지·발송 범위를 별도로 확인")
            if campaign["cta"] is None:
                review.append("CTA 미정: 필요한 경우 승인된 실제 행동과 링크를 정하기")
            items.append({
                "date": day.isoformat(), "weekday": day.isoweekday(), "channel": channel,
                "claim_id": None if claim is None else claim["id"],
                "status": "claim_review_required" if claim is None else "draft_review_required",
                "content_format": content_format, "visual_brief": visual_brief,
                "draft": None if claim is None else {
                    "title": f"{app['name']}: {claim['text']}",
                    "body": claim["text"], "cta": campaign["cta"],
                },
                "manual_review": review,
            })
    findings = []
    if not allowed:
        findings.append({"code": "no_draft_allowed_claim"})
    for channel, slots in counts.items():
        if not slots:
            findings.append({"code": "channel_has_no_dates", "channel": channel})
    return {
        "schema_version": 1, "status": "needs_input" if findings else "drafts_available",
        "scope": "local_date_only_draft_calendar",
        "publication_approved": False, "external_actions_performed": False,
        "calendar": {"timezone": "Asia/Seoul", "start_date": start.isoformat(), "end_date": end.isoformat()},
        "app": {"name": app["name"], "kind": app["kind"], "audience": app["audience"],
                "objective": campaign["objective"]},
        "summary": {"days": (end - start).days + 1, "channels": len(counts),
                    "active_dates": active_dates, "slots": len(items),
                    "drafts": sum(item["draft"] is not None for item in items),
                    "draft_allowed_claims": len(allowed),
                    "needs_review_claims": len(value["claims"]) - len(allowed)},
        "channel_counts": [{"channel": channel, "weekdays": weekdays[channel], "slots": slots}
                           for channel, slots in counts.items()],
        "findings": findings, "items": items,
    }


def render_text(report):
    calendar, app, summary = report["calendar"], report["app"], report["summary"]
    lines = [
        f"한국어 마케팅 초안 달력: {report['status']}",
        f"Asia/Seoul 날짜 기준: {calendar['start_date']} ~ {calendar['end_date']}",
        f"앱: {app['name']} ({app['kind']}) | 대상: {app['audience']} | 목표: {app['objective']}",
        f"게시 후보 {summary['slots']}개 / 초안 {summary['drafts']}개 / 활동 날짜 {summary['active_dates']}일"
        f" | 초안 허용 선언 {summary['draft_allowed_claims']}건 / 추가 검토 {summary['needs_review_claims']}건",
        "실제 예약·게시·성과 검증 없음. 발행 승인: false.",
        "", "채널별 일정:",
    ]
    for entry in report["channel_counts"]:
        names = ", ".join(WEEKDAY_NAMES[d - 1] for d in entry["weekdays"])
        lines.append(f"- {entry['channel']} ({names}): {entry['slots']}개")
    for finding in report["findings"]:
        suffix = f" / {finding['channel']}" if "channel" in finding else ""
        lines.append(f"검토 필요: {finding['code']}{suffix}")
    for item in report["items"]:
        lines += ["", f"{item['date']} ({WEEKDAY_NAMES[item['weekday'] - 1]}) / {item['channel']} / {item['status']}",
                  f"형식: {item['content_format']}", f"자료: {item['visual_brief']}"]
        if item["draft"] is None:
            lines.append("초안 없음: 사람이 검토한 사용 가능한 주장을 먼저 지정하세요.")
        else:
            draft = item["draft"]
            lines += [f"주장 ID: {item['claim_id']}", f"제목: {draft['title']}",
                      f"본문: {draft['body']}", f"CTA: {draft['cta'] if draft['cta'] is not None else '미정'}"]
        lines.extend(f"  검토: {review}" for review in item["manual_review"])
    lines.append("\n제공된 주장도 실제 사실·사용 권리를 검증한 것이 아닙니다. 별도 사람 승인 전 발행하지 마세요.")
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
    # UTF-8 and LF even when piped on a non-UTF-8 Windows locale.
    try:
        sys.stdout.buffer.write((payload + "\n").encode("utf-8"))
        sys.stdout.buffer.flush()
    except (OSError, ValueError):
        discard_failed_stdout()
        print("error: unable to write report", file=sys.stderr)
        return 2
    return 1 if report["findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
