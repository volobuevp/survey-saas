$ErrorActionPreference = "Stop"
# Запуск одной командой: .\run.ps1
# Открывает сервис на http://127.0.0.1:8000

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$python = Join-Path $root "venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "Виртуальное окружение не найдено. Создайте его:" -ForegroundColor Yellow
    Write-Host "  python -m venv venv"
    Write-Host "  .\venv\Scripts\python.exe -m pip install -r requirements.txt"
    exit 1
}

if (-not (Test-Path (Join-Path $root ".env"))) {
    Write-Host "Файл .env не найден — копирую из .env.example" -ForegroundColor Yellow
    Copy-Item (Join-Path $root ".env.example") (Join-Path $root ".env")
    $secret = & $python -c "import secrets; print(secrets.token_urlsafe(32))"
    (Get-Content (Join-Path $root ".env")) -replace "^SECRET_KEY=$", "SECRET_KEY=$secret" |
        Set-Content (Join-Path $root ".env") -Encoding utf8
}

$env:PYTHONUTF8 = "1"
Write-Host "Сервис: http://127.0.0.1:8000  (документация API: /api/docs)" -ForegroundColor Green
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
