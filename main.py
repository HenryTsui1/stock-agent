"""Main entry point for running stock analysis in one of three modes.

Modes are selected with environment variables:
- Local mode: direct tool calls and deterministic text (`USE_MOCK_MODEL`)
- Google mode: Google GenAI summary generation (`USE_GOOGLE_MODEL`)
- Default mode: Agno + OpenAI tool-using agent
"""
import sys
import os

from local_report import perform_local_analysis
from report_export import export_to_pdf
from utils import call_tool
from skills import get_stock_price_data, get_stock_news_sentiment


def main() -> None:
    """Read the ticker, choose a runtime mode, and produce a markdown report.

    The function attempts LLM-first behavior when enabled, while preserving a
    local fallback path so the app can still produce output if model calls fail.
    """
    if len(sys.argv) > 1:
        ticker = sys.argv[1].strip().upper()
    else:
        ticker = input("Enter a stock ticker (for example AAPL): ").strip().upper()

    # Local/mock mode skips LLM calls and uses pure Python interpretation logic.
    use_mock = os.getenv("USE_MOCK_MODEL", "").lower() in ("1", "true", "yes")
    if use_mock:
        perform_local_analysis(ticker)
        return

    # Google AI Studio mode uses google-genai directly (no Agno agent wrapper).
    use_google = os.getenv("USE_GOOGLE_MODEL", "").lower() in ("1", "true", "yes")
    google_api_key = os.getenv("GOOGLE_API_KEY")
    if use_google:
        if not google_api_key:
            print("ERROR: USE_GOOGLE_MODEL is set but GOOGLE_API_KEY is not configured.")
            return

        try:
            from google import genai
        except Exception:
            print("ERROR: google-genai not installed. Install with: pip install google-genai")
            return

        try:
            client = genai.Client(api_key=google_api_key)
            model_name = os.getenv("GOOGLE_MODEL", "gemini-2.0-flash")
            price_summary = call_tool(get_stock_price_data, ticker)
            news_summary = call_tool(get_stock_news_sentiment, ticker)

            # Build a grounded prompt by attaching raw tool outputs.
            prompt = (
                f"Analyze {ticker}. Use the available tools to get recent price data and relevant news/sentiment, "
                "and then return a clean markdown summary report.\n\n"
                "Price summary:\n" + price_summary + "\n\n"
                "News summary:\n" + news_summary
            )

            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
            )

            # Handle both simple (`response.text`) and candidate-based payloads.
            text = getattr(response, "text", None)
            if text is None:
                parts = getattr(response, "candidates", None)
                if parts:
                    first = parts[0]
                    content = getattr(first, "content", None)
                    if content is not None:
                        text = getattr(content, "parts", None)
                        if text:
                            text = "\n".join(str(part) for part in text)

            if not text:
                print("No text returned from Google GenAI; full response:\n", response)
            else:
                print(text)
                pdf_file = export_to_pdf(text, ticker)
                if pdf_file:
                    print(f"\n✓ Report exported to: {pdf_file}")
        except Exception as exc:
            print("ERROR calling Google GenAI:", exc)
        return

    # Default path: Agno agent with OpenAI model and attached tools.
    from llm_agent import build_agent

    agent = build_agent()
    prompt = (
        f"Analyze {ticker}. Use the available tools to get recent price data and relevant news/sentiment, "
        "and then return a clean markdown summary report."
    )
    try:
        response = agent.run(prompt)
        report_text = getattr(response, "content", response)
        if isinstance(report_text, list):
            report_text = "\n".join(str(part) for part in report_text)
        if not isinstance(report_text, str) or not report_text.strip():
            print("No text returned from the agent; full response:\n", response)
            return

        print(report_text)
        pdf_file = export_to_pdf(report_text, ticker)
        if pdf_file:
            print(f"\n✓ Report exported to: {pdf_file}")
    except Exception as exc:
        print("ERROR in LLM agent run:", exc)
        print("Falling back to local analysis.")
        perform_local_analysis(ticker)


if __name__ == "__main__":
    main()
