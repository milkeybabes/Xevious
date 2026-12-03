@echo off
cd /d "%~dp0"
python -c "import pygame, PIL" >nul 2>&1
if errorlevel 1 (
    python -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
python game.py %*
if errorlevel 1 goto failed
exit /b 0
:failed
pause
exit /b 1
