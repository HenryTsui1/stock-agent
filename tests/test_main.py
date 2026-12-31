import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import main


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


if __name__ == "__main__":
    unittest.main()
