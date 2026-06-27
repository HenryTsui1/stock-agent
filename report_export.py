"""PDF export utilities for markdown-like analysis text.

The exporter converts heading-style lines (`#`, `##`, etc.) into styled PDF
paragraphs and writes files under `reports/<ticker>/<YYYY-MM>/`.
"""
import os
import re
from datetime import datetime
from xml.sax.saxutils import escape as xml_escape


def export_to_pdf(text: str, ticker: str) -> str:
    """Render report text into a PDF and return the generated file path.

    Args:
        text: Markdown-like report body (headings + bullet text).
        ticker: Stock symbol used in the output directory and filename.

    Returns:
        str | None: Absolute/relative PDF path when successful; otherwise None.
    """
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
        from reportlab.lib.units import inch
        from reportlab.lib.enums import TA_CENTER, TA_LEFT
    except ImportError:
        print("WARNING: reportlab not installed. Skipping PDF export.")
        return None

    # Group reports by month so repeated runs stay organized.
    month_folder = datetime.now().strftime("%B-%Y")
    os.makedirs(os.path.join("reports", ticker, month_folder), exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H-%M-%S")
    pdf_filename = os.path.join("reports", ticker, month_folder, f"{ticker}_analysis_{timestamp}.pdf")
    
    try:
        doc = SimpleDocTemplate(
            pdf_filename,
            pagesize=letter,
            rightMargin=0.75 * inch,
            leftMargin=0.75 * inch,
            topMargin=0.75 * inch,
            bottomMargin=0.75 * inch,
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            name="ReportTitle",
            parent=styles["Heading1"],
            fontSize=20,
            leading=24,
            textColor=colors.HexColor("#1f4e79"),
            spaceBefore=0,
            spaceAfter=8,
            alignment=TA_CENTER,
        )
        subtitle_style = ParagraphStyle(
            name="ReportSubtitle",
            parent=styles["BodyText"],
            fontSize=9,
            leading=11,
            textColor=colors.HexColor("#5f6b7a"),
            alignment=TA_CENTER,
            spaceAfter=8,
        )
        h2_style = ParagraphStyle(
            name="SectionHeading",
            parent=styles["Heading2"],
            fontSize=13,
            leading=16,
            textColor=colors.HexColor("#1f4e79"),
            spaceBefore=10,
            spaceAfter=5,
            alignment=TA_LEFT,
        )
        h3_style = ParagraphStyle(
            name="SubSectionHeading",
            parent=styles["Heading3"],
            fontSize=11,
            leading=14,
            textColor=colors.HexColor("#2e5f8a"),
            spaceBefore=8,
            spaceAfter=4,
            alignment=TA_LEFT,
        )
        body_style = ParagraphStyle(
            name="Body",
            parent=styles["BodyText"],
            fontSize=10,
            leading=14,
            textColor=colors.HexColor("#1e2a36"),
            alignment=TA_LEFT,
            spaceAfter=4,
        )
        bullet_style = ParagraphStyle(
            name="Bullet",
            parent=body_style,
            leftIndent=14,
            firstLineIndent=-8,
            spaceAfter=3,
        )

        def _fmt_inline(value: str) -> str:
            safe = xml_escape(value)
            safe = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", safe)
            safe = re.sub(r"`([^`]+)`", r"<font name='Courier'>\1</font>", safe)
            return safe

        story = []
        lines = text.split("\n")
        generated_at = datetime.now().strftime("Generated %Y-%m-%d %H:%M")

        story.append(Paragraph(_fmt_inline(f"{ticker.upper()} Stock Analysis Report"), title_style))
        story.append(Paragraph(_fmt_inline(generated_at), subtitle_style))
        story.append(HRFlowable(width="100%", thickness=0.8, color=colors.HexColor("#d0d7de"), spaceBefore=4, spaceAfter=8))

        for raw_line in lines:
            line = raw_line.rstrip()

            if not line.strip():
                story.append(Spacer(1, 0.07 * inch))
            elif line.startswith("### "):
                story.append(Paragraph(_fmt_inline(line[4:].strip()), h3_style))
            elif line.startswith("## "):
                story.append(Paragraph(_fmt_inline(line[3:].strip()), h2_style))
                story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#e6ebf0"), spaceBefore=1, spaceAfter=4))
            elif line.startswith("# "):
                # Ignore source title because we render a dedicated cover title.
                continue
            elif re.match(r"^\s*[-*]\s+", line):
                bullet_text = re.sub(r"^\s*[-*]\s+", "", line)
                story.append(Paragraph(_fmt_inline(f"• {bullet_text}"), bullet_style))
            elif re.match(r"^\s*\d+\.\s+", line):
                story.append(Paragraph(_fmt_inline(line.strip()), bullet_style))
            else:
                story.append(Paragraph(_fmt_inline(line.strip()), body_style))

        doc.build(story)
        return pdf_filename
    except Exception as exc:
        print(f"WARNING: Could not export to PDF: {exc}")
        return None
