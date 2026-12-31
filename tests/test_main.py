import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import local_report
import main
import report_export


class MainReportExportTests(unittest.TestCase):
    def test_agent_response_uses_shared_pdf_exporter(self):
        report_text = "## Price Performance\nMovement evidence."
        agent = Mock()
        agent.run.return_value = SimpleNamespace(content=report_text)

        with (
            patch.dict(
                os.environ,
                {"USE_MOCK_MODEL": "0", "USE_GOOGLE_MODEL": "0"},
            ),
            patch.object(sys, "argv", ["main.py", "acme"]),
            patch.object(main, "build_agent", return_value=agent),
            patch.object(
                main, "export_to_pdf", return_value="reports/ACME/report.pdf"
            ) as export_to_pdf,
            patch("builtins.print"),
        ):
            main.main()

        agent.run.assert_called_once()
        export_to_pdf.assert_called_once_with(report_text, "ACME")

    def test_local_analysis_sends_report_to_shared_pdf_exporter(self):
        self.assertIs(local_report.export_to_pdf, report_export.export_to_pdf)
        raw_summaries = (
            "movement evidence",
            "news evidence",
            "health evidence",
            "financial evidence",
            "earnings evidence",
            "insider evidence",
            "sentiment evidence",
        )

        with (
            patch.object(local_report, "call_tool", side_effect=raw_summaries),
            patch.object(local_report, "interpret_price", return_value="price notes"),
            patch.object(local_report, "interpret_health", return_value="health notes"),
            patch.object(
                local_report, "interpret_financials", return_value="financial notes"
            ),
            patch.object(local_report, "_extract_metric_values", return_value={}),
            patch.object(
                local_report, "_build_scoring_audit", return_value=([], 0, 0, 0)
            ),
            patch.object(
                local_report, "interpret_earnings", return_value="earnings notes"
            ),
            patch.object(
                local_report, "interpret_insider", return_value="insider notes"
            ),
            patch.object(
                local_report, "interpret_sentiment", return_value="sentiment notes"
            ),
            patch.object(
                local_report, "export_to_pdf", return_value="reports/ACME/report.pdf"
            ) as export_to_pdf,
            patch("builtins.print"),
        ):
            local_report.perform_local_analysis("ACME")

        export_to_pdf.assert_called_once()
        report_text, ticker = export_to_pdf.call_args.args
        self.assertEqual(ticker, "ACME")
        for expected in (*raw_summaries, "## Price Performance", "## Conclusion"):
            self.assertIn(expected, report_text)


if __name__ == "__main__":
    unittest.main()
