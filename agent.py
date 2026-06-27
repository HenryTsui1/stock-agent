"""Combined agent + local reporting module.

This file contains both:
- LLM agent configuration (`build_agent`)
- Local deterministic fallback/report generation (`perform_local_analysis`)

It serves as an all-in-one entrypoint used by legacy flows.
"""

import sys
import os
import re
from datetime import datetime
from xml.sax.saxutils import escape as xml_escape

from agno.agent import Agent
from agno.models.openai import OpenAIChat

from skills import (
    get_stock_news_sentiment,
    get_stock_price_data,
    get_fundamental_health,
    get_company_financials,
    get_earnings_history,
    get_insider_transactions,
    get_market_sentiment,
)


def _export_to_pdf(text: str, ticker: str) -> str:
    """Convert markdown-like report text into a PDF file for archival/sharing."""
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
        from reportlab.lib.units import inch
        from reportlab.lib.enums import TA_LEFT, TA_CENTER
    except ImportError:
        print("WARNING: reportlab not installed. Skipping PDF export.")
        return None

    month_folder = datetime.now().strftime("%Y-%m")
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


def _call_tool(tool_obj, *args, **kwargs):
    """Execute a tool whether it is directly callable or wrapper-based."""
    if callable(tool_obj):
        return tool_obj(*args, **kwargs)
    for attr_name in ("entrypoint", "fn", "func", "__wrapped__"):
        attr = getattr(tool_obj, attr_name, None)
        if callable(attr):
            return attr(*args, **kwargs)
    raise TypeError(f"Tool object {tool_obj!r} is not callable")


def _parse_numeric(text: str) -> float | None:
    """Extract the first numeric token from a line of text."""
    match = re.search(r"([-+]?[0-9]*\.?[0-9]+)", text)
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            return None
    return None


def _interpret_price(price_summary: str) -> str:
    """Interpret price movement."""
    lines = ["• ", ""]
    change = None
    volume = None
    
    for line in price_summary.splitlines():
        if "Change:" in line:
            change = _parse_numeric(line)
        elif "Latest volume:" in line:
            volume = _parse_numeric(line)
    
    if change is not None:
        lines.append(f"**Price Movement (Last 5 Trading Days):** Stock moved {change:+.2f}%.")
        if change > 3:
            lines.append("**Strong positive momentum** — the stock is up significantly over this short window.")
        elif change > 1:
            lines.append("**Mild positive momentum** — modest gains suggest cautious buying interest.")
        elif change > -1:
            lines.append("**Flat/sideways price action** — little momentum in either direction.")
        elif change > -3:
            lines.append("**Mild negative pressure** — modest losses suggest some seller interest.")
        else:
            lines.append("**Strong downward pressure** — significant decline over 5 days warrants investigation.")
    
    if volume is not None and volume > 0:
        lines.append(f"Trading volume: {volume:,.0f} shares. Higher volume suggests stronger conviction in the move.")
    
    return "\n".join(lines)


def _interpret_health(health_summary: str) -> str:
    """Interpret balance sheet health."""
    lines = ["• ", ""]
    debt, quick, current = None, None, None
    
    for line in health_summary.splitlines():
        if "Debt-to-Equity" in line:
            debt = _parse_numeric(line)
        elif "Quick Ratio" in line:
            quick = _parse_numeric(line)
        elif "Current Ratio" in line:
            current = _parse_numeric(line)
    
    if debt is None and quick is None and current is None:
        return "• No financial health data available."
    
    if debt is not None:
        if debt < 50:
            lines.append(f"**Debt-to-Equity {debt:.1f}:** Very conservative — low financial risk.")
        elif debt < 100:
            lines.append(f"**Debt-to-Equity {debt:.1f}:** Moderate — balanced leverage.")
        else:
            lines.append(f"**Debt-to-Equity {debt:.1f}:** High leverage — elevated financial risk.")
    
    if quick is not None:
        if quick >= 1.5:
            lines.append(f"**Quick Ratio {quick:.2f}:** Excellent — strong ability to pay short-term obligations.")
        elif quick >= 1.0:
            lines.append(f"**Quick Ratio {quick:.2f}:** Adequate — can cover near-term liabilities.")
        else:
            lines.append(f"**Quick Ratio {quick:.2f}:** Weak — potential liquidity concerns.")
    
    if current is not None:
        if current >= 2.0:
            lines.append(f"**Current Ratio {current:.2f}:** Very strong — excellent working capital position.")
        elif current >= 1.5:
            lines.append(f"**Current Ratio {current:.2f}:** Healthy — good buffer for operations.")
        else:
            lines.append(f"**Current Ratio {current:.2f}:** Tight — limited working capital cushion.")
    
    return "\n".join(lines)


