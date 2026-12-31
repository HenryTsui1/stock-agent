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
    @staticmethod
    def remove_export(filename, directories):
        filenames = filename if isinstance(filename, tuple) else (filename,)
        for path in filenames:
            if os.path.exists(path):
                os.remove(path)
        for directory in directories:
            try:
                os.rmdir(directory)
            except OSError:
                pass

    def render_report(self, text):
        document = CapturingDocTemplate("ignored.pdf")
        with (
            patch("report_export.datetime", FixedDateTime),
            patch("report_export.os.makedirs"),
            patch("report_export.os.open", return_value=123),
            patch("report_export.os.close"),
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
        categories = ("Stock movement", "News", "Analysis", "Conclusion")
        self.assertEqual(
            [paragraph for paragraph in paragraphs if paragraph in categories],
            list(categories),
        )

        expected_content = {
            "Stock movement": (
                "Ticker movement evidence.",
                "Closing price evidence.",
                "Price interpretation.",
            ),
            "News": ("News evidence.", "News interpretation."),
            "Analysis": (
                "Score evidence.",
                "Fundamentals overview evidence.",
                "Fundamental evidence.",
                "Fundamental interpretation.",
                "Financial evidence.",
                "Earnings evidence.",
                "Insider evidence.",
                "Market sentiment evidence.",
                "Sentiment interpretation.",
            ),
            "Conclusion": ("Final takeaway.",),
        }
        category_positions = [paragraphs.index(category) for category in categories]
        for index, category in enumerate(categories):
            start = category_positions[index] + 1
            end = (
                category_positions[index + 1]
                if index + 1 < len(category_positions)
                else len(paragraphs)
            )
            category_content = paragraphs[start:end]
            for expected in expected_content[category]:
                self.assertIn(expected, category_content)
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

    def test_unknown_level_one_heading_is_preserved_in_analysis(self):
        source = """# Provider Observations
Preserve this evidence.
"""
        rendered = report_export.normalize_report_categories(source, ticker="ACME")
        self.assertEqual(
            rendered,
            "## Analysis\n### Provider Observations\nPreserve this evidence.",
        )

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

    def test_export_creates_a_pdf_file(self):
        filename = os.path.join(
            "reports",
            "SF4TEST",
            "January-2025",
            "SF4TEST_analysis_20250102_03-04-05.pdf",
        )
        self.assertFalse(os.path.exists(filename), "test PDF already exists")
        directories = (
            os.path.dirname(filename),
            os.path.dirname(os.path.dirname(filename)),
        )
        new_directories = tuple(
            directory for directory in directories if not os.path.isdir(directory)
        )
        self.addCleanup(self.remove_export, filename, new_directories)

        with patch("report_export.datetime", FixedDateTime):
            result = report_export.export_to_pdf(
                "## Price Performance\nClosing price evidence.", "SF4TEST"
            )

        self.assertEqual(result, filename)
        self.assertTrue(os.path.isfile(filename))
        with open(filename, "rb") as pdf_file:
            self.assertTrue(pdf_file.read(5).startswith(b"%PDF-"))

    def test_repeated_exports_in_same_second_use_unique_filenames(self):
        directory = os.path.join("reports", "SF5COLLISIONTEST", "January-2025")
        filename = os.path.join(
            directory, "SF5COLLISIONTEST_analysis_20250102_03-04-05.pdf"
        )
        numbered_filename = os.path.join(
            directory, "SF5COLLISIONTEST_analysis_20250102_03-04-05_1.pdf"
        )
        self.assertFalse(os.path.exists(filename), "test PDF already exists")
        self.assertFalse(os.path.exists(numbered_filename), "test PDF already exists")
        new_directories = tuple(
            path
            for path in (
                directory,
                os.path.dirname(directory),
            )
            if not os.path.isdir(path)
        )
        self.addCleanup(
            self.remove_export,
            (filename, numbered_filename),
            new_directories,
        )

        with patch("report_export.datetime", FixedDateTime):
            first = report_export.export_to_pdf(
                "## Analysis\nFirst report.", "SF5COLLISIONTEST"
            )
            second = report_export.export_to_pdf(
                "## Analysis\nSecond report.", "SF5COLLISIONTEST"
            )

        self.assertEqual(first, filename)
        self.assertEqual(second, numbered_filename)
        self.assertTrue(os.path.isfile(first))
        self.assertTrue(os.path.isfile(second))

    def test_empty_and_malformed_text_are_safe(self):
        malformed = "## <broken & heading\nEvidence with **unclosed and `code"
        for source in (None, "", malformed):
            with self.subTest(source=source):
                result, paragraphs = self.render_report(source)
                self.assertIsNotNone(result)
                self.assertEqual(
                    paragraphs[:2],
                    [
                        "ACME Stock Analysis Report",
                        "Generated 2025-01-02 03:04",
                    ],
                )
                if source == malformed:
                    self.assertIn("<broken & heading", paragraphs)
                    self.assertIn(
                        "Evidence with **unclosed and `code", paragraphs
                    )

    def test_export_errors_are_non_fatal(self):

        with patch("report_export.os.makedirs", side_effect=OSError("read-only")):
            result = report_export.export_to_pdf("## Analysis\nEvidence.", "ACME")
        self.assertIsNone(result)

        with (
            patch("report_export.os.makedirs"),
            patch("report_export.os.open", return_value=123),
            patch("report_export.os.close"),
            patch("reportlab.platypus.SimpleDocTemplate") as document_factory,
        ):
            document_factory.return_value.build.side_effect = OSError("disk full")
            result = report_export.export_to_pdf(
                "## Analysis\nEvidence.", "ACME"
            )
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
