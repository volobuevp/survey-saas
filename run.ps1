﻿$ErrorActionPreference = "Stop"
# Запуск одной командой или ярлыком: .\run.ps1
# Если сервис уже работает — просто открывает его в браузере.

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$url = "http://127.0.0.1:8000"
$python = Join-Path $root "venv\Scripts\python.exe"

function Test-ServicePort {
    param([string]$HostName = "127.0.0.1", [int]$Port = 8000)
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $client.Connect($HostName, $Port)
        $client.Close()
        return $true
    } catch {
        return $false
    }
}

if (Test-ServicePort) {
    Write-Host "Сервис уже запущен: $url" -ForegroundColor Green
    Start-Process $url
    exit 0
}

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

# Браузер открываем в фоне, когда сервер уже поднялся: иначе первый экран — ошибка соединения.
Start-Job -ScriptBlock {
    param($target)
    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 500
        try {
            $client = New-Object System.Net.Sockets.TcpClient
            $client.Connect("127.0.0.1", 8000)
            $client.Close()
            Start-Process $target
            break
        } catch { }
    }
} -ArgumentList $url | Out-Null

Write-Host "Сервис: $url   (документация API: /api/docs)" -ForegroundColor Green
Write-Host "Остановить: Ctrl+C в этом окне" -ForegroundColor DarkGray
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
