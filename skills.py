"""Tool layer for fetching stock data from external providers.

Each function is decorated with `@tool` so Agno agents can invoke it.
The same functions can also be called directly from local workflows.
"""

import os
from datetime import date, timedelta

import requests
import yfinance as yf
from agno.tools import tool


@tool("Get recent stock price data for a ticker using yfinance")
def get_stock_price_data(ticker: str) -> str:
    """Fetch recent OHLCV price data for a ticker and return a compact summary."""
    ticker = ticker.strip().upper()

    try:
        # Pull short-horizon daily candles for a quick trend snapshot.
        history = yf.Ticker(ticker).history(period="5d", interval="1d")
        if history.empty:
            return f"No price data found for {ticker}."

        first = history.iloc[0]
        last = history.iloc[-1]
        change_pct = ((last["Close"] - first["Close"]) / first["Close"]) * 100

        return (
            f"{ticker} recent price summary:\n"
            f"- Period: {first.name.date()} to {last.name.date()}\n"
            f"- Start close: {first['Close']:.2f}\n"
            f"- Last close: {last['Close']:.2f}\n"
            f"- Change: {change_pct:.2f}%\n"
            f"- Latest volume: {int(last['Volume']):,}"
        )
    except Exception as exc:
        return f"Error fetching price data for {ticker}: {exc}"


