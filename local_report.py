"""Deterministic local report pipeline (no LLM required).

This module calls each data tool directly, applies rule-based interpretation,
then combines raw outputs + commentary into a markdown-style report.
"""
from utils import call_tool, parse_numeric
from report_export import export_to_pdf
from skills import (
    get_stock_price_data,
    get_stock_news_sentiment,
    get_fundamental_health,
    get_company_financials,
    get_earnings_history,
    get_insider_transactions,
    get_market_sentiment,
)


def _extract_metric_values(price_summary: str, health_summary: str, financials_summary: str) -> dict[str, float | None]:
    """Parse scoring metrics from tool summaries used in the health matrix."""
    change = None
    debt = None
    quick = None
    current = None
    margin = None

    for line in price_summary.splitlines():
        if "Change:" in line:
            change = parse_numeric(line)

    for line in health_summary.splitlines():
        if "Debt-to-Equity" in line:
            debt = parse_numeric(line)
        elif "Quick Ratio" in line:
            quick = parse_numeric(line)
        elif "Current Ratio" in line:
            current = parse_numeric(line)

    for line in financials_summary.splitlines():
        if "Profit Margin" in line:
            margin = parse_numeric(line)

    return {
        "price_change": change,
        "debt_to_equity": debt,
        "quick_ratio": quick,
        "current_ratio": current,
        "profit_margin": margin,
    }


def _format_metric_value(value: float | None, suffix: str = "") -> str:
    """Return a display value for audit rows, or Unavailable when missing."""
    if value is None:
        return "Unavailable"
    return f"{value:+.2f}{suffix}" if suffix == "%" and value != 0 else f"{value:.2f}{suffix}"


def _build_scoring_audit(metric_values: dict[str, float | None]) -> tuple[list[str], int, int, int]:
    """Build audit trail lines and return (lines, ok_signals, alert_signals, total_checks)."""
    metric_specs = [
        {
            "name": "Price Change",
            "key": "price_change",
            "suffix": "%",
            "rule": "Must be > -2.0% to Pass",
            "flag_reason": "Significant price drop observed",
            "is_pass": lambda v: v > -2.0,
        },
        {
            "name": "Debt-to-Equity",
            "key": "debt_to_equity",
            "suffix": "",
            "rule": "Must be < 100 to Pass",
            "flag_reason": "High financial leverage",
            "is_pass": lambda v: v < 100,
        },
        {
            "name": "Quick Ratio",
            "key": "quick_ratio",
            "suffix": "",
            "rule": "Must be >= 1.0 to Pass",
            "flag_reason": "Short-term liquidity pressure",
            "is_pass": lambda v: v >= 1.0,
        },
        {
            "name": "Current Ratio",
            "key": "current_ratio",
            "suffix": "",
            "rule": "Must be >= 1.5 to Pass",
            "flag_reason": "Weak working capital",
            "is_pass": lambda v: v >= 1.5,
        },
        {
            "name": "Profit Margin",
            "key": "profit_margin",
            "suffix": "%",
            "rule": "Must be >= 10.0% to Pass",
            "flag_reason": "Slim profit margins",
            "is_pass": lambda v: v >= 10.0,
        },
    ]

    ok_signals = 0
    alert_signals = 0
    total_checks = 0
    audit_lines = ["### Audit Trail"]

    for spec in metric_specs:
        value = metric_values.get(spec["key"])
        display_value = _format_metric_value(value, spec["suffix"])

        if value is None:
            status = "⚪ UNKNOWN"
            note = "Metric unavailable/unparseable; excluded from health-score denominator."
        else:
            total_checks += 1
            if spec["is_pass"](value):
                ok_signals += 1
                status = "🟢 PASS"
                note = "Threshold satisfied."
            else:
                alert_signals += 1
                status = "🔴 FLAGGED"
                note = spec["flag_reason"]

        audit_lines.extend(
            [
                f"- **Metric:** {spec['name']}",
                f"  - **Live Parsed Value:** {display_value}",
                f"  - **Target Threshold Rule:** {spec['rule']}",
                f"  - **Final Status:** {status}",
                f"  - **Notes:** {note}",
            ]
        )

    return audit_lines, ok_signals, alert_signals, total_checks


