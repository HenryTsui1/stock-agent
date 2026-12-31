"""PDF export utilities for markdown-like analysis text.

The exporter groups source headings into stable report categories and writes
files under ``reports/<ticker>/<YYYY-MM>/``.
"""
import os
import re
from dataclasses import dataclass
from datetime import datetime
from xml.sax.saxutils import escape as xml_escape


REPORT_CATEGORIES = ("Stock movement", "News", "Analysis", "Conclusion")
_HEADING_PATTERN = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")


def _normalized_heading(value: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", value.casefold()).split())


def _category_for_heading(heading: str) -> str | None:
    normalized = _normalized_heading(heading)

    if (
        "conclusion" in normalized
        or "closing summary" in normalized
        or normalized == "closing"
    ):
        return "Conclusion"
    if "news" in normalized:
        return "News"
    if any(
        topic in normalized
        for topic in (
            "fundamental",
            "financial",
            "earnings",
            "insider",
            "sentiment",
            "analysis",
            "audit",
            "scoring",
        )
    ):
        return "Analysis"
    if (
        "overview" in normalized
        or "price" in normalized
        or (
            "stock" in normalized
            and any(word in normalized for word in ("movement", "performance"))
        )
    ):
        return "Stock movement"
    return None


def _is_source_title_heading(heading: str, ticker: str | None) -> bool:
    normalized = _normalized_heading(heading)
    if normalized == _normalized_heading(ticker or ""):
        return True

    ticker_words = _normalized_heading(ticker or "")
    ticker_pattern = r"(?<!\w)" + r"\s+".join(
        re.escape(word) for word in ticker_words.split()
    ) + r"(?!\w)"
    if ticker_words and re.search(ticker_pattern, normalized) and any(
        word in normalized for word in ("report", "analysis")
    ):
        return True
    if "stock analysis report" in normalized or "analysis report" in normalized:
        return True
    return False


def normalize_report_categories(text: str, ticker: str | None = None) -> str:
    """Return markdown-like text grouped under the four standard categories.

    Source headings are retained as subheadings when they contain report
    content; only source title headings and redundant canonical category
    headings are omitted.
    """
    if not isinstance(text, str) or not text.strip():
        return ""

    buckets = {category: [] for category in REPORT_CATEGORIES}
    current_category = "Analysis"
    current_heading = None
    current_lines = []
    heading_stack = []
    def flush_section():
        nonlocal current_lines
        content = list(current_lines)
        while content and not content[-1].strip():
            content.pop()
        if not any(line.strip() for line in content):
            current_lines = []
            return

        if current_heading:
            normalized = _normalized_heading(current_heading)
            canonical = {
                _normalized_heading(category) for category in REPORT_CATEGORIES
            }
            if normalized not in canonical:
                buckets[current_category].append(f"### {current_heading}")
        buckets[current_category].extend(content)
        buckets[current_category].append("")
        current_lines = []

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        heading_match = _HEADING_PATTERN.match(line)
        if heading_match:
            flush_section()
            level = len(heading_match.group(1))
            heading = heading_match.group(2).strip()
            is_title = _is_source_title_heading(heading, ticker)
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            if is_title:
                current_heading = None
            else:
                category = _category_for_heading(heading)
                if category is None:
                    current_category = (
                        heading_stack[-1][1] if heading_stack else "Analysis"
                    )
                else:
                    current_category = category
                heading_stack.append((level, current_category))
                current_heading = heading
            continue
        current_lines.append(line)

    flush_section()

    normalized_lines = []
    for category in REPORT_CATEGORIES:
        content = buckets[category]
        while content and not content[-1].strip():
            content.pop()
        if not content:
            continue
        normalized_lines.append(f"## {category}")
        normalized_lines.extend(content)
        normalized_lines.append("")

    return "\n".join(normalized_lines).rstrip()


@dataclass(frozen=True)
class ReportBlock:
    """A user-visible block in the shared PDF rendering contract."""

    kind: str
    text: str = ""


def build_report_document(
    text: str, ticker: str, generated_at: str | None = None
) -> tuple[ReportBlock, ...]:
    """Convert markdown-like report text to ordered, presentation-ready blocks."""
    generated_at = generated_at or datetime.now().strftime("Generated %Y-%m-%d %H:%M")
    blocks = [
        ReportBlock("title", f"{ticker.upper()} Stock Analysis Report"),
        ReportBlock("metadata", generated_at),
        ReportBlock("separator"),
    ]
    paragraph_lines = []
    category_seen = False

    def flush_paragraph():
        if paragraph_lines:
            blocks.append(ReportBlock("body", " ".join(paragraph_lines)))
            paragraph_lines.clear()

    for raw_line in normalize_report_categories(text, ticker).splitlines():
        line = raw_line.strip()
        if not line:
            flush_paragraph()
            continue

        heading_match = _HEADING_PATTERN.match(line)
        if heading_match:
            flush_paragraph()
            level = len(heading_match.group(1))
            heading = heading_match.group(2).strip()
            if level == 2:
                if category_seen:
                    blocks.append(ReportBlock("separator"))
                blocks.append(ReportBlock("category", heading))
                category_seen = True
            elif level == 3:
                blocks.append(ReportBlock("subheading", heading))
            continue

        bullet_match = re.match(r"^\s*[-*•]\s+(.*)$", raw_line)
        if bullet_match:
            flush_paragraph()
            if bullet_match.group(1).strip():
                blocks.append(ReportBlock("bullet", bullet_match.group(1).strip()))
            continue

        numbered_match = re.match(r"^\s*(\d+)[.)]\s+(.*)$", raw_line)
        if numbered_match:
            flush_paragraph()
            blocks.append(
                ReportBlock(
                    "numbered",
                    f"{numbered_match.group(1)}. {numbered_match.group(2).strip()}",
                )
            )
            continue

        paragraph_lines.append(line)

    flush_paragraph()
    return tuple(blocks)


def render_report_document(document: tuple[ReportBlock, ...]):
    """Render shared report blocks as ReportLab flowables."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, HRFlowable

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
        keepWithNext=True,
    )
    metadata_style = ParagraphStyle(
        name="ReportMetadata",
        parent=styles["BodyText"],
        fontSize=9,
        leading=11,
        textColor=colors.HexColor("#5f6b7a"),
        alignment=TA_CENTER,
        spaceAfter=8,
    )
    category_style = ParagraphStyle(
        name="ReportCategory",
        parent=styles["Heading2"],
        fontSize=14,
        leading=18,
        textColor=colors.HexColor("#1f4e79"),
        spaceBefore=10,
        spaceAfter=6,
        alignment=TA_LEFT,
        keepWithNext=True,
    )
    subheading_style = ParagraphStyle(
        name="ReportSubheading",
        parent=styles["Heading3"],
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#2e5f8a"),
        spaceBefore=8,
        spaceAfter=4,
        alignment=TA_LEFT,
        keepWithNext=True,
    )
    body_style = ParagraphStyle(
        name="ReportBody",
        parent=styles["BodyText"],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#1e2a36"),
        alignment=TA_LEFT,
        spaceAfter=6,
        splitLongWords=1,
    )
    bullet_style = ParagraphStyle(
        name="ReportBullet",
        parent=body_style,
        leftIndent=16,
        firstLineIndent=-9,
        spaceAfter=3,
    )
    numbered_style = ParagraphStyle(
        name="ReportNumbered",
        parent=body_style,
        leftIndent=20,
        firstLineIndent=-20,
        spaceAfter=3,
    )

    def format_inline(value: str) -> str:
        safe = xml_escape(value)
        safe = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", safe)
        return re.sub(r"`([^`]+)`", r"<font name='Courier'>\1</font>", safe)

    flowables = []
    for block in document:
        if block.kind == "title":
            flowables.append(Paragraph(format_inline(block.text), title_style))
        elif block.kind == "metadata":
            flowables.append(Paragraph(format_inline(block.text), metadata_style))
        elif block.kind == "separator":
            flowables.append(
                HRFlowable(
                    width="100%",
                    thickness=0.6,
                    color=colors.HexColor("#d0d7de"),
                    spaceBefore=3,
                    spaceAfter=6,
                )
            )
        elif block.kind == "category":
            flowables.append(Paragraph(format_inline(block.text), category_style))
        elif block.kind == "subheading":
            flowables.append(Paragraph(format_inline(block.text), subheading_style))
        elif block.kind == "bullet":
            flowables.append(
                Paragraph(format_inline(f"• {block.text}"), bullet_style)
            )
        elif block.kind == "numbered":
            flowables.append(Paragraph(format_inline(block.text), numbered_style))
        elif block.kind == "body":
            flowables.append(Paragraph(format_inline(block.text), body_style))
    return flowables


def _reserve_pdf_filename(directory: str, filename_stem: str) -> str:
    suffix = 0
    while True:
        numbered_suffix = f"_{suffix}" if suffix else ""
        filename = os.path.join(
            directory, f"{filename_stem}{numbered_suffix}.pdf"
        )
        try:
            descriptor = os.open(
                filename, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666
            )
        except FileExistsError:
            suffix += 1
            continue
        try:
            os.close(descriptor)
        except Exception:
            os.remove(filename)
            raise
        return filename


def export_to_pdf(text: str, ticker: str) -> str | None:
    """Render a categorized report into a timestamped PDF, without raising."""
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate
    except ImportError:
        print("WARNING: reportlab not installed. Skipping PDF export.")
        return None

    pdf_filename = None
    try:
        now = datetime.now()
        month_folder = now.strftime("%B-%Y")
        report_directory = os.path.join("reports", ticker, month_folder)
        os.makedirs(report_directory, exist_ok=True)
        timestamp = now.strftime("%Y%m%d_%H-%M-%S")
        pdf_filename = _reserve_pdf_filename(
            report_directory, f"{ticker}_analysis_{timestamp}"
        )
        doc = SimpleDocTemplate(
            pdf_filename,
            pagesize=letter,
            rightMargin=0.75 * inch,
            leftMargin=0.75 * inch,
            topMargin=0.75 * inch,
            bottomMargin=0.75 * inch,
        )
        document = build_report_document(
            text,
            ticker,
            generated_at=now.strftime("Generated %Y-%m-%d %H:%M"),
        )
        doc.build(render_report_document(document))
        return pdf_filename
    except Exception as exc:
        if pdf_filename and os.path.exists(pdf_filename):
            try:
                os.remove(pdf_filename)
            except OSError:
                pass
        print(f"WARNING: Could not export to PDF: {exc}")
        return None
