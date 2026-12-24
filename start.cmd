@echo off
rem Запуск сервиса двойным кликом. Кириллица в консоли — UTF-8.
chcp 65001 >nul
cd /d "%~dp0"
where powershell >nul 2>nul
if errorlevel 1 (
    echo PowerShell не найден.
    pause
    exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1"
if errorlevel 1 pause