def _interpret_financials(financials_summary: str) -> str:
    """Interpret profitability and valuation."""
    lines = ["• ", ""]
    margin, pe = None, None
    
    for line in financials_summary.splitlines():
        if "Profit Margin" in line:
            margin = _parse_numeric(line)
        elif "Trailing P/E" in line:
            pe = _parse_numeric(line)
    
    if margin is None and pe is None:
        return "• No financials interpretation available."
    
    if margin is not None:
        if margin >= 20:
            lines.append(f"**Profit Margin {margin:.1f}%:** Excellent — highly profitable business model.")
        elif margin >= 10:
            lines.append(f"**Profit Margin {margin:.1f}%:** Good — solid profitability.")
        elif margin >= 5:
            lines.append(f"**Profit Margin {margin:.1f}%:** Fair — modest profitability.")
        else:
            lines.append(f"**Profit Margin {margin:.1f}%:** Low — thin margins, sensitive to costs.")
    
    if pe is not None:
        if pe < 15:
            lines.append(f"**P/E Ratio {pe:.1f}:** Cheap — potentially undervalued if growth is positive.")
        elif pe < 25:
            lines.append(f"**P/E Ratio {pe:.1f}:** Fair — reasonable valuation for market.")
        elif pe < 40:
            lines.append(f"**P/E Ratio {pe:.1f}:** Expensive — high valuation, needs strong future growth.")
        else:
            lines.append(f"**P/E Ratio {pe:.1f}:** Very expensive — priced for significant future growth.")
    
    return "\n".join(lines)


def _interpret_earnings(earnings_summary: str) -> str:
    """Interpret earnings performance."""
    surprise_count, positive_surprise, negative_surprise = 0, 0, 0
    
    for line in earnings_summary.splitlines():
        if "Surprise:" in line:
            surprise_count += 1
            val = _parse_numeric(line)
            if val is not None:
                if val > 0:
                    positive_surprise += 1
                elif val < 0:
                    negative_surprise += 1
    
    if surprise_count == 0:
        return "• No earnings surprise data available."
    
    beat_rate = (positive_surprise / surprise_count * 100) if surprise_count > 0 else 0
    lines = ["• ", f"Analyzed {surprise_count} quarter(s): {positive_surprise} beat(s), {negative_surprise} miss(es) ({beat_rate:.0f}% beat rate)."]
    
    if beat_rate >= 75:
        lines.append("**Excellent track record** — consistently beats expectations.")
    elif beat_rate >= 50:
        lines.append("**Solid** — beats and misses are roughly balanced.")
    else:
        lines.append("**Struggling** — misses expectations more often than beating.")
    
    return "\n".join(lines)