def interpret_price(price_summary: str, score_tracker: dict[str, int] | None = None) -> str:
    """Convert raw 5-day price summary text into plain-English momentum notes."""
    lines = ["• ", ""]
    change = None
    volume = None
    
    for line in price_summary.splitlines():
        if "Change:" in line:
            change = parse_numeric(line)
        elif "Latest volume:" in line:
            volume = parse_numeric(line)
    
    if change is not None:
        if score_tracker is not None:
            score_tracker["total_checks"] += 1
            if change > 0:
                score_tracker["ok_signals"] += 1
            elif change < -2:
                score_tracker["alert_signals"] += 1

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


def interpret_health(health_summary: str, score_tracker: dict[str, int] | None = None) -> str:
    """Explain leverage/liquidity signals from fundamental health output."""
    lines = ["• ", ""]
    debt, quick, current = None, None, None
    
    for line in health_summary.splitlines():
        if "Debt-to-Equity" in line:
            debt = parse_numeric(line)
        elif "Quick Ratio" in line:
            quick = parse_numeric(line)
        elif "Current Ratio" in line:
            current = parse_numeric(line)
    
    if debt is None and quick is None and current is None:
        return "• No financial health data available."
    
    if debt is not None:
        if score_tracker is not None:
            score_tracker["total_checks"] += 1
            if debt < 100:
                score_tracker["ok_signals"] += 1
            else:
                score_tracker["alert_signals"] += 1

        if debt < 50:
            lines.append(f"**Debt-to-Equity {debt:.1f}:** Very conservative — low financial risk.")
        elif debt < 100:
            lines.append(f"**Debt-to-Equity {debt:.1f}:** Moderate — balanced leverage.")
        else:
            lines.append(f"**Debt-to-Equity {debt:.1f}:** High leverage — elevated financial risk.")
    
    if quick is not None:
        if score_tracker is not None:
            score_tracker["total_checks"] += 1
            if quick >= 1:
                score_tracker["ok_signals"] += 1
            else:
                score_tracker["alert_signals"] += 1

        if quick >= 1.5:
            lines.append(f"**Quick Ratio {quick:.2f}:** Excellent — strong ability to pay short-term obligations.")
        elif quick >= 1.0:
            lines.append(f"**Quick Ratio {quick:.2f}:** Adequate — can cover near-term liabilities.")
        else:
            lines.append(f"**Quick Ratio {quick:.2f}:** Weak — potential liquidity concerns.")
    
    if current is not None:
        if score_tracker is not None:
            score_tracker["total_checks"] += 1
            if current >= 1.5:
                score_tracker["ok_signals"] += 1
            else:
                score_tracker["alert_signals"] += 1

        if current >= 2.0:
            lines.append(f"**Current Ratio {current:.2f}:** Very strong — excellent working capital position.")
        elif current >= 1.5:
            lines.append(f"**Current Ratio {current:.2f}:** Healthy — good buffer for operations.")
        else:
            lines.append(f"**Current Ratio {current:.2f}:** Tight — limited working capital cushion.")
    
    return "\n".join(lines)


def interpret_financials(financials_summary: str, score_tracker: dict[str, int] | None = None) -> str:
    """Classify margin and valuation metrics into readable categories."""
    lines = ["• ", ""]
    margin, pe = None, None
    
    for line in financials_summary.splitlines():
        if "Profit Margin" in line:
            margin = parse_numeric(line)
        elif "Trailing P/E" in line:
            pe = parse_numeric(line)
    
    if margin is None and pe is None:
        return "• No financials interpretation available."
    
    if margin is not None:
        if score_tracker is not None:
            score_tracker["total_checks"] += 1
            if margin >= 10:
                score_tracker["ok_signals"] += 1
            else:
                score_tracker["alert_signals"] += 1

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


