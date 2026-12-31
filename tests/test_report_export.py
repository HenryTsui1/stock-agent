import os
import re
import unittest
from datetime import datetime
from unittest.mock import patch

from reportlab.platypus import Paragraph

import report_export


class FixedDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2025, 1, 2, 3, 4, 5, tzinfo=tz)


class CapturingDocTemplate:
    def __init__(self, filename, **kwargs):
        self.filename = filename
        self.story = None

    def build(self, story):
        self.story = story


class ReportExportTests(unittest.TestCase):
    def render_report(self, text):
        document = CapturingDocTemplate("ignored.pdf")
        with (
            patch("report_export.datetime", FixedDateTime),
            patch("report_export.os.makedirs"),
            patch("reportlab.platypus.SimpleDocTemplate", return_value=document),
        ):
            result = report_export.export_to_pdf(text, "ACME")
        self.assertIsNotNone(result)
        paragraphs = [
            item.getPlainText()
            for item in document.story
            if isinstance(item, Paragraph)
        ]
        return result, paragraphs

    def test_pdf_uses_fixed_category_order_and_maps_known_headings(self):
        source = """# ACME Quick Local Analysis
## Overview
Ticker movement evidence.
### Automated Scoring Matrix
Score evidence.
## Price Performance
Closing price evidence.
### Price Interpretation
Price interpretation.
## News and Sentiment
News evidence.
### News Interpretation
News interpretation.
## Fundamentals Overview
Fundamentals overview evidence.
## Fundamental Health
Fundamental evidence.
### Fundamentals Interpretation
Fundamental interpretation.
## Company Financials
Financial evidence.
## Earnings History
Earnings evidence.
## Insider Activity
Insider evidence.
## Market Sentiment
Market sentiment evidence.
### Sentiment Interpretation
Sentiment interpretation.
## Conclusion
Final takeaway.
"""
        _, paragraphs = self.render_report(source)
        category_positions = [
            (paragraphs.index(category), category)
            for category in ("Stock movement", "News", "Analysis", "Conclusion")
        ]
        self.assertEqual(category_positions, sorted(category_positions))
        analysis_position = paragraphs.index("Analysis")
        self.assertLess(
            paragraphs.index("Ticker movement evidence."),
            paragraphs.index("News"),
        )
        self.assertLess(paragraphs.index("News evidence."), analysis_position)
        for expected in (
            "Score evidence.",
            "Fundamentals overview evidence.",
            "Fundamental evidence.",
            "Financial evidence.",
            "Earnings evidence.",
            "Insider evidence.",
            "Market sentiment evidence.",
            "Sentiment interpretation.",
        ):
            self.assertGreater(paragraphs.index(expected), analysis_position)
        for expected in (
            "Price interpretation.",
            "Final takeaway.",
        ):
            self.assertIn(expected, paragraphs)
        self.assertNotIn("ACME Quick Local Analysis", paragraphs)

    def test_unknown_headings_stay_in_analysis_without_becoming_categories(self):
        source = """## Stock movement
Movement data.
## News
News data.
### Provider Highlights
Additional news evidence.
## Unfamiliar Provider Metrics
Preserve this evidence.
"""
        rendered = report_export.normalize_report_categories(source, ticker="ACME")
        category_headings = re.findall(r"^## (.+)$", rendered, re.MULTILINE)
        self.assertEqual(
            category_headings,
            ["Stock movement", "News", "Analysis"],
        )
        self.assertIn("### Provider Highlights", rendered)
        self.assertIn("Additional news evidence.", rendered)
        self.assertIn("### Unfamiliar Provider Metrics", rendered)
        self.assertIn("Preserve this evidence.", rendered)

    def test_category_headings_at_source_h1_level_are_normalized(self):
        source = """# ACME Stock Analysis Report
# News
News evidence.
# Price Performance
Movement evidence.
"""
        _, paragraphs = self.render_report(source)
        self.assertIn("Stock movement", paragraphs)
        self.assertIn("News", paragraphs)
        self.assertLess(paragraphs.index("Stock movement"), paragraphs.index("News"))
        self.assertEqual(paragraphs.count("ACME Stock Analysis Report"), 1)

    def test_missing_categories_are_omitted_and_titles_are_not_categories(self):
        source = """## ACME — Quarterly Report
## Price Interpretation
Price takeaway.
## Closing Summary
Final takeaway.
"""
        _, paragraphs = self.render_report(source)
        self.assertIn("Stock movement", paragraphs)
        self.assertIn("Conclusion", paragraphs)
        self.assertNotIn("News", paragraphs)
        self.assertNotIn("Analysis", paragraphs)
        self.assertNotIn("ACME — Quarterly Report", paragraphs)

    def test_markdown_emphasis_lists_and_inline_code_remain_readable(self):
        source = """## Analysis
Evidence with **bold emphasis** and `source_metric`.
- First bullet
2. Numbered item
"""
        _, paragraphs = self.render_report(source)
        combined = "\n".join(paragraphs)
        self.assertIn("bold emphasis", combined)
        self.assertIn("source_metric", combined)
        self.assertIn("• First bullet", combined)
        self.assertIn("2. Numbered item", combined)

    def test_shared_document_model_keeps_hierarchy_and_readable_blocks(self):
        source = """## Overview
Movement evidence continues across this source line
and remains in one paragraph.
### Price Interpretation
Evidence with **bold emphasis** and `price_metric`.
- First bullet
1) Numbered item
## News and Sentiment
News evidence.
"""
        document = report_export.build_report_document(
            source, "ACME", generated_at="Generated 2025-01-02 03:04"
        )
        content = [(block.kind, block.text) for block in document]
        category_names = [text for kind, text in content if kind == "category"]

        self.assertEqual(category_names, ["Stock movement", "News"])
        self.assertIn(
            (
                "body",
                "Movement evidence continues across this source line and remains in one paragraph.",
            ),
            content,
        )
        self.assertIn(("subheading", "Price Interpretation"), content)
        self.assertIn(
            ("body", "Evidence with **bold emphasis** and `price_metric`."),
            content,
        )
        self.assertIn(("bullet", "First bullet"), content)
        self.assertIn(("numbered", "1. Numbered item"), content)

    def test_timestamped_monthly_export_path_is_preserved(self):
        result, _ = self.render_report("## Analysis\nReport evidence.")
        self.assertEqual(
            result,
            os.path.join(
                "reports",
                "ACME",
                "January-2025",
                "ACME_analysis_20250102_03-04-05.pdf",
            ),
        )

    def test_empty_input_and_export_errors_are_non_fatal(self):
        _, paragraphs = self.render_report(None)
        self.assertEqual(paragraphs[:2], [
            "ACME Stock Analysis Report",
            "Generated 2025-01-02 03:04",
        ])

        with patch("report_export.os.makedirs", side_effect=OSError("read-only")):
            result = report_export.export_to_pdf("## Analysis\nEvidence.", "ACME")
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
