#!/usr/bin/env python3
"""Build a synthetic or explicitly user-supplied KRW pricing sensitivity XLSX."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import stat
import sys
import unicodedata
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZipInfo, ZIP_STORED

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"
DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'

MAX_BYTES = 65_536
MAX_SCENARIOS = 100
BPS = 10_000

# Limits keep all monetary and basis-point intermediate integer arithmetic
# within Excel's ordinary exact-integer range.
LIMITS = {
    "visitors": 10_000_000,
    "conversion_bp": BPS,
    "price_krw": 1_000_000,
    "variable_cost_krw": 1_000_000,
    "fee_bp": BPS,
    "fixed_cost_krw": 10_000_000_000,
}
FIELDS = {"name", *LIMITS}


class InputError(ValueError):
    """Invalid explicit model input; no output is created."""


def _object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise InputError("duplicate JSON object key")
        value[key] = item
    return value


def _integer(token):
    if len(token.lstrip("-")) > 11:
        raise InputError("integer outside the bounded input")
    return int(token)


def _reject_number(_):
    raise InputError("use whole-number KRW and integer basis points")


def _bounded_text(value, field, limit):
    if (
        type(value) is not str or not 1 <= len(value) <= limit
        or value.strip() != value
        or any(unicodedata.category(ch) in {"Cc", "Cf", "Cs"}
               or 0xFDD0 <= ord(ch) <= 0xFDEF
               or (ord(ch) & 0xFFFF) in {0xFFFE, 0xFFFF} for ch in value)
    ):
        raise InputError(f"{field} must be nonempty bounded text without controls")
    return value


def load_input(path: Path):
    # The explicitly selected stationary directory is trusted. Do not block on
    # a FIFO or read unbounded data; this is not a race-proof filesystem sandbox.
    try:
        info = path.stat()
        if not stat.S_ISREG(info.st_mode):
            raise InputError("input must be a regular JSON file")
        if info.st_size > MAX_BYTES:
            raise InputError("input exceeds 64 KiB")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if not stat.S_ISREG(opened.st_mode):
                raise InputError("input must be a regular JSON file")
            if opened.st_size > MAX_BYTES:
                raise InputError("input exceeds 64 KiB")
            data = stream.read(MAX_BYTES + 1)
    except InputError:
        raise
    except (OSError, ValueError) as exc:
        raise InputError("cannot read input file") from exc
    if len(data) > MAX_BYTES:
        raise InputError("input exceeds 64 KiB")
    try:
        parsed = json.loads(
            data.decode("utf-8", errors="strict"),
            object_pairs_hook=_object,
            parse_int=_integer,
            parse_float=_reject_number,
            parse_constant=_reject_number,
        )
    except InputError:
        raise
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise InputError("input must be valid UTF-8 JSON") from exc
    if type(parsed) is not dict or set(parsed) != {"schema_version", "period", "scenarios"}:
        raise InputError("input must contain schema_version, period and scenarios")
    if type(parsed["schema_version"]) is not int or parsed["schema_version"] != 1:
        raise InputError("schema_version must be integer 1")
    period = _bounded_text(parsed["period"], "period", 60)
    rows = parsed["scenarios"]
    if type(rows) is not list or not 1 <= len(rows) <= MAX_SCENARIOS:
        raise InputError("scenarios must have 1..100 entries")
    names = set()
    for i, row in enumerate(rows, 1):
        if type(row) is not dict or set(row) != FIELDS:
            raise InputError(f"scenario {i}: expected exactly name and six numeric input fields")
        name = _bounded_text(row["name"], f"scenario {i} name", 60)
        if name.casefold() in names:
            raise InputError("duplicate case-insensitive scenario name")
        names.add(name.casefold())
        for field, limit in LIMITS.items():
            value = row[field]
            if type(value) is not int or not 0 <= value <= limit:
                raise InputError(f"scenario {i}: {field} must be integer 0..{limit}")
    return period, rows


@dataclass(frozen=True)
class Formula:
    expression: str
    cached: int | str


def cell(ref, value, style=0):
    tag = f'<c r="{ref}" s="{style}"'
    if isinstance(value, Formula):
        # OOXML formulas with a string cache use t="str", not inlineStr.
        if isinstance(value.cached, str):
            tag += ' t="str"'
        return tag + f'><f>{escape(value.expression)}</f><v>{escape(str(value.cached))}</v></c>'
    if isinstance(value, str):
        # Labels from JSON always remain literal strings, even if beginning "=".
        return tag + f' t="inlineStr"><is><t xml:space="preserve">{escape(value)}</t></is></c>'
    return tag + f'><v>{value}</v></c>'


def row(index, values):
    return f'<row r="{index}" ht="34" customHeight="1">' + "".join(
        cell(f"{chr(65 + col)}{index}", value, style)
        for col, (value, style) in enumerate(values)
    ) + "</row>"


def worksheet(rows, widths, *, frozen_column=False, validations=""):
    cols = "".join(f'<col min="{i}" max="{i}" width="{width}" customWidth="1"/>'
                   for i, width in enumerate(widths, 1))
    pane = ('<pane xSplit="1" ySplit="1" topLeftCell="B2" activePane="bottomRight" state="frozen"/>'
            '<selection pane="bottomRight" activeCell="B2" sqref="B2"/>') if frozen_column else (
            '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
            '<selection pane="bottomLeft" activeCell="A2" sqref="A2"/>')
    return (DECL + f'<worksheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0">{pane}'
            '</sheetView></sheetViews><sheetFormatPr defaultRowHeight="17"/>'
            f'<cols>{cols}</cols><sheetData>{"".join(rows)}</sheetData>{validations}</worksheet>')


# Style IDs: normal, header, input number, input label, numeric result, formula
# text result, emphasized numeric profit/break-even.
def style_sheet():
    return DECL + f'''<styleSheet xmlns="{MAIN}">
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
<cellXfs count="7">
<xf xfId="0" numFmtId="0" fontId="0" fillId="0" borderId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
<xf xfId="0" numFmtId="0" fontId="1" fillId="2" borderId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
<xf xfId="0" numFmtId="3" fontId="2" fillId="3" borderId="0" applyNumberFormat="1" applyFont="1" applyFill="1"/>
<xf xfId="0" numFmtId="0" fontId="2" fillId="3" borderId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
<xf xfId="0" numFmtId="3" fontId="0" fillId="0" borderId="0" applyNumberFormat="1"/>
<xf xfId="0" numFmtId="0" fontId="0" fillId="0" borderId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
<xf xfId="0" numFmtId="3" fontId="3" fillId="4" borderId="0" applyNumberFormat="1" applyFont="1" applyFill="1"/>
</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'''


def relationships(items):
    return DECL + f'<Relationships xmlns="{RELS}">' + "".join(
        f'<Relationship Id="{rid}" Type="{OFFICE}/{kind}" Target="{target}"/>'
        for rid, kind, target in items
    ) + '</Relationships>'


def _guide(period):
    lines = [
        ("Item / 항목", "Model assumption / 가정"),
        ("Purpose", "Pricing sensitivity model, not actual store proceeds or financial advice."),
        ("Period / 기간", period),
        ("Currency / 통화", "KRW whole won, model prices and costs exclude tax. No tax calculation."),
        ("Visitors", "Potential customers in the same stated period; not observed traffic unless independently verified."),
        ("Conversion / fee basis points", "100 bp = 1%; 150 bp = 1.5%. Inputs are whole numbers from 0 to 10,000 bp."),
        ("Paid units", "Floor(visitors x conversion bp / 10,000), assumed one payment per converted visitor."),
        ("Modeled service fee", "Explicit input per scenario; no rate is supplied from a platform or claimed current."),
        ("Fee rounding", "Round price x fee bp per paid unit to nearest whole KRW (half-up), then multiply by paid units."),
        ("Variable cost", "Each paid unit incurs its entered cost, separate from the modeled fee."),
        ("Period fixed cost", "One fixed cost for this period, not counted in unit expenses."),
        ("Gross / net", "Gross = units x tax-excluded price. Net = gross minus modeled fee, before other costs."),
        ("Contribution / profit", "Contribution = net minus variable expenses. Scenario profit = contribution minus fixed cost."),
        ("Break-even", "Smallest whole paid-unit count covering fixed costs with positive contribution per unit."),
        ("Zero / negative margin", "No break-even when fixed cost > 0. With no fixed cost, 0 units break even; positive sales may still lose money."),
        ("Required visitors", "Ceiling(break-even units x 10,000 / conversion bp). N/A if impossible or conversion is 0 with positive needed units."),
        ("Input limits", "Visitors <= 10 million; unit price/cost <= 1 million KRW; fixed cost <= 10 billion KRW."),
        ("Editing", "Regenerate from validated JSON to add, remove or reorder rows. For current rows, edit valid whole-number inputs; recalc in a spreadsheet app."),
        ("Validation", "Cached outputs calculated for the supplied JSON. Compare after edits; test real recalculation in your spreadsheet application."),
        ("Privacy / action", "Use data you are authorized to process. The workbook is offline and does not change store prices, payout settings or taxes."),
    ]
    return worksheet([row(i, [(a, int(i == 1)), (b, int(i == 1))])
                      for i, (a, b) in enumerate(lines, 1)], (31, 118))


def _inputs(scenarios):
    headers = ("Scenario", "Visitors / period", "Conversion (bp)", "Price (KRW)",
               "Var. cost/unit (KRW)", "Fee (bp)", "Fixed cost (KRW)")
    rows = [row(1, [(name, 1) for name in headers])]
    for i, s in enumerate(scenarios, 2):
        values = [(s["name"], 3)] + [(s[key], 2) for key in (
            "visitors", "conversion_bp", "price_krw", "variable_cost_krw", "fee_bp", "fixed_cost_krw"
        )]
        rows.append(row(i, values))
    last = len(scenarios) + 1
    rules = [
        f'<dataValidation type="whole" operator="between" allowBlank="0" showErrorMessage="1"'
        f' errorTitle="Outside model range" error="Enter a whole number between 0 and {limit}." sqref="{col}2:{col}{last}">'
        f'<formula1>0</formula1><formula2>{limit}</formula2></dataValidation>'
        for col, limit in zip("BCDEFG", LIMITS.values())
    ]
    rules.append(
        f'<dataValidation type="textLength" operator="between" allowBlank="0" showErrorMessage="1"'
        f' errorTitle="Scenario label" error="Enter 1 to 60 characters." sqref="A2:A{last}">'
        '<formula1>1</formula1><formula2>60</formula2></dataValidation>'
    )
    valid = f'<dataValidations count="{len(rules)}">{"".join(rules)}</dataValidations>'
    return worksheet(rows, (38, 21, 20, 20, 25, 17, 24),
                     frozen_column=True, validations=valid)


def scenario_results(s):
    paid = s["visitors"] * s["conversion_bp"] // BPS
    fee_unit = (s["price_krw"] * s["fee_bp"] + BPS // 2) // BPS
    gross = paid * s["price_krw"]
    fees = paid * fee_unit
    variable = paid * s["variable_cost_krw"]
    net = gross - fees
    margin = s["price_krw"] - fee_unit - s["variable_cost_krw"]
    contribution = net - variable
    fixed = s["fixed_cost_krw"]
    profit = contribution - fixed
    required_units = (fixed + margin - 1) // margin if margin > 0 else (0 if fixed == 0 else "N/A")
    conv = s["conversion_bp"]
    if type(required_units) is int:
        required_visitors = 0 if required_units == 0 else (
            (required_units * BPS + conv - 1) // conv if conv > 0 else "N/A"
        )
    else:
        required_visitors = "N/A"
    revenue_state = "ZERO_REVENUE" if gross == 0 else "REVENUE"
    margin_state = "ZERO_MARGIN" if margin == 0 else (
        "NEGATIVE_MARGIN" if margin < 0 else "POSITIVE_MARGIN"
    )
    if margin <= 0:
        status = "ZERO_FIXED_COST_NO_POSITIVE_MARGIN" if fixed == 0 else "NO_BREAK_EVEN"
    elif conv == 0:
        status = "ZERO_FIXED_COST" if required_units == 0 else "NO_CONVERSION"
    else:
        status = "AT_OR_ABOVE_BREAK_EVEN" if paid >= required_units else "BELOW_BREAK_EVEN"
    return (s["name"], paid, gross, fee_unit, fees, variable, net, margin, contribution,
            profit, required_units, required_visitors, revenue_state, margin_state, status)


def _results(scenarios):
    headers = (
        "Scenario", "Paid units", "Gross KRW", "Fee/unit KRW", "Total fee KRW", "Total var. KRW",
        "Net sales KRW", "Contribution/unit KRW", "Contribution KRW", "Profit KRW",
        "Break-even units", "Break-even visitors", "Gross revenue state", "Unit margin state", "Break-even status",
    )
    rows = [row(1, [(name, 1) for name in headers])]
    for i, s in enumerate(scenarios, 2):
        exp = (
            f"Inputs!A{i}",
            f"QUOTIENT(Inputs!B{i}*Inputs!C{i},10000)",
            f"B{i}*Inputs!D{i}",
            f"QUOTIENT(Inputs!D{i}*Inputs!F{i}+5000,10000)",
            f"B{i}*D{i}",
            f"B{i}*Inputs!E{i}",
            f"C{i}-E{i}",
            f"Inputs!D{i}-D{i}-Inputs!E{i}",
            f"G{i}-F{i}",
            f"I{i}-Inputs!G{i}",
            f'IF(H{i}>0,QUOTIENT(Inputs!G{i}+H{i}-1,H{i}),IF(Inputs!G{i}=0,0,"N/A"))',
            f'IF(ISNUMBER(K{i}),IF(K{i}=0,0,IF(Inputs!C{i}=0,"N/A",QUOTIENT(K{i}*10000+Inputs!C{i}-1,Inputs!C{i}))),"N/A")',
            f'IF(C{i}=0,"ZERO_REVENUE","REVENUE")',
            f'IF(H{i}=0,"ZERO_MARGIN",IF(H{i}<0,"NEGATIVE_MARGIN","POSITIVE_MARGIN"))',
            f'IF(H{i}<=0,IF(Inputs!G{i}=0,"ZERO_FIXED_COST_NO_POSITIVE_MARGIN","NO_BREAK_EVEN"),'
            f'IF(Inputs!C{i}=0,IF(K{i}=0,"ZERO_FIXED_COST","NO_CONVERSION"),'
            f'IF(B{i}>=K{i},"AT_OR_ABOVE_BREAK_EVEN","BELOW_BREAK_EVEN")))',
        )
        cached = scenario_results(s)
        data = [(Formula(e, v), 5 if col in (0, 12, 13, 14) else (6 if col in (9, 10, 11) else 4))
                for col, (e, v) in enumerate(zip(exp, cached))]
        rows.append(row(i, data))
    return worksheet(rows, (38, 16, 19, 19, 20, 20, 21, 27, 23, 21, 22, 24, 27, 25, 48),
                     frozen_column=True)


def make_workbook(period, scenarios):
    paths = [
        ("/xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"),
        ("/xl/styles.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"),
        *[(f"/xl/worksheets/sheet{i}.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml")
          for i in range(1, 4)],
    ]
    content_types = (DECL + f'<Types xmlns="{TYPES}">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="xml" ContentType="application/xml"/>'
                     + "".join(f'<Override PartName="{path}" ContentType="{kind}"/>' for path, kind in paths)
                     + '</Types>')
    workbook = (DECL + f'<workbook xmlns="{MAIN}" xmlns:r="{OFFICE}"><bookViews><workbookView/></bookViews><sheets>'
                + "".join(f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>'
                          for i, name in enumerate(("Guide", "Inputs", "Results"), 1))
                + '</sheets><calcPr calcMode="auto" fullCalcOnLoad="1" forceFullCalc="1"/></workbook>')
    files = {
        "[Content_Types].xml": content_types,
        "_rels/.rels": relationships([("rId1", "officeDocument", "xl/workbook.xml")]),
        "xl/workbook.xml": workbook,
        "xl/_rels/workbook.xml.rels": relationships(
            [(f"rId{i}", "worksheet", f"worksheets/sheet{i}.xml") for i in range(1, 4)]
            + [("rId4", "styles", "styles.xml")]
        ),
        "xl/styles.xml": style_sheet(),
        "xl/worksheets/sheet1.xml": _guide(period),
        "xl/worksheets/sheet2.xml": _inputs(scenarios),
        "xl/worksheets/sheet3.xml": _results(scenarios),
    }
    output = io.BytesIO()
    with ZipFile(output, "w", compression=ZIP_STORED) as archive:
        for path, contents in sorted(files.items()):
            info = ZipInfo(path, date_time=(2000, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = ZIP_STORED
            archive.writestr(info, contents.encode("utf-8"))
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="explicit scenario JSON file")
    parser.add_argument("--output", required=True, type=Path, help="new .xlsx output file")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".xlsx":
        parser.error("output must end in .xlsx")
    try:
        period, scenarios = load_input(args.input)
        data = make_workbook(period, scenarios)
        with args.output.open("xb") as stream:
            stream.write(data)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: cannot create a new workbook ({type(exc).__name__})", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