def _interpret_insider(insider_summary: str) -> str:
    """Interpret insider transactions."""
    buy_count = insider_summary.lower().count("buy") + insider_summary.lower().count("purchase")
    sell_count = insider_summary.lower().count("sell")
    
    if buy_count == 0 and sell_count == 0:
        return "• No recent insider transaction data."
    
    lines = ["• "]
    if buy_count > 0:
        lines.append(f"**{buy_count} insider buy(s)** — executives are putting their own money in, bullish signal.")
    if sell_count > 0:
        lines.append(f"**{sell_count} insider sell(s)** — could indicate profit-taking or concern, needs context.")
    
    if buy_count > 0 and sell_count == 0:
        lines.append("Overall: Strong insider confidence.")
    elif sell_count > 0 and buy_count == 0:
        lines.append("Overall: Insiders are trimming positions, potential caution flag.")
    
    return "\n".join(lines)


def _interpret_sentiment(sentiment_summary: str) -> str:
    """Interpret analyst sentiment."""
    rec_line, upside, analyst_count = None, None, None
    
    for line in sentiment_summary.splitlines():
        if "Overall Recommendation" in line:
            rec_line = line
        elif "Upside Potential" in line:
            upside = _parse_numeric(line)
        elif "Number of Analysts" in line:
            analyst_count = _parse_numeric(line)
    
    if rec_line is None and upside is None and analyst_count is None:
        return "• No analyst sentiment data available."
    
    lines = ["• "]
    if rec_line:
        rec_text = rec_line.split(':', 1)[1].strip() if ':' in rec_line else "Unknown"
        lines.append(f"**Recommendation:** {rec_text}")
    if analyst_count:
        lines.append(f"**Consensus from** {int(analyst_count):.0f} analysts.")
    if upside is not None:
        if upside > 15:
            lines.append(f"**{upside:+.1f}% upside** — analysts see meaningful appreciation potential.")
        elif upside > 0:
            lines.append(f"**{upside:+.1f}% upside** — modest appreciation expected.")
        elif upside > -10:
            lines.append(f"**{upside:+.1f}% downside** — slight downside risk foreseen.")
        else:
            lines.append(f"**{upside:+.1f}% downside** — analysts are concerned, risk is elevated.")
    
    return "\n".join(lines)


