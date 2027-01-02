# Stock Agent

## Quick start (Windows)

Run this from the repository folder in PowerShell:

```powershell
.\run.bat AAPL
```

The first run creates a local `.venv` and installs the dependencies. Later runs
reuse it. Omit the ticker to be prompted:

```powershell
.\run.bat
```

The launcher defaults to local analysis, which does not require an LLM API key.
It fetches market data from yfinance and recent company news from Finnhub.
Set a Finnhub API key in the same PowerShell window to enable company news:

```powershell
$env:FINNHUB_API_KEY = "your-key"
.\run.bat AAPL
```

Finnhub's company-news endpoint provides news articles but not sentiment scores.

## Optional LLM modes

Set the environment variables in the same PowerShell window before launching.

Google Gemini:

```powershell
$env:USE_MOCK_MODEL = "0"
$env:USE_GOOGLE_MODEL = "1"
$env:GOOGLE_API_KEY = "your-key"
.\run.bat AAPL
```

Agno with OpenAI:

```powershell
$env:USE_MOCK_MODEL = "0"
$env:USE_GOOGLE_MODEL = "0"
$env:OPENAI_API_KEY = "your-key"
.\run.bat AAPL
```

Reports are written under `reports/<TICKER>/`. To refresh dependencies after
changing `requirements.txt`, delete `.venv\.requirements-installed` and run the
launcher again.
