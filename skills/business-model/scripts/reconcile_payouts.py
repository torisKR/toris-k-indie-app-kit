#!/usr/bin/env python3
"""Compare explicitly declared local KRW payout records; no bank or store access."""
import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import stat
import sys

MAX_BYTES = 256 * 1024
MAX_STATEMENTS = 256
MAX_RECEIPTS = 1024
MAX_AMOUNT = 1_000_000_000_000
SLUG = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", re.ASCII)
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
STATES = ("no_linked_receipts", "partial_amount", "equal_amount", "excess_amount")
DUE_STATES = ("not_applicable", "not_declared", "before_declared_due", "on_declared_due", "past_declared_due")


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


def amount(value, label):
    if type(value) is not int or not 1 <= value <= MAX_AMOUNT:
        raise InputError(f"{label}: expected integer 1 through {MAX_AMOUNT}")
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


def slug(value, label, limit=63):
    if type(value) is not str or not 1 <= len(value) <= limit or not SLUG.fullmatch(value):
        raise InputError(f"{label}: expected lowercase ASCII slug (1 through {limit} characters)")
    return value


def validate(value):
    exact(value, ("schema_version", "basis", "statements", "receipts"), "input")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise InputError("schema_version: expected integer 1")
    basis = value["basis"]
    exact(basis, ("currency", "amount_unit", "timezone", "as_of_date"), "basis")
    fixed = {"currency": "KRW", "amount_unit": "whole_krw", "timezone": "Asia/Seoul"}
    for key, expected in fixed.items():
        if type(basis[key]) is not str or basis[key] != expected:
            raise InputError(f"basis.{key}: expected {expected}")
    as_of = day(basis["as_of_date"], "basis.as_of_date")
    statements = value["statements"]
    receipts = value["receipts"]
    if type(statements) is not list or len(statements) > MAX_STATEMENTS:
        raise InputError("statements: expected 0 through 256 objects")
    if type(receipts) is not list or len(receipts) > MAX_RECEIPTS:
        raise InputError("receipts: expected 0 through 1024 objects")
    by_statement = {}
    for row in statements:
        exact(row, ("id", "source", "statement_date", "expected_net_krw", "declared_due_date"),
              "statement")
        ident = slug(row["id"], "statement.id")
        if ident in by_statement:
            raise InputError("statement: duplicate local ID")
        source = slug(row["source"], "statement.source", 32)
        stated = day(row["statement_date"], "statement.statement_date")
        if stated > as_of:
            raise InputError("statement date is after the declared as-of date")
        due = (None if row["declared_due_date"] is None else
               day(row["declared_due_date"], "statement.declared_due_date"))
        by_statement[ident] = {
            "id": ident, "source": source, "statement_date": stated.isoformat(),
            "expected_net_krw": amount(row["expected_net_krw"], "statement.expected_net_krw"),
            "declared_due_date": None if due is None else due.isoformat(),
        }
    allocated = {ident: [] for ident in by_statement}
    unallocated = []
    receipt_ids = set()
    for row in receipts:
        exact(row, ("id", "statement_id", "received_date", "amount_krw"), "receipt")
        ident = slug(row["id"], "receipt.id")
        if ident in receipt_ids:
            raise InputError("receipt: duplicate local ID")
        receipt_ids.add(ident)
        target = row["statement_id"]
        if target is not None:
            target = slug(target, "receipt.statement_id")
            if target not in by_statement:
                raise InputError("receipt: unknown statement ID; use null only for an unallocated receipt")
        received = day(row["received_date"], "receipt.received_date")
        if received > as_of:
            raise InputError("receipt date is after the declared as-of date")
        record = {"id": ident, "statement_id": target, "received_date": received.isoformat(),
                  "amount_krw": amount(row["amount_krw"], "receipt.amount_krw")}
        (unallocated if target is None else allocated[target]).append(record)
    return {**fixed, "as_of_date": as_of.isoformat()}, by_statement, allocated, unallocated


def statement_report(statement, linked, as_of):
    expected = statement["expected_net_krw"]
    observed = sum(row["amount_krw"] for row in linked)
    difference = observed - expected
    shortfall = max(-difference, 0)
    excess = max(difference, 0)
    state = ("no_linked_receipts" if not linked else
             "partial_amount" if shortfall else
             "excess_amount" if excess else "equal_amount")
    due = statement["declared_due_date"]
    due_state = ("not_applicable" if not shortfall else
                 "not_declared" if due is None else
                 "before_declared_due" if as_of < due else
                 "on_declared_due" if as_of == due else "past_declared_due")
    return {
        **statement, "linked_received_krw": observed, "difference_krw": difference,
        "shortfall_krw": shortfall, "excess_krw": excess, "amount_state": state,
        "shortfall_due_state": due_state, "linked_receipt_count": len(linked),
        "linked_receipts": sorted(linked, key=lambda row: (row["received_date"], row["id"])),
    }