def _section_commentary(price_summary: str, health_summary: str, financials_summary: str, earnings_summary: str, insider_summary: str, sentiment_summary: str) -> str:
    """Build one consolidated interpretation section from all raw summaries."""
    comments = ["## Summary of Analysis", ""]

    # --- 1. PRICE TRACKER (Last 5 Trading Days) ---
    change = None
    period_start = None
    period_end = None
    volume = None
    
    for line in price_summary.splitlines():
        if "Change:" in line:
            change = _parse_numeric(line)
        elif "Period:" in line:
            parts = line.split(":")
            if len(parts) > 1:
                period_start = parts[1].strip()
        elif "Latest volume:" in line:
            volume = _parse_numeric(line)
    
    if change is not None:
        comments.append(f"- **Price Movement (Last 5 Trading Days):** Stock moved {change:+.2f}%.")
        if change > 3:
            comments.append("  • **Strong positive momentum** — the stock is up significantly over this short window.")
        elif change > 1:
            comments.append("  • **Mild positive momentum** — modest gains suggest cautious buying interest.")
        elif change > -1:
            comments.append("  • **Flat/sideways price action** — little momentum in either direction.")
        elif change > -3:
            comments.append("  • **Mild negative pressure** — modest losses suggest some seller interest.")
        else:
            comments.append("  • **Strong downward pressure** — significant decline over 5 days warrants investigation.")
    
    if volume is not None and volume > 0:
        comments.append(f"  • Trading volume: {volume:,.0f} shares. Higher volume suggests stronger conviction in the move.")
    
    # --- 2. BALANCE SHEET HEALTH ---
    debt, quick, current = None, None, None
    for line in health_summary.splitlines():
        if "Debt-to-Equity" in line:
            debt = _parse_numeric(line)
        elif "Quick Ratio" in line:
            quick = _parse_numeric(line)
        elif "Current Ratio" in line:
            current = _parse_numeric(line)
    
    if debt is not None or quick is not None or current is not None:
        comments.append(f"- **Financial Stability:**")
        if debt is not None:
            if debt < 50:
                comments.append(f"  • Debt-to-Equity {debt:.1f}: **Very conservative** — low financial risk.")
            elif debt < 100:
                comments.append(f"  • Debt-to-Equity {debt:.1f}: **Moderate** — balanced leverage.")
            else:
                comments.append(f"  • Debt-to-Equity {debt:.1f}: **High leverage** — elevated financial risk.")
        
        if quick is not None:
            if quick >= 1.5:
                comments.append(f"  • Quick Ratio {quick:.2f}: **Excellent** — strong ability to pay short-term obligations.")
            elif quick >= 1.0:
                comments.append(f"  • Quick Ratio {quick:.2f}: **Adequate** — can cover near-term liabilities.")
            else:
                comments.append(f"  • Quick Ratio {quick:.2f}: **Weak** — potential liquidity concerns.")
        
        if current is not None:
            if current >= 2.0:
                comments.append(f"  • Current Ratio {current:.2f}: **Very strong** — excellent working capital position.")
            elif current >= 1.5:
                comments.append(f"  • Current Ratio {current:.2f}: **Healthy** — good buffer for operations.")
            else:
                comments.append(f"  • Current Ratio {current:.2f}: **Tight** — limited working capital cushion.")

    # --- 3. CORPORATE FINANCIALS (Profitability & Valuation) ---
    margin, pe, revenue, net_income, market_cap = None, None, None, None, None
    for line in financials_summary.splitlines():
        if "Profit Margin" in line:
            margin = _parse_numeric(line)
        elif "Trailing P/E" in line:
            pe = _parse_numeric(line)
        elif "Total Revenue" in line:
            revenue = _parse_numeric(line)
        elif "Net Income" in line:
            net_income = _parse_numeric(line)
        elif "Market Cap" in line:
            market_cap = _parse_numeric(line)
    
    if margin is not None or pe is not None:
        comments.append(f"- **Profitability & Valuation:**")
        if margin is not None:
            if margin >= 20:
                comments.append(f"  • Profit Margin {margin:.1f}%: **Excellent** — highly profitable business model.")
            elif margin >= 10:
                comments.append(f"  • Profit Margin {margin:.1f}%: **Good** — solid profitability.")
            elif margin >= 5:
                comments.append(f"  • Profit Margin {margin:.1f}%: **Fair** — modest profitability.")
            else:
                comments.append(f"  • Profit Margin {margin:.1f}%: **Low** — thin margins, sensitive to costs.")
        
        if pe is not None:
            if pe < 15:
                comments.append(f"  • P/E Ratio {pe:.1f}: **Cheap** — potentially undervalued if growth is positive.")
            elif pe < 25:
                comments.append(f"  • P/E Ratio {pe:.1f}: **Fair** — reasonable valuation for market.")
            elif pe < 40:
                comments.append(f"  • P/E Ratio {pe:.1f}: **Expensive** — high valuation, needs strong future growth.")
            else:
                comments.append(f"  • P/E Ratio {pe:.1f}: **Very expensive** — priced for significant future growth.")

    # --- 4. QUARTERLY EARNINGS TRACK RECORD ---
    surprise_count, positive_surprise, negative_surprise = 0, 0, 0
    for line in earnings_summary.splitlines():
        if "Surprise:" in line:
            surprise_count += 1
            val = _parse_numeric(line)
            if val is not None:
                if val > 0:
                    positive_surprise += 1
                elif val < 0:
                    negative_surprise += 1
    
    if surprise_count > 0:
        comments.append(f"- **Earnings Performance:**")
        beat_rate = (positive_surprise / surprise_count * 100) if surprise_count > 0 else 0
        comments.append(f"  • Analyzed {surprise_count} quarter(s): {positive_surprise} beat(s), {negative_surprise} miss(es) ({beat_rate:.0f}% beat rate).")
        if beat_rate >= 75:
            comments.append("  • **Excellent track record** — consistently beats expectations.")
        elif beat_rate >= 50:
            comments.append("  • **Solid** — beats and misses are roughly balanced.")
        else:
            comments.append("  • **Struggling** — misses expectations more often than beating.")
    else:
        comments.append("- **Earnings Performance:** No earnings surprise data available.")

    # --- 5. INSIDER TRANSACTIONS (Confidence Signal) ---
    buy_count = insider_summary.lower().count("buy") + insider_summary.lower().count("purchase")
    sell_count = insider_summary.lower().count("sell")
    
    if buy_count > 0 or sell_count > 0:
        comments.append(f"- **Insider Activity (Confidence Signal):**")
        if buy_count > 0:
            comments.append(f"  • **{buy_count} insider buy(s)** — executives are putting their own money in, bullish signal.")
        if sell_count > 0:
            comments.append(f"  • **{sell_count} insider sell(s)** — could indicate profit-taking or concern, needs context.")
        if buy_count > 0 and sell_count == 0:
            comments.append("  • **Overall:** Strong insider confidence.")
        elif sell_count > 0 and buy_count == 0:
            comments.append("  • **Overall:** Insiders are trimming positions, potential caution flag.")
    else:
        comments.append("- **Insider Activity:** No recent insider transaction data.")

    # --- 6. ANALYST SENTIMENT ---
    rec_line, upside, analyst_count = None, None, None
    buy_count_analyst, hold_count, sell_count_analyst = 0, 0, 0
    
    for line in sentiment_summary.splitlines():
        if "Overall Recommendation" in line:
            rec_line = line
        elif "Upside Potential" in line:
            upside = _parse_numeric(line)
        elif "Number of Analysts" in line:
            analyst_count = _parse_numeric(line)
        elif "Strong Buy:" in line or "Buy:" in line:
            buy_count_analyst += _parse_numeric(line) if _parse_numeric(line) else 0
        elif "Hold:" in line:
            hold_count = _parse_numeric(line) if _parse_numeric(line) else 0
        elif "Sell:" in line or "Strong Sell:" in line:
            sell_count_analyst += _parse_numeric(line) if _parse_numeric(line) else 0
    
    if rec_line or upside or analyst_count:
        comments.append(f"- **Analyst Consensus:**")
        if rec_line:
            rec_text = rec_line.split(':', 1)[1].strip() if ':' in rec_line else "Unknown"
            comments.append(f"  • Recommendation: **{rec_text}**.")
        if analyst_count:
            comments.append(f"  • Consensus from {int(analyst_count):.0f} analysts.")
        if upside is not None:
            if upside > 15:
                comments.append(f"  • **{upside:+.1f}% upside** — analysts see meaningful appreciation potential.")
            elif upside > 0:
                comments.append(f"  • **{upside:+.1f}% upside** — modest appreciation expected.")
            elif upside > -10:
                comments.append(f"  • **{upside:+.1f}% downside** — slight downside risk foreseen.")
            else:
                comments.append(f"  • **{upside:+.1f}% downside** — analysts are concerned, risk is elevated.")

    return "\n".join(comments)