def interpret_earnings(earnings_summary: str) -> str:
    """Summarize recent earnings surprise trend (beats vs misses)."""
    surprise_count, positive_surprise, negative_surprise = 0, 0, 0
    
    for line in earnings_summary.splitlines():
        if "Surprise:" in line:
            surprise_count += 1
            val = parse_numeric(line)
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


def interpret_insider(insider_summary: str) -> str:
    """Turn insider buy/sell mentions into a confidence-oriented summary."""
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


def interpret_sentiment(sentiment_summary: str) -> str:
    """Interpret recommendation + upside data into concise sentiment notes."""
    rec_line, upside, analyst_count = None, None, None
    
    for line in sentiment_summary.splitlines():
        if "Overall Recommendation" in line:
            rec_line = line
        elif "Upside Potential" in line:
            upside = parse_numeric(line)
        elif "Number of Analysts" in line:
            analyst_count = parse_numeric(line)
    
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


def perform_local_analysis(ticker: str) -> None:
    """Run the end-to-end local workflow and optionally export a PDF.

    Steps:
    1. Fetch raw summaries from each tool.
    2. Generate interpretation blocks for each section.
    3. Compose a markdown-like report and print it.
    4. Export the same report text to PDF.
    """
    # Tracking variables for automated health scoring matrix.
    ok_signals = 0
    alert_signals = 0

    # Gather raw data snapshots for each analysis dimension.
    price_summary = call_tool(get_stock_price_data, ticker)
    news_summary = call_tool(get_stock_news_sentiment, ticker)
    health_summary = call_tool(get_fundamental_health, ticker)
    financials_summary = call_tool(get_company_financials, ticker)
    earnings_summary = call_tool(get_earnings_history, ticker)
    insider_summary = call_tool(get_insider_transactions, ticker)
    sentiment_summary = call_tool(get_market_sentiment, ticker)

    price_interpretation = interpret_price(price_summary)
    health_interpretation = interpret_health(health_summary)
    financials_interpretation = interpret_financials(financials_summary)

    metric_values = _extract_metric_values(price_summary, health_summary, financials_summary)
    audit_lines, ok_signals, alert_signals, total_checks = _build_scoring_audit(metric_values)
    pass_rate = (ok_signals / total_checks) * 100 if total_checks else 0.0

    comments = [
        f"### 📊 Automated Scoring Matrix: {pass_rate:.1f}% Pass Rate ({ok_signals}/{total_checks} Indicators Healthy)"
    ]

    # Report template: raw evidence first, human-readable interpretation second.
    md_lines = [
        f"# {ticker} — Quick Local Analysis",
        "",
        "## Overview",
        f"- Ticker: {ticker}",
        f"- Alerts triggered: {alert_signals}",
        "",
        comments[0],
        "",
        *audit_lines,
        "",
        "## Price Performance",
        price_summary,
        "",
        "### Price Interpretation",
        price_interpretation,
        "",
        "## News and Sentiment",
        news_summary,
        "",
        "## Fundamental Health",
        health_summary,
        "",
        "### Fundamentals Interpretation",
        health_interpretation,
        "",
        "## Company Financials",
        financials_summary,
        "",
        "### Financials Interpretation",
        financials_interpretation,
        "",
        "## Earnings History",
        earnings_summary,
        "",
        "### Earnings Interpretation",
        interpret_earnings(earnings_summary),
        "",
        "## Insider Transactions",
        insider_summary,
        "",
        "### Insider Interpretation",
        interpret_insider(insider_summary),
        "",
        "## Market Sentiment",
        sentiment_summary,
        "",
        "### Sentiment Interpretation",
        interpret_sentiment(sentiment_summary),
        "",
        "## Conclusion",
        "This report was generated locally without an LLM. It includes direct financial metrics and beginner-friendly commentary.",
    ]

    report_text = "\n".join(md_lines)
    print(report_text)

    pdf_file = export_to_pdf(report_text, ticker)
    if pdf_file:
        print(f"\n✓ Report exported to: {pdf_file}")