def totals(statements):
    keys = ("expected_net_krw", "linked_received_krw", "difference_krw", "shortfall_krw", "excess_krw")
    amounts = {key: sum(row[key] for row in statements) for key in keys}
    states = {key: sum(row["amount_state"] == key for row in statements) for key in STATES}
    dues = {key: sum(row["shortfall_due_state"] == key for row in statements) for key in DUE_STATES}
    return {
        "statement_count": len(statements),
        "linked_receipt_count": sum(row["linked_receipt_count"] for row in statements),
        "declared_amount_totals": amounts,
        "amount_state_counts": states,
        "shortfall_due_state_counts": dues,
    }


def build_report(value):
    basis, statements, linked, unallocated = validate(value)
    rows = [statement_report(statements[ident], linked[ident], basis["as_of_date"])
            for ident in sorted(statements)]
    overall = totals(rows)
    groups = [{"source": source, **totals([row for row in rows if row["source"] == source])}
              for source in sorted({row["source"] for row in rows})]
    unknown = sorted(unallocated, key=lambda row: (row["received_date"], row["id"]))
    unknown_amount = sum(row["amount_krw"] for row in unknown)
    receipt_count = overall["linked_receipt_count"] + len(unknown)
    no_records = not rows and not receipt_count
    has_difference = any(row["amount_state"] != "equal_amount" for row in rows)
    status = ("no_records" if no_records else
              "review_required" if has_difference or unknown else "declared_amounts_match")
    return {
        "schema_version": 1, "scope": "local_declared_payout_reconciliation",
        "status": status, "data_verified": False, "external_actions_performed": False,
        "basis": basis,
        "overall": {
            **overall, "receipt_count": receipt_count, "unallocated_receipt_count": len(unknown),
            "unallocated_received_krw": unknown_amount,
            "all_provided_receipts_krw": overall["declared_amount_totals"]["linked_received_krw"] + unknown_amount,
        },
        "by_source": groups,
        "statements": rows,
        "unallocated_receipts": unknown,
    }


def summary(group):
    amounts = group["declared_amount_totals"]
    return (f"명세서 {group['statement_count']}건 | 연결 입금 {group['linked_receipt_count']}건"
            f" | 기대 순액 {amounts['expected_net_krw']} | 연결 입금액 {amounts['linked_received_krw']}"
            f" | 차이 {amounts['difference_krw']} | 부족합 {amounts['shortfall_krw']}"
            f" | 초과합 {amounts['excess_krw']}")


def render_text(report):
    overall = report["overall"]
    lines = [
        f"로컬 정산 대조: {report['status']}",
        f"Asia/Seoul 날짜 기준일: {report['basis']['as_of_date']} | 모든 금액 원(KRW)",
        "사용자 선언과 선택한 입금 행만 계산; 실제 계좌·명세서 진위·완전성 검증 없음.",
        "기대액과 차이는 선언된 비교 값이며 지급 의무·연체·세금·수수료·환율·회계 판단이 아님.",
        "제공 행이 없으면 0 합계는 미관측 범위의 실제 0을 뜻하지 않음.",
        "",
        f"전체: {summary(overall)}",
        f"전체 제공 입금 {overall['receipt_count']}건 / {overall['all_provided_receipts_krw']}"
        f" | 미연결 {overall['unallocated_receipt_count']}건 / {overall['unallocated_received_krw']}",
        "부족과 초과는 명세서마다 따로 합산하며, 서로 상쇄하거나 미연결 금액을 임의 배정하지 않음.",
        "", "출처별 명시 연결 합계:",
    ]
    lines.extend(f"- {row['source']}: {summary(row)}" for row in report["by_source"])
    lines += ["", "명세서별:"]
    for row in report["statements"]:
        due = row["declared_due_date"] or "미정"
        lines.append(f"- {row['id']} / {row['source']} / {row['statement_date']} / 선언 예정일 {due}"
                     f" | 기대액 {row['expected_net_krw']} | 연결 {row['linked_received_krw']}"
                     f" | 차이 {row['difference_krw']} | 부족 {row['shortfall_krw']} | 초과 {row['excess_krw']}"
                     f" | {row['amount_state']} / {row['shortfall_due_state']}")
        for receipt in row["linked_receipts"]:
            lines.append(f"  연결 입금: {receipt['id']} / {receipt['received_date']} / {receipt['amount_krw']}")
    if report["unallocated_receipts"]:
        lines += ["", "미연결 입금 (임의 배정 없음):"]
        lines.extend(f"- {row['id']} / {row['received_date']} / {row['amount_krw']}"
                     for row in report["unallocated_receipts"])
    if report["status"] == "no_records":
        lines += ["", "제공된 비교 명세서 및 입금 행 없음. 실제 자료를 정리한 뒤 검토하세요."]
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
    return 0 if report["status"] == "declared_amounts_match" else 1


if __name__ == "__main__":
    raise SystemExit(main())