def build_agent() -> Agent:
    """Create the Agno stock research agent with tools and behavior rules."""
    return Agent(
        name="Stock Research Agent",
        model=OpenAIChat(id="gpt-4o"),
        tools=[
            get_stock_price_data,
            get_stock_news_sentiment,
            get_fundamental_health,
            get_company_financials,
            get_earnings_history,
            get_insider_transactions,
            get_market_sentiment,
        ],
        instructions=[
            "You are a comprehensive financial research assistant.",
            "When given a ticker, use the available tools to gather detailed financial data including:",
            "  - Recent price trends and trading volume",
            "  - News sentiment and market trends",
            "  - Fundamental health metrics (debt ratios, liquidity)",
            "  - Company financials (revenue, profit margins, P/E ratio)",
            "  - Earnings history and performance vs. estimates",
            "  - Insider trading activity (executive confidence signals)",
            "  - Market sentiment and analyst recommendations",
            "Then produce a comprehensive markdown report with sections: Overview, Valuation, Financials, Earnings, Insider Activity, Market Sentiment, and Conclusion.",
            "Be factual and data-driven. Highlight both strengths and risks. Do not make strong investment recommendations without clear evidence.",
            "Export the final report as PDF when done."
        ],
        markdown=True,
    )


def perform_local_analysis(ticker: str) -> None:
    """Run all tools directly and assemble a markdown + PDF local report."""
    # Pull all source data first so every section uses the same snapshot window.
    price_summary = _call_tool(get_stock_price_data, ticker)
    news_summary = _call_tool(get_stock_news_sentiment, ticker)
    health_summary = _call_tool(get_fundamental_health, ticker)
    financials_summary = _call_tool(get_company_financials, ticker)
    earnings_summary = _call_tool(get_earnings_history, ticker)
    insider_summary = _call_tool(get_insider_transactions, ticker)
    sentiment_summary = _call_tool(get_market_sentiment, ticker)

    # Layout alternates between raw tool output and beginner-friendly interpretation.
    md_lines = [
        f"# {ticker} — Quick Local Analysis",
        "",
        "## Overview",
        f"- Ticker: {ticker}",
        "",
        "## Price Performance",
        price_summary,
        "",
        "### Price Interpretation",
        _interpret_price(price_summary),
        "",
        "## News and Sentiment",
        news_summary,
        "",
        "## Fundamental Health",
        health_summary,
        "",
        "### Fundamentals Interpretation",
        _interpret_health(health_summary),
        "",
        "## Company Financials",
        financials_summary,
        "",
        "### Financials Interpretation",
        _interpret_financials(financials_summary),
        "",
        "## Earnings History",
        earnings_summary,
        "",
        "### Earnings Interpretation",
        _interpret_earnings(earnings_summary),
        "",
        "## Insider Transactions",
        insider_summary,
        "",
        "### Insider Interpretation",
        _interpret_insider(insider_summary),
        "",
        "## Market Sentiment",
        sentiment_summary,
        "",
        "### Sentiment Interpretation",
        _interpret_sentiment(sentiment_summary),
        "",
        "## Conclusion",
        "This report was generated locally without an LLM. It includes direct financial metrics and beginner-friendly commentary.",
    ]

    report_text = "\n".join(md_lines)
    print(report_text)

    pdf_file = _export_to_pdf(report_text, ticker)
    if pdf_file:
        print(f"\n✓ Report exported to: {pdf_file}")


