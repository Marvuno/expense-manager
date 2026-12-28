@echo off
setlocal
chcp 65001 >nul
title Expense Manager - Telegram
set PYTHONUTF8=1
cd /d "%~dp0System"
set PY=python
python --version >nul 2>&1 && goto ready
set PY=py
py --version >nul 2>&1 && goto ready
echo Python is not installed. Get it from python.org, then run this again.
pause
exit /b 1
:ready
%PY% -c "import tzdata" >nul 2>&1 || %PY% -m pip install -q tzdata
%PY% -m expense_manager.telegram_bot
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Telegram is off.
pause
exit /b 1
