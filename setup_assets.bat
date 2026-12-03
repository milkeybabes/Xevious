@echo off
cd /d "%~dp0"
python -c "import PIL" >nul 2>&1
if errorlevel 1 (
    python -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
if "%~1"=="" (
    python extract_assets.py xevious.zip xevious-main_2.zip
) else (
    python extract_assets.py %*
)
if errorlevel 1 goto failed
echo Assets ready. Original ZIPs can now be moved elsewhere.
exit /b 0
:failed
pause
exit /b 1
