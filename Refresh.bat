@echo off
setlocal
chcp 65001 >nul
title Expense Manager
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
%PY% -m expense_manager.refresh
if errorlevel 1 goto failed
%PY% -m expense_manager.telegram_bot --send
if errorlevel 1 pause
timeout /t 5 >nul
exit /b 0
:failed
echo.
echo The dashboard was not updated. The old one is still there.
pause
exit /b 1