def main() -> None:
    """CLI entrypoint with environment-controlled model selection and fallback."""
    if len(sys.argv) > 1:
        ticker = sys.argv[1].strip().upper()
    else:
        ticker = input("Enter a stock ticker (for example AAPL): ").strip().upper()

    # Local/mock mode: call the tools directly and print a concise markdown report
    use_mock = os.getenv("USE_MOCK_MODEL", "").lower() in ("1", "true", "yes")
    if use_mock:
        perform_local_analysis(ticker)
        return

    # Google AI Studio mode: use Google GenAI if requested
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
            price_summary = _call_tool(get_stock_price_data, ticker)
            news_summary = _call_tool(get_stock_news_sentiment, ticker)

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
                # Export to PDF if requested
                pdf_file = _export_to_pdf(text, ticker)
                if pdf_file:
                    print(f"\n✓ Report exported to: {pdf_file}")
        except Exception as exc:
            print("ERROR calling Google GenAI:", exc)
        return

    agent = build_agent()
    prompt = (
        f"Analyze {ticker}. Use the available tools to get recent price data and relevant news/sentiment, "
        "and then return a clean markdown summary report."
    )
    try:
        agent.print_response(prompt)
    except Exception as exc:
        print("ERROR in LLM agent run:", exc)
        print("Falling back to local analysis.")
        perform_local_analysis(ticker)


if __name__ == "__main__":
    main()
