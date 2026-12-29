#!/usr/bin/env python3
"""Summarize explicit local Korean campaign install-cohort aggregates."""
import argparse
from datetime import date, timedelta
import json
import os
from pathlib import Path
import re
import stat
import sys

MAX_BYTES = 128 * 1024
MAX_DAYS = 31
MAX_CHANNELS = 16
MAX_ROWS = MAX_DAYS * MAX_CHANNELS
MAX_COUNT = 1_000_000_000
MAX_SPEND = 1_000_000_000_000
CHANNEL = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", re.ASCII)
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)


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
    if len(token) > 13 or token.startswith("-"):
        raise InputError("unsupported integer")
    return int(token)


def reject_number(_value):
    raise InputError("unsupported numeric value")


def regular(st):
    flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return stat.S_ISREG(st.st_mode) and not (getattr(st, "st_file_attributes", 0) & flag)


def read_input(path):
    # Explicit regular leaf in a trusted, stationary parent. Not a sandbox.
    fd = None
    try:
        original = path.lstat()
        if not regular(original):
            raise InputError("input must be a regular file, not a link or reparse point")
        if original.st_size > MAX_BYTES:
            raise InputError("input exceeds 128 KiB")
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
                raise InputError("input exceeds 128 KiB")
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
        raise InputError("input exceeds 128 KiB")
    try:
        return json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=reject_duplicates,
                          parse_int=bounded_integer, parse_float=reject_number,
                          parse_constant=reject_number)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise InputError("input must be valid UTF-8 JSON without a BOM") from None


def exact(value, fields, label):
    if type(value) is not dict or set(value) != set(fields):
        raise InputError(f"{label}: expected exactly {', '.join(sorted(fields))}")


def integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise InputError(f"{label}: expected integer {low} through {high}")
    return value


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


def slug(value):
    if (type(value) is not str or not 1 <= len(value) <= 32
            or not CHANNEL.fullmatch(value)):
        raise InputError("channel: expected lowercase ASCII slug (1–32 characters)")
    return value


def validate(value):
    exact(value, ("schema_version", "measurement", "channels", "rows"), "input")
    integer(value["schema_version"], 1, 1, "schema_version")
    measure = value["measurement"]
    exact(measure, ("timezone", "currency", "spend_unit", "count_scope", "start_date",
                    "end_date", "paid_window_days", "observed_through"), "measurement")
    required = {"timezone": "Asia/Seoul", "currency": "KRW", "spend_unit": "whole_krw",
                "count_scope": "disjoint_install_cohorts"}
    for key, expected in required.items():
        if type(measure[key]) is not str or measure[key] != expected:
            raise InputError(f"measurement.{key}: expected {expected}")
    start = day(measure["start_date"], "measurement.start_date")
    end = day(measure["end_date"], "measurement.end_date")
    through = day(measure["observed_through"], "measurement.observed_through")
    window = integer(measure["paid_window_days"], 1, 30, "measurement.paid_window_days")
    days = (end - start).days + 1
    if not 1 <= days <= MAX_DAYS:
        raise InputError("measurement: expected 1 through 31 inclusive cohort dates")
    # Compare differences, not end + window, to avoid overflowing 9999-12-31.
    if (through - end).days < window - 1:
        raise InputError("measurement: declared observation does not cover the last cohort window")
    if type(value["channels"]) is not list or not 1 <= len(value["channels"]) <= MAX_CHANNELS:
        raise InputError("channels: expected 1 through 16 channel IDs")
    channels = sorted(slug(channel) for channel in value["channels"])
    if len(set(channels)) != len(channels):
        raise InputError("channels: duplicate channel")
    rows = value["rows"]
    if type(rows) is not list or len(rows) > MAX_ROWS or len(rows) > days * len(channels):
        raise InputError("rows: expected at most one row per declared date and channel")
    observed = {}
    for row in rows:
        exact(row, ("date", "channel", "installs", "paid_users", "spend_krw"), "row")
        when = day(row["date"], "row.date")
        channel = slug(row["channel"])
        if not start <= when <= end or channel not in channels:
            raise InputError("row: date or channel outside declared measurement")
        key = (when, channel)
        if key in observed:
            raise InputError("row: duplicate date and channel")
        installs = integer(row["installs"], 0, MAX_COUNT, "row.installs")
        paid = integer(row["paid_users"], 0, MAX_COUNT, "row.paid_users")
        spend = integer(row["spend_krw"], 0, MAX_SPEND, "row.spend_krw")
        if paid > installs:
            raise InputError("row: paid_users exceeds installs")
        observed[key] = (installs, paid, spend)
    dates = [start + timedelta(days=i) for i in range(days)]
    # Never return raw unknown JSON or the input pathname.
    return {**required, "start_date": start.isoformat(), "end_date": end.isoformat(),
            "paid_window_days": window, "observed_through": through.isoformat()}, dates, channels, observed


