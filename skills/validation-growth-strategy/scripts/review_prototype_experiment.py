#!/usr/bin/env python3
"""Review declared prototype-task observations against declared criteria."""
import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import stat
import sys

MAX_BYTES = 64 * 1024
MAX_COUNT = 1_000_000_000
SLUG = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", re.ASCII)
EXPERIMENT_ID = re.compile(r"experiment-[0-9]{1,6}", re.ASCII)
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
GROUPS = ("baseline", "candidate")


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


def count(value, label):
    if type(value) is not int or not 0 <= value <= MAX_COUNT:
        raise InputError(f"{label}: expected integer 0 through {MAX_COUNT}")
    return value


def bounded(value, minimum, maximum, label):
    if type(value) is not int or not minimum <= value <= maximum:
        raise InputError(f"{label}: expected integer {minimum} through {maximum}")
    return value


def validate(value):
    exact(value, ("schema_version", "experiment", "window", "plan", "observations"), "input")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise InputError("schema_version: expected integer 1")
    exp = value["experiment"]
    exact(exp, ("id", "app", "target"), "experiment")
    if type(exp["id"]) is not str or not EXPERIMENT_ID.fullmatch(exp["id"]):
        raise InputError("experiment.id: expected anonymous local experiment-number token")
    if type(exp["app"]) is not str or len(exp["app"]) > 63 or not SLUG.fullmatch(exp["app"]):
        raise InputError("experiment.app: expected local lowercase ASCII slug")
    if type(exp["target"]) is not str or exp["target"] not in ("android", "ios"):
        raise InputError("experiment.target: expected android or ios")
    window = value["window"]
    exact(window, ("timezone", "start_date", "end_date", "observed_as_of"), "window")
    if type(window["timezone"]) is not str or window["timezone"] != "Asia/Seoul":
        raise InputError("window.timezone: expected Asia/Seoul")
    start, end = day(window["start_date"], "window.start_date"), day(window["end_date"], "window.end_date")
    as_of = day(window["observed_as_of"], "window.observed_as_of")
    if not 1 <= (end - start).days + 1 <= 31:
        raise InputError("window: expected 1 through 31 inclusive dates")
    if as_of < end:
        raise InputError("window.observed_as_of: must be on or after end_date")
    plan = value["plan"]
    exact(plan, ("recorded_date", "min_attempts_each", "min_candidate_completion_bp",
                 "min_completion_delta_bp", "max_candidate_error_bp"), "plan")
    if day(plan["recorded_date"], "plan.recorded_date") >= start:
        raise InputError("plan.recorded_date: must precede start_date")
    bounded(plan["min_attempts_each"], 1, MAX_COUNT, "plan.min_attempts_each")
    for key in ("min_candidate_completion_bp", "min_completion_delta_bp", "max_candidate_error_bp"):
        bounded(plan[key], 0, 10000, f"plan.{key}")
    observed = value["observations"]
    exact(observed, GROUPS, "observations")
    groups = {}
    for group in GROUPS:
        row = observed[group]
        if row is None:
            groups[group] = None
            continue
        exact(row, ("attempts", "completed_attempts", "error_signal_attempts"), "group")
        attempts = count(row["attempts"], "group.attempts")
        completed = count(row["completed_attempts"], "group.completed_attempts")
        errors = count(row["error_signal_attempts"], "group.error_signal_attempts")
        if completed > attempts or errors > attempts:
            raise InputError("group: completed_attempts and error_signal_attempts must each not exceed attempts")
        groups[group] = {"attempts": attempts, "completed_attempts": completed, "error_signal_attempts": errors}
    return ({key: exp[key] for key in ("id", "app", "target")},
            {key: window[key] for key in ("timezone", "start_date", "end_date", "observed_as_of")},
            {key: plan[key] for key in ("recorded_date", "min_attempts_each", "min_candidate_completion_bp",
                                       "min_completion_delta_bp", "max_candidate_error_bp")}, groups)


def display_percent(numerator, denominator):
    # Nearest 0.01 percentage point, half away from zero. Avoid "-0.00".
    units, remainder = divmod(abs(numerator) * 10000, denominator)
    units += 2 * remainder >= denominator
    sign = "-" if numerator < 0 and units else ""
    return f"{sign}{units // 100}.{units % 100:02d}"


def ratio(numerator, denominator, display_key):
    if not denominator:
        return None
    # Decimal strings preserve exact products beyond JavaScript's safe integer range.
    return {"numerator": str(numerator), "denominator": str(denominator),
            display_key: display_percent(numerator, denominator)}


