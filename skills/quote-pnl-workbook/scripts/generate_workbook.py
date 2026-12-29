#!/usr/bin/env python3
"""Generate a deterministic synthetic KRW quote/PnL workbook, without dependencies."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import io
from pathlib import Path
import re
import sys
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZipInfo, ZIP_STORED

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"
DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'

# Cell style IDs: 0 normal, 1 heading, 2 numeric input, 3 formula,
# 4 percentage input, 5 text input, 6 emphasized formula.
@dataclass(frozen=True)
class Formula:
    expression: str
    cached: int


def cell(ref: str, value: str | int | Decimal | Formula, style: int = 0) -> str:
    opening = f'<c r="{ref}" s="{style}"'
    if isinstance(value, Formula):
        return (opening + f'><f>{escape(value.expression)}</f>'
                f'<v>{value.cached}</v></c>')
    if isinstance(value, str):
        return opening + f' t="inlineStr"><is><t xml:space="preserve">{escape(value)}</t></is></c>'
    number = format(value, "f") if isinstance(value, Decimal) else str(value)
    return opening + f'><v>{number}</v></c>'


def row(index: int, *entries: tuple[str, str | int | Decimal | Formula, int]) -> str:
    return f'<row r="{index}">' + "".join(
        cell(f"{column}{index}", value, style) for column, value, style in entries
    ) + '</row>'


def worksheet(rows: list[str], widths: tuple[int, ...]) -> str:
    cols = "".join(f'<col min="{i}" max="{i}" width="{width}" customWidth="1"/>'
                   for i, width in enumerate(widths, 1))
    return (DECL + f'<worksheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0">'
            '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
            '<selection pane="bottomLeft" activeCell="A2" sqref="A2"/>'
            '</sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/>'
            f'<cols>{cols}</cols><sheetData>{"".join(rows)}</sheetData></worksheet>')


def styles() -> str:
    # Built-in numeric format 3 = integer with grouping, format 10 = 0.00%.
    return DECL + f'''<styleSheet xmlns="{MAIN}">
<fonts count="4"><font><sz val="11"/><name val="Calibri"/></font>
<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
<font><sz val="11"/><color rgb="FF164E83"/><name val="Calibri"/></font>
<font><b/><sz val="11"/><color rgb="FF155E43"/><name val="Calibri"/></font></fonts>
<fills count="5"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FF243B53"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFE6F1FB"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFE4F4EC"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="7">
<xf xfId="0" numFmtId="0" fontId="0" fillId="0" borderId="0"/>
<xf xfId="0" numFmtId="0" fontId="1" fillId="2" borderId="0" applyFont="1" applyFill="1"/>
<xf xfId="0" numFmtId="3" fontId="2" fillId="3" borderId="0" applyNumberFormat="1" applyFont="1" applyFill="1"/>
<xf xfId="0" numFmtId="3" fontId="0" fillId="0" borderId="0" applyNumberFormat="1"/>
<xf xfId="0" numFmtId="10" fontId="2" fillId="3" borderId="0" applyNumberFormat="1" applyFont="1" applyFill="1"/>
<xf xfId="0" numFmtId="0" fontId="2" fillId="3" borderId="0" applyFont="1" applyFill="1"/>
<xf xfId="0" numFmtId="3" fontId="3" fillId="4" borderId="0" applyNumberFormat="1" applyFont="1" applyFill="1"/>
</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'''


def relationships(items: list[tuple[str, str, str]]) -> str:
    return DECL + f'<Relationships xmlns="{RELS}">' + "".join(
        f'<Relationship Id="{rid}" Type="{OFFICE}/{kind}" Target="{target}"/>'
        for rid, kind, target in items
    ) + '</Relationships>'


def make_workbook(*, vat: bool, rate: Decimal) -> bytes:
    if not isinstance(vat, bool) or not rate.is_finite() or not 0 <= rate <= 1:
        raise ValueError("invalid synthetic VAT assumption")
    if not vat and rate != 0:
        raise ValueError("rate must be zero without an explicit VAT assumption")

    amount = (300_000, 100_000, 60_000)
    subtotal = sum(amount)
    tax = int((Decimal(subtotal) * rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if vat else 0
    revenue = subtotal + 200_000
    costs = 55_000 + 120_000 + 35_000
    assumptions = worksheet([
        row(1, ("A", "Assumption / 가정", 1), ("B", "Value / 값", 1), ("C", "Basis / 근거", 1)),
        row(2, ("A", "Apply VAT assumption?", 0), ("B", "YES" if vat else "NO", 5),
            ("C", "Explicit synthetic scenario, not tax advice", 0)),
        row(3, ("A", "Assumed tax rate", 0), ("B", rate, 4), ("C", "Illustrative input; not a confirmed statutory rate", 0)),
        row(4, ("A", "Period", 0), ("B", "Illustrative month", 5), ("C", "Not actual sales", 0)),
        row(5, ("A", "Currency", 0), ("B", "KRW", 5), ("C", "Whole won; tax calculation rounded to nearest won", 0)),
        row(6, ("A", "Revenue basis", 0), ("B", "Tax excluded", 5),
            ("C", "Quote subtotal is assumed realized in this example only", 0)),
        row(7, ("A", "Fee basis", 0), ("B", "Before fees", 5),
            ("C", "Other app sales before separately listed platform fees", 0)),
    ], (30, 24, 86))
    quote = worksheet([
        row(1, ("A", "Item / 품목", 1), ("B", "Quantity", 1), ("C", "Unit price (KRW)", 1), ("D", "Line total (KRW)", 1)),
        row(2, ("A", "App setup / 초기 설정", 0), ("B", 1, 2), ("C", 300_000, 2), ("D", Formula("B2*C2", amount[0]), 3)),
        row(3, ("A", "Support / 유지 지원", 0), ("B", 2, 2), ("C", 50_000, 2), ("D", Formula("B3*C3", amount[1]), 3)),
        row(4, ("A", "Assets / 에셋 묶음", 0), ("B", 3, 2), ("C", 20_000, 2), ("D", Formula("B4*C4", amount[2]), 3)),
        row(6, ("A", "Subtotal / 소계", 0), ("D", Formula("SUM(D2:D4)", subtotal), 6)),
        row(7, ("A", "Assumed VAT / 가정 세금", 0),
            ("D", Formula('IF(Assumptions!B2="YES",ROUND(D6*Assumptions!B3,0),0)', tax), 3)),
        row(8, ("A", "Gross quote / 합계", 0), ("D", Formula("SUM(D6:D7)", subtotal + tax), 6)),
    ], (34, 14, 23, 25))
    pnl = worksheet([
        row(1, ("A", "Illustrative P&L / 가상 손익", 1), ("B", "Amount (KRW)", 1), ("C", "Basis / 근거", 1)),
        row(2, ("A", "Service revenue scenario", 0), ("B", Formula("Quote!D6", subtotal), 3),
            ("C", "Assume quote subtotal realized this period, excluding tax", 0)),
        row(3, ("A", "Other app revenue", 0), ("B", 200_000, 2), ("C", "Tax excluded, platform fees not yet deducted", 0)),
        row(4, ("A", "Total revenue / 총매출", 0), ("B", Formula("SUM(B2:B3)", revenue), 6)),
        row(6, ("A", "Platform fees", 0), ("B", 55_000, 2), ("C", "Deduct only if not already subtracted from revenue", 0)),
        row(7, ("A", "Art contractor", 0), ("B", 120_000, 2), ("C", "Synthetic cost input", 0)),
        row(8, ("A", "Hosting", 0), ("B", 35_000, 2), ("C", "Synthetic cost input", 0)),
        row(9, ("A", "Total costs / 총비용", 0), ("B", Formula("SUM(B6:B8)", costs), 6)),
        row(10, ("A", "Scenario profit / 가상 손익", 0), ("B", Formula("B4-B9", revenue - costs), 6)),
    ], (34, 23, 82))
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
                          for i, name in enumerate(("Assumptions", "Quote", "PnL"), 1))
                + '</sheets><calcPr calcMode="auto" fullCalcOnLoad="1" forceFullCalc="1"/></workbook>')
    files = {
        "[Content_Types].xml": content_types,
        "_rels/.rels": relationships([("rId1", "officeDocument", "xl/workbook.xml")]),
        "xl/workbook.xml": workbook,
        "xl/_rels/workbook.xml.rels": relationships(
            [(f"rId{i}", "worksheet", f"worksheets/sheet{i}.xml") for i in range(1, 4)]
            + [("rId4", "styles", "styles.xml")]
        ),
        "xl/styles.xml": styles(),
        "xl/worksheets/sheet1.xml": assumptions,
        "xl/worksheets/sheet2.xml": quote,
        "xl/worksheets/sheet3.xml": pnl,
    }
    result = io.BytesIO()
    with ZipFile(result, "w", compression=ZIP_STORED) as archive:
        for path, contents in sorted(files.items()):
            info = ZipInfo(path, date_time=(2000, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = ZIP_STORED
            archive.writestr(info, contents.encode("utf-8"))
    return result.getvalue()


def rate_argument(value: str) -> Decimal:
    if not re.fullmatch(r"(?:0|1)(?:\.[0-9]{1,4})?", value, flags=re.ASCII):
        raise argparse.ArgumentTypeError("enter an explicit decimal from 0 to 1 (max four places)")
    result = Decimal(value)
    if result > 1:
        raise argparse.ArgumentTypeError("assumed tax rate must be between 0 and 1")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new .xlsx file")
    parser.add_argument("--vat", choices=("yes", "no"), required=True, help="explicit illustrative assumption")
    parser.add_argument("--vat-rate", type=rate_argument, help="required only if --vat yes")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".xlsx":
        parser.error("output must end in .xlsx")
    if (args.vat == "yes") != (args.vat_rate is not None):
        parser.error("--vat-rate is required only with --vat yes")
    data = make_workbook(vat=args.vat == "yes", rate=args.vat_rate or Decimal("0"))
    try:
        with args.output.open("xb") as stream:
            stream.write(data)
    except OSError as exc:
        print(f"error: cannot create a new workbook ({type(exc).__name__})", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
