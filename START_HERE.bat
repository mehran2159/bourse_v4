@echo off
chcp 65001 > nul
title Bourse v3 - Menu
cd /d "%~dp0"

REM مسیر پایتون (این خط رو در صورت نیاز عوض کن)
set PYTHON_EXE=C:\Users\mohse\AppData\Local\Python\pythoncore-3.14-64\python.exe

if not exist "%PYTHON_EXE%" (
    echo [ERROR] Python not found at the path above.
    pause
    exit /b 1
)

echo [OK] Starting CLI Menu...
"%PYTHON_EXE%" interactive_menu.py

echo.
echo [INFO] Menu closed.
pause