def build_report(value):
    experiment, window, plan, observations = validate(value)
    group_rows = {}
    for group in GROUPS:
        row = observations[group]
        if row is None:
            state, completion, error = "missing", None, None
        else:
            attempts = row["attempts"]
            state = ("zero_attempts" if not attempts else
                     "below_minimum" if attempts < plan["min_attempts_each"] else "meets_minimum")
            completion = ratio(row["completed_attempts"], attempts, "display_percent")
            error = ratio(row["error_signal_attempts"], attempts, "display_percent")
        group_rows[group] = {"counts": row, "observation_status": state,
                             "completion_rate": completion, "error_signal_rate": error}
    old, new = observations["baseline"], observations["candidate"]
    if old is not None and new is not None:
        den = old["attempts"] * new["attempts"]
        num = new["completed_attempts"] * old["attempts"] - old["completed_attempts"] * new["attempts"]
        delta = ratio(num, den, "display_percentage_points")
    else:
        delta = None
    sufficient = all(group_rows[group]["observation_status"] == "meets_minimum" for group in GROUPS)
    criteria = {}
    for group in GROUPS:
        criteria[f"{group}_min_attempts"] = ("met" if group_rows[group]["observation_status"] == "meets_minimum"
                                                else "insufficient")
    if sufficient:
        # Compare exact rational quantities, never rounded displays.
        criteria["candidate_completion_min"] = ("met" if new["completed_attempts"] * 10000 >=
                                                   new["attempts"] * plan["min_candidate_completion_bp"] else "unmet")
        criteria["completion_delta_min"] = ("met" if num * 10000 >=
                                               den * plan["min_completion_delta_bp"] else "unmet")
        criteria["candidate_error_max"] = ("met" if new["error_signal_attempts"] * 10000 <=
                                              new["attempts"] * plan["max_candidate_error_bp"] else "unmet")
    else:
        for key in ("candidate_completion_min", "completion_delta_min", "candidate_error_max"):
            criteria[key] = "not_evaluated"
    status = ("insufficient_observations" if not sufficient else
              "declared_criteria_met" if all(result == "met" for result in criteria.values()) else
              "declared_criteria_unmet")
    return {
        "schema_version": 1, "scope": "local_declared_prototype_task_review", "status": status,
        "data_verified": False, "experiment_design_verified": False,
        "release_approved": False, "external_actions_performed": False,
        "experiment": experiment, "window": window, "plan": plan,
        "groups": group_rows, "completion_delta": delta, "criteria": criteria,
    }


def render_text(report):
    exp, window, plan = report["experiment"], report["window"], report["plan"]
    lines = [
        f"프로토타입 과업 관측 검토: {report['status']}",
        f"{exp['app']} / {exp['target']} / {exp['id']}",
        f"Asia/Seoul {window['start_date']} ~ {window['end_date']} | 관측 기준일 선언 {window['observed_as_of']}",
        f"계획 기록일 선언 {plan['recorded_date']} | 군별 최소 시도 {plan['min_attempts_each']}",
        "제공한 시도 집계만 비교; 실제 관측·중복 제거·코호트 및 계획 시점의 진위 검증 없음.",
        "무작위 배정·통계적 유의성·인과 효과·시장 성공·출시 승인 또는 실제 실험 실행 없음.",
        "",
    ]
    for group in GROUPS:
        row = report["groups"][group]
        lines.append(f"{group}: {row['observation_status']}")
        if row["counts"] is None:
            lines.append("  미제공: 관측 숫자 없음(실제 0 아님).")
            continue
        counts = row["counts"]
        lines.append(f"  시도 {counts['attempts']} / 완료 {counts['completed_attempts']} / 오류 신호 {counts['error_signal_attempts']}")
        for key, label in (("completion_rate", "완료율"), ("error_signal_rate", "오류 신호율")):
            metric = row[key]
            display = "N/A" if metric is None else metric["display_percent"] + "%"
            lines.append(f"  {label}: {display}")
    delta = report["completion_delta"]
    display = "N/A" if delta is None else delta["display_percentage_points"] + " %p"
    lines += ["", f"후보 - 기준 완료율 차이: {display}",
              "소수 표시는 0.01 단위 반올림; 판정은 정확한 정수 교차곱.", "", "사람이 선언한 기준 비교:"]
    for key, result in report["criteria"].items():
        threshold = {"baseline_min_attempts": plan["min_attempts_each"],
                     "candidate_min_attempts": plan["min_attempts_each"],
                     "candidate_completion_min": plan["min_candidate_completion_bp"],
                     "completion_delta_min": plan["min_completion_delta_bp"],
                     "candidate_error_max": plan["max_candidate_error_bp"]}[key]
        unit = "시도" if key.endswith("_attempts") else "bp"
        lines.append(f"- {key}: {result} (기준 {threshold} {unit})")
    lines.append("군별 최소 시도 충족 전 비율 기준 미판정. 기준 충족은 실제 효과·출시 결정이 아님.")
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
    return 0 if report["status"] == "declared_criteria_met" else 1


if __name__ == "__main__":
    raise SystemExit(main())
