@echo off
cd /d "%~dp0"
echo Starting QR Scan Log at http://localhost:5000 ...
python web_scanner.py
if %errorlevel% neq 0 (
    echo.
    echo Exited with error code %errorlevel%.
    pause
)