@tool("Get recent company news for a stock using Finnhub")
def get_stock_news_sentiment(ticker: str) -> str:
    """Fetch recent Finnhub company news; Finnhub does not provide sentiment scores here."""
    ticker = ticker.strip().upper()
    api_key = os.getenv("FINNHUB_API_KEY")
    if not api_key:
        return "Error: FINNHUB_API_KEY is not configured."

    try:
        end_date = date.today()
        start_date = end_date - timedelta(days=7)
        response = requests.get(
            "https://finnhub.io/api/v1/company-news",
            params={
                "symbol": ticker,
                "from": start_date.isoformat(),
                "to": end_date.isoformat(),
                "token": api_key,
            },
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()

        if isinstance(payload, dict) and payload.get("error"):
            return f"Finnhub error fetching news for {ticker}: {payload['error']}"
        if not isinstance(payload, list):
            return f"Error fetching news for {ticker}: unexpected response from Finnhub."
        if not payload:
            return f"No recent news found for {ticker}."

        lines = [
            f"{ticker} recent news (Finnhub does not provide sentiment scores):"
        ]

        for item in payload[:5]:
            title = item.get("headline", "Untitled")
            summary = item.get("summary", "No summary")
            source = item.get("source", "Unknown source")
            timestamp = item.get("datetime")
            published = (
                date.fromtimestamp(timestamp).isoformat()
                if isinstance(timestamp, (int, float))
                else "date unavailable"
            )
            lines.append(f"- {title} | {source} | {published}")
            lines.append(f"  {summary}")
            if item.get("url"):
                lines.append(f"  {item['url']}")

        return "\n".join(lines)
    except Exception as exc:
        return f"Error fetching news and sentiment for {ticker}: {exc}"


@tool("Get fundamental health metrics (debt-to-equity, quick ratio, current ratio)")
def get_fundamental_health(ticker: str) -> str:
    """Fetch fundamental financial health metrics for a ticker.
    
    Returns key ratios including debt-to-equity ratio, quick ratio, and current ratio
    to assess the company's financial stability and liquidity.
    """
    ticker = ticker.strip().upper()
    
    try:
        # `info` provides commonly used point-in-time company ratios.
        tick = yf.Ticker(ticker)
        info = tick.info
        
        debt_to_equity = info.get("debtToEquity", "N/A")
        quick_ratio = info.get("quickRatio", "N/A")
        current_ratio = info.get("currentRatio", "N/A")
        
        if debt_to_equity == "N/A" and quick_ratio == "N/A" and current_ratio == "N/A":
            return f"No fundamental health data available for {ticker}."
        
        lines = [f"{ticker} Fundamental Health Metrics:"]
        lines.append(f"- Debt-to-Equity Ratio: {debt_to_equity}")
        lines.append(f"- Quick Ratio: {quick_ratio}")
        lines.append(f"- Current Ratio: {current_ratio}")
        lines.append("\nInterpretation:")
        lines.append("  • Lower debt-to-equity = less financial risk")
        lines.append("  • Quick ratio > 1.0 = good short-term liquidity")
        lines.append("  • Current ratio > 1.5 = healthy working capital")
        
        return "\n".join(lines)
    except Exception as exc:
        return f"Error fetching fundamental health for {ticker}: {exc}"


@tool("Get company financials (revenue, net income, profit margins, P/E ratio)")
def get_company_financials(ticker: str) -> str:
    """Fetch key financial metrics for a company.
    
    Returns revenue, net income, profit margins, and trailing P/E ratio
    to evaluate profitability and valuation.
    """
    ticker = ticker.strip().upper()
    
    try:
        # Pull core profitability and valuation fields from ticker metadata.
        tick = yf.Ticker(ticker)
        info = tick.info
        
        revenue = info.get("totalRevenue", "N/A")
        net_income = info.get("netIncomeToCommon", "N/A")
        profit_margin = info.get("profitMargins", "N/A")
        trailing_pe = info.get("trailingPE", "N/A")
        market_cap = info.get("marketCap", "N/A")
        
        lines = [f"{ticker} Company Financials:"]
        if revenue != "N/A":
            lines.append(f"- Total Revenue: ${revenue:,.0f}" if isinstance(revenue, (int, float)) else f"- Total Revenue: {revenue}")
        if net_income != "N/A":
            lines.append(f"- Net Income: ${net_income:,.0f}" if isinstance(net_income, (int, float)) else f"- Net Income: {net_income}")
        if profit_margin != "N/A":
            pm_pct = profit_margin * 100 if isinstance(profit_margin, (int, float)) else profit_margin
            lines.append(f"- Profit Margin: {pm_pct:.2f}%" if isinstance(pm_pct, float) else f"- Profit Margin: {pm_pct}")
        if trailing_pe != "N/A":
            lines.append(f"- Trailing P/E Ratio: {trailing_pe:.2f}" if isinstance(trailing_pe, float) else f"- Trailing P/E Ratio: {trailing_pe}")
        if market_cap != "N/A":
            lines.append(f"- Market Cap: ${market_cap:,.0f}" if isinstance(market_cap, (int, float)) else f"- Market Cap: {market_cap}")
        
        return "\n".join(lines) if len(lines) > 1 else f"No financial data available for {ticker}."
    except Exception as exc:
        return f"Error fetching company financials for {ticker}: {exc}"


@tool("Get earnings history (last 4 quarters with EPS estimates vs actual)")
def get_earnings_history(ticker: str) -> str:
    """Fetch recent quarterly earnings data for a ticker.
    
    Returns the last 4 quarters of earnings results showing estimated EPS
    versus actual EPS to track earnings surprises and trends.
    """
    ticker = ticker.strip().upper()
    
    try:
        # Use earnings dates table when available for estimate-vs-actual comparison.
        tick = yf.Ticker(ticker)
        info = tick.info
        
        lines = [f"{ticker} Earnings History (Last 4 Quarters):"]
        
        # Try to get earnings dates which includes estimates vs actuals
        try:
            earnings_dates = tick.earnings_dates
            if earnings_dates is not None and not earnings_dates.empty:
                # Take the last 4 rows
                recent = earnings_dates.tail(4).iloc[::-1]  # Reverse to show most recent last
                for idx, row in recent.iterrows():
                    date = idx.strftime("%Y-%m-%d")
                    eps_estimate = row.get("Estimate", "N/A")
                    eps_actual = row.get("Actual", "N/A")
                    lines.append(f"\n{date}:")
                    lines.append(f"  • EPS Estimate: {eps_estimate}")
                    lines.append(f"  • EPS Actual: {eps_actual}")
                    if eps_estimate != "N/A" and eps_actual != "N/A":
                        try:
                            surprise = float(eps_actual) - float(eps_estimate)
                            lines.append(f"  • Surprise: {surprise:+.2f}")
                        except:
                            pass
            else:
                lines.append("No recent earnings dates found.")
        except:
            lines.append("Earnings history data not available.")
        
        # Add forward EPS if available
        forward_eps = info.get("forwardEps", "N/A")
        if forward_eps != "N/A":
            lines.append(f"\n- Forward EPS (Next 12 months): {forward_eps}")
        
        return "\n".join(lines) if len(lines) > 1 else f"No earnings data available for {ticker}."
    except Exception as exc:
        return f"Error fetching earnings history for {ticker}: {exc}"


@tool("Get insider transactions (recent stock purchases/sales by company executives)")
def get_insider_transactions(ticker: str) -> str:
    """Fetch recent insider trading activity for a ticker.
    
    Returns recent stock purchases and sales by company executives and insiders,
    which can indicate confidence or concern about future performance.
    """
    ticker = ticker.strip().upper()
    
    try:
        # Insider transactions can be sparse depending on ticker coverage.
        tick = yf.Ticker(ticker)
        
        # Try to access insider transactions
        try:
            insiders = tick.insider_transactions
            if insiders is not None and not insiders.empty:
                lines = [f"{ticker} Recent Insider Transactions:"]
                recent = insiders.head(10)  # Show last 10 transactions
                
                for idx, row in recent.iterrows():
                    date = idx.strftime("%Y-%m-%d")
                    share = row.get("Shares", "N/A")
                    price = row.get("Value", "N/A")
                    transaction_type = row.get("Transaction", "N/A")
                    lines.append(f"\n{date}: {transaction_type}")
                    lines.append(f"  • Shares: {share:,}" if share != "N/A" else f"  • Shares: {share}")
                    lines.append(f"  • Value: ${price:,.0f}" if isinstance(price, (int, float)) else f"  • Value: {price}")
                
                return "\n".join(lines)
            else:
                return f"No insider transaction data available for {ticker}."
        except:
            return f"Insider transaction data not available for {ticker}."
    except Exception as exc:
        return f"Error fetching insider transactions for {ticker}: {exc}"


@tool("Get market sentiment (analyst ratings and institutional recommendations)")
def get_market_sentiment(ticker: str) -> str:
    """Fetch analyst recommendations and market sentiment for a ticker.
    
    Returns the count of analyst Buy/Hold/Sell ratings and recommendations
    to gauge institutional and professional investor sentiment.
    """
    ticker = ticker.strip().upper()
    
    try:
        # Analyst sentiment values are sourced from yfinance `info` fields.
        tick = yf.Ticker(ticker)
        info = tick.info
        
        lines = [f"{ticker} Market Sentiment:"]
        
        # Get recommendation counts if available
        recommendation_key = info.get("recommendationKey", "N/A")
        if recommendation_key != "N/A":
            lines.append(f"- Overall Recommendation: {recommendation_key.upper()}")
        
        # Try to get number of analysts
        number_of_analysts = info.get("numberOfAnalystOpinions", "N/A")
        if number_of_analysts != "N/A":
            lines.append(f"- Number of Analysts: {number_of_analysts}")
        
        # Get target price if available
        target_price = info.get("targetMeanPrice", "N/A")
        current_price = info.get("currentPrice", "N/A")
        if target_price != "N/A" and current_price != "N/A":
            try:
                upside = ((float(target_price) - float(current_price)) / float(current_price)) * 100
                lines.append(f"- Current Price: ${current_price:.2f}")
                lines.append(f"- Target Price (Mean): ${target_price:.2f}")
                lines.append(f"- Upside Potential: {upside:+.1f}%")
            except:
                pass
        
        # Get recommendation ratings breakdown if available
        strong_buy = info.get("strongBuy", "N/A")
        buy = info.get("buy", "N/A")
        hold = info.get("hold", "N/A")
        sell = info.get("sell", "N/A")
        strong_sell = info.get("strongSell", "N/A")
        
        if any(x != "N/A" for x in [strong_buy, buy, hold, sell, strong_sell]):
            lines.append("\n- Analyst Ratings Breakdown:")
            if strong_buy != "N/A": lines.append(f"  • Strong Buy: {strong_buy}")
            if buy != "N/A": lines.append(f"  • Buy: {buy}")
            if hold != "N/A": lines.append(f"  • Hold: {hold}")
            if sell != "N/A": lines.append(f"  • Sell: {sell}")
            if strong_sell != "N/A": lines.append(f"  • Strong Sell: {strong_sell}")
        
        return "\n".join(lines) if len(lines) > 1 else f"No market sentiment data available for {ticker}."
    except Exception as exc:
        return f"Error fetching market sentiment for {ticker}: {exc}"
