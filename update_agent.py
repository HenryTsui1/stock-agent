#!/usr/bin/env python3
"""One-off maintenance script that rewrites `perform_local_analysis` in agent.py.

This file is not part of runtime application logic. It performs a static string
replacement to migrate one function implementation to a newer version.
"""

with open('agent.py', 'r') as f:
    content = f.read()

old_perform_local = '''def perform_local_analysis(ticker: str) -> None:
    price_summary = _call_tool(get_stock_price_data, ticker)
    news_summary = _call_tool(get_stock_news_sentiment, ticker)
    health_summary = _call_tool(get_fundamental_health, ticker)
    financials_summary = _call_tool(get_company_financials, ticker)
    earnings_summary = _call_tool(get_earnings_history, ticker)
    insider_summary = _call_tool(get_insider_transactions, ticker)
    sentiment_summary = _call_tool(get_market_sentiment, ticker)

    summary_commentary = _section_commentary(
        price_summary,
        health_summary,
        financials_summary,
        earnings_summary,
        insider_summary,
        sentiment_summary,
    )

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
        "- This section explains whether the recent short-term price movement is positive or negative, and what it means for momentum.",
        "",
        "## News and Sentiment",
        news_summary,
        "",
        "### News Interpretation",
        "- This section summarizes whether recent headlines are generally bullish, bearish, or neutral.",
        "",
        "## Fundamental Health",
        health_summary,
        "",
        "### Fundamentals Interpretation",
        "- This section explains how leverage and liquidity metrics signal financial stability.",
        "",
        "## Company Financials",
        financials_summary,
        "",
        "### Financials Interpretation",
        "- This section interprets the company's revenue, profit margins, and valuation.",
        "",
        "## Earnings History",
        earnings_summary,
        "",
        "### Earnings Interpretation",
        "- This section explains whether recent EPS results beat or missed estimates.",
        "",
        "## Insider Transactions",
        insider_summary,
        "",
        "### Insider Interpretation",
        "- This section helps beginners understand whether insider buying or selling is a confidence signal.",
        "",
        "## Market Sentiment",
        sentiment_summary,
        "",
        "### Sentiment Interpretation",
        "- This section summarizes analyst recommendations and upside potential.",
        "",
        summary_commentary,
        "",
        "## Conclusion",
        "This report was generated locally without an LLM. It includes direct financial metrics and expert-friendly commentary.",
    ]

    report_text = "\\n".join(md_lines)
    print(report_text)

    pdf_file = _export_to_pdf(report_text, ticker)
    if pdf_file:
        print(f"\\n✓ Report exported to: {pdf_file}")'''

new_perform_local = '''def perform_local_analysis(ticker: str) -> None:
    price_summary = _call_tool(get_stock_price_data, ticker)
    news_summary = _call_tool(get_stock_news_sentiment, ticker)
    health_summary = _call_tool(get_fundamental_health, ticker)
    financials_summary = _call_tool(get_company_financials, ticker)
    earnings_summary = _call_tool(get_earnings_history, ticker)
    insider_summary = _call_tool(get_insider_transactions, ticker)
    sentiment_summary = _call_tool(get_market_sentiment, ticker)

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

    report_text = "\\n".join(md_lines)
    print(report_text)

    pdf_file = _export_to_pdf(report_text, ticker)
    if pdf_file:
        print(f"\\n✓ Report exported to: {pdf_file}")'''

# Replace only when the exact old function body is present.
if old_perform_local in content:
    content = content.replace(old_perform_local, new_perform_local)
    with open('agent.py', 'w') as f:
        f.write(content)
    print("✓ Successfully updated perform_local_analysis function!")
else:
    print("ERROR: Could not find old function. String matching may have whitespace differences.")
    print("Trying character-by-character comparison...")
    
    # Try to find the function boundaries
    import_idx = content.find('def perform_local_analysis')
    if import_idx >= 0:
        print(f"Found function at character position {import_idx}")
        # Print a snippet around it
        start = max(0, import_idx - 100)
        end = min(len(content), import_idx + 200)
        print(f"Snippet: {repr(content[start:end])}")
