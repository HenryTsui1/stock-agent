"""LLM agent wiring for stock analysis.

This module only configures the model + tool list + instructions.
Execution happens elsewhere (for example in `main.py`).
"""
from agno.agent import Agent
from agno.models.openai import OpenAIChat

from skills import (
    get_stock_price_data,
    get_stock_news_sentiment,
    get_fundamental_health,
    get_company_financials,
    get_earnings_history,
    get_insider_transactions,
    get_market_sentiment,
)


def build_agent() -> Agent:
    """Create and return a preconfigured Agno `Agent` for stock research.

    Returns:
        Agent: Tool-enabled assistant that can fetch market data and write a
        structured markdown report from that data.
    """
    return Agent(
        name="Stock Research Agent",
        model=OpenAIChat(id="gpt-4o"),
        # These functions are exposed to the LLM as callable tools.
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
            "Return the final report as Markdown; the application handles PDF export."
        ],
        markdown=True,
    )
