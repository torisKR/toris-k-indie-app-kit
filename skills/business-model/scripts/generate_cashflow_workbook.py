#!/usr/bin/env python3
"""Generate a transparent 12-month KRW cash-balance planning workbook (offline)."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from xml.sax.saxutils import escape
from zipfile import ZIP_STORED, ZipFile, ZipInfo

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
MAX_BYTES = 65_536
MAX_WON = 1_000_000_000_000
MONTH_FIELDS = (
    "net_platform_receipts_krw", "other_cash_receipts_krw",
    "operating_cash_paid_krw", "separately_paid_tax_fee_krw",
)
NO_BREACH = "NONE_IN_12_MONTHS"


class InputError(ValueError):
    """Invalid model input; no workbook is published."""


def reject_duplicates(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise InputError("duplicate JSON object key")
        value[key] = item
    return value


def bounded_int(token):
    if len(token.lstrip("-")) > 13:
        raise InputError("integer outside bounded input")
    return int(token)


def reject_number(_value):
    raise InputError("amounts must use whole KRW integers")


def regular_file(st):
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return stat.S_ISREG(st.st_mode) and not (getattr(st, "st_file_attributes", 0) & reparse)


def read_input(path):
    # Explicit trusted stationary directory. No link/reparse final input.
    # This is not a filesystem sandbox against concurrent directory changes.
    try:
        original = path.lstat()
        if not regular_file(original):
            raise InputError("input must be an actual regular JSON file")
        if original.st_size > MAX_BYTES:
            raise InputError("input exceeds 64 KiB")
        flags = (os.O_RDONLY | getattr(os, "O_BINARY", 0)
                 | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(os.open(path, flags), "rb") as stream:
            opened = os.fstat(stream.fileno())
            if not regular_file(opened) or (opened.st_dev, opened.st_ino) != (original.st_dev, original.st_ino):
                raise InputError("input changed or is not a regular file")
            raw = stream.read(MAX_BYTES + 1)
    except (OSError, ValueError) as exc:
        if isinstance(exc, InputError):
            raise
        raise InputError("cannot read input") from None
    if len(raw) > MAX_BYTES:
        raise InputError("input exceeds 64 KiB")
    try:
        value = json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=reject_duplicates,
                           parse_int=bounded_int, parse_float=reject_number,
                           parse_constant=reject_number)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise InputError("input must be valid UTF-8 JSON") from None
    return validate(value)


def exact_fields(value, fields, label):
    if type(value) is not dict or set(value) != set(fields):
        raise InputError(f"{label}: expected exactly {', '.join(sorted(fields))}")


def amount(value, label, low=0):
    if type(value) is not int or not low <= value <= MAX_WON:
        raise InputError(f"{label} must be integer {low}..{MAX_WON}")


def month_labels(start):
    if type(start) is not str or not re.fullmatch(r"[0-9]{4}-(?:0[1-9]|1[0-2])", start):
        raise InputError("start_month must use YYYY-MM")
    year, month = map(int, start.split("-"))
    if not 1900 <= year <= 9999 or (year == 9999 and month != 1):
        raise InputError("all twelve months must be within 1900..9999")
    return [f"{year + (month - 1 + i) // 12:04d}-{(month - 1 + i) % 12 + 1:02d}"
            for i in range(12)]


def validate(value):
    exact_fields(value, ("schema_version", "start_month", "starting_cash_krw", "reserve_floor_krw", "months"), "input")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise InputError("schema_version must be integer 1")
    months = month_labels(value["start_month"])
    amount(value["starting_cash_krw"], "starting_cash_krw", -MAX_WON)
    amount(value["reserve_floor_krw"], "reserve_floor_krw")
    if type(value["months"]) is not list or len(value["months"]) != 12:
        raise InputError("months must contain exactly 12 consecutive entries")
    for i, (label, entry) in enumerate(zip(months, value["months"]), 1):
        exact_fields(entry, ("month", *MONTH_FIELDS), f"month row {i}")
        if entry["month"] != label:
            raise InputError(f"month row {i} must match its consecutive calendar month")
        for key in MONTH_FIELDS:
            amount(entry[key], f"month row {i}.{key}")
    return value


def model(value):
    """The fixed workbook formula inputs and caches; not realized cash results."""
    opening = value["starting_cash_krw"]
    reserve = value["reserve_floor_krw"]
    months = []
    for entry in value["months"]:
        receipts = entry[MONTH_FIELDS[0]] + entry[MONTH_FIELDS[1]]
        payments = entry[MONTH_FIELDS[2]] + entry[MONTH_FIELDS[3]]
        net = receipts - payments
        closing = opening + net
        gap = closing - reserve
        months.append((entry["month"], opening, receipts, payments, net, closing, gap,
                       "NEGATIVE" if closing < 0 else "NON_NEGATIVE",
                       "BELOW_FLOOR" if gap < 0 else "AT_OR_ABOVE_FLOOR"))
        opening = closing
    return months


@dataclass(frozen=True)
class Formula:
    expression: str
    cache: int | str


# Small deterministic OOXML parts follow the existing pricing workbook's
# conventions. Kept private to this generator; no changes to existing exporters.
def cell(ref, value, style=0):
    tag = f'<c r="{ref}" s="{style}"'
    if isinstance(value, Formula):
        if isinstance(value.cache, str):
            tag += ' t="str"'
        return tag + f'><f>{escape(value.expression)}</f><v>{escape(str(value.cache))}</v></c>'
    if isinstance(value, str):
        return tag + f' t="inlineStr"><is><t xml:space="preserve">{escape(value)}</t></is></c>'
    return tag + f'><v>{value}</v></c>'


def row(index, values, height=26):
    return f'<row r="{index}" ht="{height}" customHeight="1">' + "".join(
        cell(f"{chr(65 + col)}{index}", value, style)
        for col, (value, style) in enumerate(values)
    ) + "</row>"


def sheet(rows, widths, *, freeze_rows=1, freeze_first=False, validations=""):
    cols = "".join(f'<col min="{i}" max="{i}" width="{width}" customWidth="1"/>'
                   for i, width in enumerate(widths, 1))
    if freeze_first:
        split = f'xSplit="1" ySplit="{freeze_rows}" topLeftCell="B{freeze_rows + 1}" activePane="bottomRight"'
        selected = f'<selection pane="bottomRight" activeCell="B{freeze_rows + 1}" sqref="B{freeze_rows + 1}"/>'
    else:
        split = f'ySplit="{freeze_rows}" topLeftCell="A{freeze_rows + 1}" activePane="bottomLeft"'
        selected = f'<selection pane="bottomLeft" activeCell="A{freeze_rows + 1}" sqref="A{freeze_rows + 1}"/>'
    return (XML + f'<worksheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0">'
            f'<pane {split} state="frozen"/>{selected}</sheetView></sheetViews>'
            f'<sheetFormatPr defaultRowHeight="17"/><cols>{cols}</cols><sheetData>{"".join(rows)}</sheetData>'
            f'{validations}</worksheet>')


def styles():
    return XML + f'''<styleSheet xmlns="{MAIN}">
<fonts count="4"><font><sz val="11"/><name val="Calibri"/></font>
<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
<font><sz val="11"/><color rgb="FF164E83"/><name val="Calibri"/></font>
<font><b/><sz val="11"/><color rgb="FF243B53"/><name val="Calibri"/></font></fonts>
<fills count="5"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FF243B53"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFE6F1FB"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFE7EDF4"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="6">
<xf xfId="0" numFmtId="0" fontId="0" fillId="0" borderId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
<xf xfId="0" numFmtId="0" fontId="1" fillId="2" borderId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
<xf xfId="0" numFmtId="3" fontId="2" fillId="3" borderId="0" applyNumberFormat="1" applyFont="1" applyFill="1"/>
<xf xfId="0" numFmtId="3" fontId="0" fillId="0" borderId="0" applyNumberFormat="1"/>
<xf xfId="0" numFmtId="3" fontId="3" fillId="4" borderId="0" applyNumberFormat="1" applyFont="1" applyFill="1"/>
<xf xfId="0" numFmtId="0" fontId="3" fillId="4" borderId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'''


def guide():
    items = [
        ("12개월 유동성 계획", "가정에 따른 월말 현금잔액 모델 / Month-end scenario only"),
        ("목적", "월별 입금 및 출금 시점과 잔액 변화를 비교합니다. 회계 손익, 실제 거래, 신고자료, 금융·세무 조언이 아닙니다."),
        ("Inputs", "파란 숫자 셀만 유효한 원 단위 정수로 편집하거나 JSON을 수정하여 새 파일을 생성하세요. 월 번호/수식은 수정하지 마세요."),
        ("시작 잔액", "첫 달 초의 사용 가능한 현금 가정. 음수도 표현할 수 있으며, 별도 사용 제한 자금이나 미사용 대출 한도는 포함하지 않습니다."),
        ("최소 잔액 기준", "사용자가 비교 목적으로 직접 정한 0 이상의 금액. 적정 자금 수준이나 추천값을 이 도구가 정하지 않습니다."),
        ("플랫폼 실제 입금 가정", "판매월이 아니라 입금 예정월에 실제 받는다고 가정한 순액을 입력. 이미 차감된 수수료·환불·세금을 별도 출금에 중복 입력하지 않습니다."),
        ("기타 현금 입금", "같은 달에 받은 것으로 가정하는 기타 입금액. 투자·차입 등은 별도로 그 성격과 상환 조건을 기록하세요."),
        ("운영 현금 출금", "해당 달에 실제 지급할 서버, AI, 외주, 기타 운영비 등을 입력합니다. 아직 지급하지 않은 비용은 해당 지급월에 입력합니다."),
        ("별도 지급 세금/수수료", "입금 순액에 반영되지 않고 해당 달 따로 지급할 금액만 입력합니다. 세율·수수료율, VAT 포함/제외 및 법적 의무를 계산하지 않습니다."),
        ("CashFlow", "기초 + 입금 - 출금 = 월말 잔액. 기준 차이는 월말 잔액 - 사용자가 정한 기준. 음수와 기준 미달은 구분합니다."),
        ("판정", "월말 잔액 < 0이면 NEGATIVE; 기준보다 작으면 BELOW_FLOOR. 0원이나 기준과 동일한 금액은 각각 해당 미달이 아닙니다."),
        ("Summary", "첫 미달 월은 12개 월말 관측에서 처음 나타난 월입니다. NONE_IN_12_MONTHS는 이 시나리오의 관측 범위에서 없음이라는 뜻."),
        ("주의", "월중 지급 순서, 일별 부족, 다음 12개월 이후, 불확실한 지급, 실제 세금 및 자금 조달 가능성은 검증하지 않습니다. 실제 runway 보장이 아닙니다."),
        ("비공개 데이터", "합성 값 또는 권한 있는 집계값만 사용하세요. 이 생성기는 계정, 네트워크, 결제, 신고, 외부 파일 연결을 사용하지 않습니다."),
    ]
    return sheet([row(i, [(a, int(i == 1)), (b, int(i == 1))], 48 if i > 1 else 38)
                  for i, (a, b) in enumerate(items, 1)], (29, 120))


def inputs(value):
    rows = [
        row(1, [("가정 입력 / KRW 정수", 1), ("파란 숫자만 편집", 1)], 36),
        row(2, [("시작 현금 잔액", 0), (value["starting_cash_krw"], 2)]),
        row(3, [("사용자 최소 잔액 기준", 0), (value["reserve_floor_krw"], 2)]),
        row(4, [("월별 입금·출금 시점 기준 / 12개월", 0)]),
        row(5, [(h, 1) for h in ("월", "플랫폼 순입금 (원)", "기타 현금입금 (원)",
                                 "운영 현금출금 (원)", "별도 세금·수수료 출금 (원)")], 44),
    ]
    for i, entry in enumerate(value["months"], 6):
        rows.append(row(i, [(entry["month"], 0)] + [(entry[key], 2) for key in MONTH_FIELDS]))
    rules = []
    for target, low in (("B2", -MAX_WON), ("B3", 0), ("B6:E17", 0)):
        rules.append(
            f'<dataValidation type="whole" operator="between" allowBlank="0" showErrorMessage="1"'
            f' errorTitle="Outside model range" error="Enter a whole number in the stated range." sqref="{target}">'
            f'<formula1>{low}</formula1><formula2>{MAX_WON}</formula2></dataValidation>'
        )
    valid = f'<dataValidations count="{len(rules)}">{"".join(rules)}</dataValidations>'
    return sheet(rows, (39, 26, 26, 28, 31), freeze_rows=5, freeze_first=True, validations=valid)


def cashflow(months):
    headers = ("월", "기초 잔액 (원)", "현금 입금 (원)", "현금 출금 (원)", "순현금 (원)",
               "월말 잔액 (원)", "기준 차이 (원)", "음수 여부", "기준 미달 여부")
    rows = [row(1, [(h, 1) for h in headers], 42)]
    for i, cached in enumerate(months, 2):
        j = i + 4
        formulas = (f"Inputs!A{j}", "Inputs!B2" if i == 2 else f"F{i-1}",
                    f"SUM(Inputs!B{j}:C{j})", f"SUM(Inputs!D{j}:E{j})",
                    f"C{i}-D{i}", f"B{i}+E{i}", f"F{i}-Inputs!B3",
                    f'IF(F{i}<0,"NEGATIVE","NON_NEGATIVE")',
                    f'IF(G{i}<0,"BELOW_FLOOR","AT_OR_ABOVE_FLOOR")')
        rows.append(row(i, [(Formula(f, v), 4 if col in (5, 6) else (0 if col in (0, 7, 8) else 3))
                            for col, (f, v) in enumerate(zip(formulas, cached))], 34))
    return sheet(rows, (15, 22, 22, 22, 22, 24, 24, 24, 29), freeze_first=True)


def summary(value, months):
    receipts = sum(m[2] for m in months)
    payments = sum(m[3] for m in months)
    negative = [m[0] for m in months if m[5] < 0]
    below = [m[0] for m in months if m[6] < 0]

    def first(column, flag):
        return (f'IF(COUNTIF(CashFlow!{column}2:{column}13,"{flag}")=0,"{NO_BREACH}",'
                f'INDEX(CashFlow!A2:A13,MATCH("{flag}",CashFlow!{column}2:{column}13,0)))')

    items = [
        ("시작 현금 잔액 (원)", "Inputs!B2", value["starting_cash_krw"]),
        ("사용자 최소 잔액 기준 (원)", "Inputs!B3", value["reserve_floor_krw"]),
        ("12개월 총 입금 (원)", "SUM(CashFlow!C2:C13)", receipts),
        ("12개월 총 출금 (원)", "SUM(CashFlow!D2:D13)", payments),
        ("12개월 순현금 (원)", "B4-B5", receipts - payments),
        ("마지막 월말 잔액 (원)", "CashFlow!F13", months[-1][5]),
        ("최소 월말 잔액 (원)", "MIN(CashFlow!F2:F13)", min(m[5] for m in months)),
        ("첫 음수 월말", first("H", "NEGATIVE"), negative[0] if negative else NO_BREACH),
        ("첫 기준 미달 월말", first("I", "BELOW_FLOOR"), below[0] if below else NO_BREACH),
        ("음수 월말 개수", 'COUNTIF(CashFlow!H2:H13,"NEGATIVE")', len(negative)),
        ("기준 미달 월말 개수", 'COUNTIF(CashFlow!I2:I13,"BELOW_FLOOR")', len(below)),
    ]
    rows = [row(1, [("12개월 월말 시나리오", 1), ("KRW / 관측 범위만", 1)], 44)]
    rows.extend(row(i, [(label, 0), (Formula(expr, cache), 5 if isinstance(cache, str) else 4)])
                for i, (label, expr, cache) in enumerate(items, 2))
    rows += [
        row(14, [("해석", 1), ("실적·재무 자문·현금 소진 시점 보장이 아닙니다.", 1)], 42),
        row(15, [("NONE_IN_12_MONTHS", 0), ("이 시나리오의 12개 월말에서 해당 미달 없음", 0)], 44),
        row(16, [("범위 제한", 0), ("월중 부족 및 기간 이후는 알 수 없음. 시작 잔액은 월말 개수에 포함하지 않음.", 0)], 52),
        row(17, [("다음 단계", 0), ("Guide에서 포함 범위를 확인하고 Inputs를 편집하여 실제 입·출금 시점을 별도 확인.", 0)], 52),
    ]
    return sheet(rows, (38, 67))


def relationships(items):
    return XML + f'<Relationships xmlns="{RELS}">' + "".join(
        f'<Relationship Id="{rid}" Type="{OFFICE}/{kind}" Target="{target}"/>'
        for rid, kind, target in items
    ) + "</Relationships>"


def make_workbook(value):
    months = model(value)
    names = ("Summary", "Guide", "Inputs", "CashFlow")
    paths = [
        ("/xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"),
        ("/xl/styles.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"),
        *[(f"/xl/worksheets/sheet{i}.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml")
          for i in range(1, 5)],
    ]
    types = (XML + f'<Types xmlns="{TYPES}">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             + "".join(f'<Override PartName="{path}" ContentType="{kind}"/>' for path, kind in paths)
             + "</Types>")
    book = (XML + f'<workbook xmlns="{MAIN}" xmlns:r="{OFFICE}"><bookViews><workbookView/></bookViews><sheets>'
            + "".join(f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>' for i, name in enumerate(names, 1))
            + '</sheets><calcPr calcMode="auto" fullCalcOnLoad="1" forceFullCalc="1"/></workbook>')
    files = {
        "[Content_Types].xml": types,
        "_rels/.rels": relationships([("rId1", "officeDocument", "xl/workbook.xml")]),
        "xl/workbook.xml": book,
        "xl/_rels/workbook.xml.rels": relationships(
            [(f"rId{i}", "worksheet", f"worksheets/sheet{i}.xml") for i in range(1, 5)]
            + [("rId5", "styles", "styles.xml")]),
        "xl/styles.xml": styles(),
        "xl/worksheets/sheet1.xml": summary(value, months),
        "xl/worksheets/sheet2.xml": guide(),
        "xl/worksheets/sheet3.xml": inputs(value),
        "xl/worksheets/sheet4.xml": cashflow(months),
    }
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_STORED) as archive:
        for path, contents in sorted(files.items()):
            info = ZipInfo(path, date_time=(2000, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = ZIP_STORED
            archive.writestr(info, contents.encode("utf-8"))
    return buffer.getvalue()


def publish_new(path, data):
    """Stage a full file in the same trusted directory; publish without replacement.

    Hard link creation is atomic and refuses an existing destination. On a
    filesystem without hard links we refuse, rather than overwrite or expose
    a partially written destination. Only our temporary filename is removed.
    """
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".cashflow-", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            if stream.write(data) != len(data):
                raise OSError("incomplete staged workbook write")
            stream.flush()
        os.link(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--input", required=True, type=Path, action="append", help="explicit model JSON file")
    parser.add_argument("--output", required=True, type=Path, action="append", help="new .xlsx file in a trusted existing directory")
    args = parser.parse_args()
    if len(args.input) != 1 or len(args.output) != 1:
        parser.error("provide --input and --output exactly once")
    source, destination = args.input[0], args.output[0]
    if destination.suffix.lower() != ".xlsx":
        parser.error("output must end in .xlsx")
    try:
        value = read_input(source)
        publish_new(destination, make_workbook(value))
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"error: cannot create a new workbook ({type(exc).__name__})", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