def rounded(numerator, denominator):
    """Exact nonnegative ratio rounded to 2 decimals (half up), or unavailable."""
    if denominator == 0:
        return None
    units, remainder = divmod(numerator * 100, denominator)
    units += (2 * remainder >= denominator)
    return f"{units // 100}.{units % 100:02d}"


def aggregate(expected, observed):
    values = [observed[key] for key in expected if key in observed]
    count = len(values)
    if count:
        installs = sum(v[0] for v in values)
        paid = sum(v[1] for v in values)
        spend = sum(v[2] for v in values)
    else:
        installs = paid = spend = None
    return {
        "coverage": {"expected_rows": len(expected), "observed_rows": count,
                     "missing_rows": len(expected) - count},
        "observed_totals": {"installs": installs, "paid_users": paid, "spend_krw": spend},
        "ratios": {
            "install_to_paid_percent": rounded(paid * 100, installs) if count else None,
            "spend_per_install_krw": rounded(spend, installs) if count else None,
            "spend_per_paid_user_krw": rounded(spend, paid) if count else None,
        },
    }


def build_report(value):
    measurement, dates, channels, observed = validate(value)
    keys = [(when, channel) for when in dates for channel in channels]
    overall = aggregate(keys, observed)
    missing = [{"date": when.isoformat(), "channel": channel}
               for when, channel in keys if (when, channel) not in observed]
    return {
        "schema_version": 1,
        "status": "incomplete_input" if missing else "complete_input",
        "scope": "local_declared_install_cohort_aggregates",
        "data_verified": False, "external_actions_performed": False,
        "measurement": measurement,
        "overall": overall,
        "by_channel": [{"channel": channel,
                        **aggregate([(when, channel) for when in dates], observed)}
                       for channel in channels],
        "by_date": [{"date": when.isoformat(),
                     **aggregate([(when, channel) for channel in channels], observed)}
                    for when in dates],
        "by_cell": [{"date": when.isoformat(), "channel": channel,
                     **aggregate([(when, channel)], observed)}
                    for when, channel in keys if (when, channel) in observed],
        "missing_cells": missing,
    }


def display(value):
    return "N/A" if value is None else str(value)


def summary(group):
    coverage, totals, ratios = (group["coverage"], group["observed_totals"], group["ratios"])
    return (
        f"입력 {coverage['observed_rows']}/{coverage['expected_rows']} (누락 {coverage['missing_rows']})"
        f" | 설치 {display(totals['installs'])} | 결제 사용자 {display(totals['paid_users'])}"
        f" | 배분 비용(KRW) {display(totals['spend_krw'])}"
        f" | 설치→결제(%) {display(ratios['install_to_paid_percent'])}"
        f" | 설치당 비용(KRW) {display(ratios['spend_per_install_krw'])}"
        f" | 결제 사용자당 비용(KRW) {display(ratios['spend_per_paid_user_krw'])}"
    )


def render_text(report):
    m = report["measurement"]
    lines = [
        f"한국어 캠페인 설치 코호트 관측 요약: {report['status']}",
        f"Asia/Seoul 설치일 {m['start_date']} ~ {m['end_date']}"
        f" | 결제 관측창 {m['paid_window_days']}일 (설치일 포함)"
        f" | 선언 관측 종료일 {m['observed_through']}",
        "서로 중복 없는 설치 코호트·채널, 해당 설치에 배분된 원(KRW) 정수 비용 선언만 계산.",
        "실제 출처·중복·귀속·관측 완료 검증 없음. 지표는 관측된 입력만, CAC 보장이나 집행 조언 아님.",
        "N/A는 관측 행 없음 또는 분모 0; 누락은 0으로 보충하지 않음.",
        "", f"전체: {summary(report['overall'])}", "", "채널별:",
    ]
    lines.extend(f"- {entry['channel']}: {summary(entry)}" for entry in report["by_channel"])
    lines += ["", "설치일별:"]
    lines.extend(f"- {entry['date']}: {summary(entry)}" for entry in report["by_date"])
    lines += ["", "관측된 날짜×채널:"]
    lines.extend(f"- {entry['date']} / {entry['channel']}: {summary(entry)}" for entry in report["by_cell"])
    if report["missing_cells"]:
        lines += ["", "누락 날짜×채널 (측정값 없음):"]
        lines.extend(f"- {entry['date']} / {entry['channel']}" for entry in report["missing_cells"])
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
        # Error messages are fixed (no raw input data or path); UTF-8 for portable pipes.
        sys.stderr.buffer.write(f"error: {exc}\n".encode("utf-8"))
        return 2
    try:
        sys.stdout.buffer.write((payload + "\n").encode("utf-8"))
        sys.stdout.buffer.flush()
    except (OSError, ValueError):
        discard_failed_stdout()
        print("error: unable to write report", file=sys.stderr)
        return 2
    return 1 if report["missing_cells"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
