#!/usr/bin/env python3
"""Generate editable, synthetic proposal DOCX/PPTX and a separate PDF summary."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import io
from pathlib import Path
import sys

# Optional pinned direct dependencies listed in the adjacent requirements.txt.
from docx import Document
from docx.shared import Inches as DInches, Pt as DPt, RGBColor as DColor
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

TITLE = "Orbit Garden Lite"
SUBTITLE = "Synthetic proposal and business-plan scenario"
BUDGET = "KRW 460,000 subtotal (excluding tax)"
SECTIONS = [
    ("Scope", [
        "Two-screen local prototype and editable handoff.",
        "No account integration or store publication.",
    ]),
    ("Schedule and budget", [
        "Assumption: two weeks from approval.",
        "Week 1: prototype. Week 2: acceptance and handoff.",
        BUDGET + "; not an actual quote commitment.",
    ]),
    ("Business hypothesis", [
        "Indie teams may need a simpler planning-to-demo flow.",
        "Proposed validation: five discovery interviews. No verified outcomes.",
        "No verified revenue, downloads, contracts or market size.",
    ]),
    ("Acceptance and approval", [
        "Check cold launch, two-screen navigation and offline behavior.",
        "Changes to scope, pricing, paid services or release need approval.",
    ]),
]
FIXED_DATE = datetime(2000, 1, 1, tzinfo=timezone.utc)
NAVY = (36, 59, 83)
MUTED = (74, 93, 112)
BLUE = (31, 109, 177)


def word_bytes() -> bytes:
    document = Document()
    section = document.sections[0]
    section.top_margin = section.bottom_margin = DInches(0.8)
    section.left_margin = section.right_margin = DInches(0.9)
    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = DPt(12)
    normal.font.color.rgb = DColor(*NAVY)
    document.core_properties.title = TITLE
    document.core_properties.subject = SUBTITLE
    document.core_properties.author = "Synthetic Toris KI sample"
    document.core_properties.created = document.core_properties.modified = FIXED_DATE
    document.add_heading(TITLE, 0)
    document.add_paragraph(SUBTITLE)
    document.add_paragraph("FICTIONAL EXAMPLE — NOT AN OFFER OR VERIFIED BUSINESS RESULT")
    for heading, lines in SECTIONS:
        document.add_heading(heading, level=1)
        for line in lines:
            document.add_paragraph(line, style="List Bullet")
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def add_text(slide, left, top, width, height, text, size, color, *, bold=False):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    frame = box.text_frame
    frame.word_wrap = True
    para = frame.paragraphs[0]
    para.text = text
    para.font.name = "Calibri"
    para.font.size = Pt(size)
    para.font.bold = bold
    para.font.color.rgb = RGBColor(*color)
    return box


def slides_bytes() -> bytes:
    deck = Presentation()
    deck.slide_width = Inches(13.333)
    deck.slide_height = Inches(7.5)
    deck.core_properties.title = TITLE
    deck.core_properties.subject = SUBTITLE
    deck.core_properties.author = "Synthetic Toris KI sample"
    deck.core_properties.created = deck.core_properties.modified = FIXED_DATE
    for i, (heading, lines) in enumerate(SECTIONS, 1):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor(246, 249, 252)
        add_text(slide, 0.8, 0.45, 11.7, 0.45, f"{TITLE}  |  SYNTHETIC EXAMPLE", 18, BLUE, bold=True)
        add_text(slide, 0.8, 1.25, 11.7, 0.95, heading, 32, NAVY, bold=True)
        for j, line in enumerate(lines):
            add_text(slide, 1.0, 2.45 + j * 0.95, 11.3, 0.82, f"• {line}", 22, NAVY)
        add_text(slide, 0.8, 6.55, 11.4, 0.45, f"{i}/4  •  Fictional scenario; no external commitment", 14, MUTED)
    out = io.BytesIO()
    deck.save(out)
    return out.getvalue()


def pdf_bytes() -> bytes:
    out = io.BytesIO()
    canvas = Canvas(out, pagesize=A4, pageCompression=0, invariant=1)
    canvas.setTitle(TITLE + " — synthetic summary")
    canvas.setAuthor("Synthetic Toris KI sample")
    page_width, page_height = A4
    canvas.setFillColorRGB(0.14, 0.23, 0.33)
    canvas.rect(0, page_height - 116, page_width, 116, fill=1, stroke=0)
    canvas.setFillColorRGB(1, 1, 1)
    canvas.setFont("Helvetica-Bold", 25)
    canvas.drawString(45, page_height - 52, TITLE)
    canvas.setFont("Helvetica", 11)
    canvas.drawString(45, page_height - 77, SUBTITLE)
    canvas.drawString(45, page_height - 94, "FICTIONAL EXAMPLE - NOT AN OFFER")
    y = page_height - 155
    for heading, lines in SECTIONS:
        canvas.setFillColorRGB(0.12, 0.40, 0.68)
        canvas.setFont("Helvetica-Bold", 15)
        canvas.drawString(45, y, heading)
        y -= 22
        canvas.setFillColorRGB(0.14, 0.23, 0.33)
        canvas.setFont("Helvetica", 10.5)
        for line in lines:
            # The shared fixed English sample fits its page. Fail if edited
            # beyond the design instead of silently clipping the PDF.
            if canvas.stringWidth("- " + line, "Helvetica", 10.5) > page_width - 95:
                raise ValueError("demo text exceeds the sample PDF line width")
            canvas.drawString(51, y, "- " + line)
            y -= 17
        y -= 19
    if y < 58:
        raise ValueError("demo text exceeds the sample PDF page")
    canvas.setFont("Helvetica", 9)
    canvas.drawString(45, 40, "Generated from the same synthetic brief; summary, not a DOCX conversion.")
    canvas.showPage()
    canvas.save()
    return out.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True, help="an existing output directory")
    args = parser.parse_args()
    if not args.output_dir.is_dir():
        parser.error("--output-dir must be an existing directory")
    outputs = {
        args.output_dir / "proposal-demo.docx": word_bytes,
        args.output_dir / "proposal-demo.pptx": slides_bytes,
        args.output_dir / "proposal-demo.pdf": pdf_bytes,
    }
    if any(path.exists() for path in outputs):
        parser.error("output files already exist; choose a new directory")
    try:
        artifacts = {path: builder() for path, builder in outputs.items()}
        for path, content in artifacts.items():
            with path.open("xb") as file:
                file.write(content)
    except (OSError, ValueError) as exc:
        print(f"error generating synthetic examples ({type(exc).__name__})", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
