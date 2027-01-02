@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: Could not create the virtual environment. Install Python 3 and try again.
        exit /b 1
    )
)

if not exist ".venv\.requirements-installed" (
    echo Installing dependencies...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo ERROR: Dependency installation failed.
        exit /b 1
    )
    type nul > ".venv\.requirements-installed"
)

if not defined USE_MOCK_MODEL if not defined USE_GOOGLE_MODEL set "USE_MOCK_MODEL=1"

".venv\Scripts\python.exe" main.py %*
exit /b %ERRORLEVEL%
