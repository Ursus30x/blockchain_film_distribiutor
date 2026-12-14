<#
.SYNOPSIS
    Resetuje stan projektu FilmAccess.

.DESCRIPTION
    Domyślnie:
      - usuwa katalog data\ (aliasy A1..A5 i zapisane operacje ops\*.json),
      - czyści CONTRACT_ADDRESS oraz DEPLOY_BLOCK w pliku .env (bez ruszania kluczy RPC i DEPLOYER_PRIVATE_KEY).

    Opcjonalne flagi:
      -Wallets  usuwa też portfele użytkowników (wallets\ lub WALLET_DIR z .env)
      -Deploy   od razu wdraża nowy, czysty kontrakt (python cli.py deploy)

.EXAMPLE
    .\reset.ps1
    .\reset.ps1 -Deploy
    .\reset.ps1 -Wallets -Deploy
#>
param(
    [switch]$Wallets,
    [switch]$Deploy
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$EnvFile = Join-Path $PSScriptRoot ".env"
$DataDir = Join-Path $PSScriptRoot "data"

# Odczytaj opcjonalny WALLET_DIR z .env (domyślnie .\wallets)
$WalletDir = Join-Path $PSScriptRoot "wallets"
if ($env:WALLET_DIR) {
    $WalletDir = $env:WALLET_DIR
} elseif (Test-Path $EnvFile) {
    $line = Get-Content $EnvFile | Where-Object { $_ -match '^\s*WALLET_DIR\s*=' } | Select-Object -First 1
    if ($line) {
        $val = ($line -split '=', 2)[1].Trim().Trim('"', "'")
        if ($val) { $WalletDir = $val }
    }
}

# 1. Usuń lokalny cache (aliasy i zapisane operacje)
if (Test-Path $DataDir) {
    Remove-Item -Recurse -Force $DataDir
    Write-Host "[OK] Usunięto $DataDir" -ForegroundColor Green
} else {
    Write-Host "[--] Brak katalogu data\ (już czysty)" -ForegroundColor DarkGray
}

# 2. Wyczyść CONTRACT_ADDRESS i DEPLOY_BLOCK w .env
if (Test-Path $EnvFile) {
    $lines = Get-Content $EnvFile
    $updated = foreach ($l in $lines) {
        if ($l -match '^\s*CONTRACT_ADDRESS\s*=') {
            "CONTRACT_ADDRESS="
        } elseif ($l -match '^\s*DEPLOY_BLOCK\s*=') {
            "DEPLOY_BLOCK="
        } else {
            $l
        }
    }
    Set-Content -Path $EnvFile -Value $updated -Encoding UTF8
    Write-Host "[OK] Wyczyszczono CONTRACT_ADDRESS i DEPLOY_BLOCK w .env" -ForegroundColor Green
} else {
    Write-Host "[!] Brak pliku .env - pomijam czyszczenie zmiennych" -ForegroundColor Yellow
}

# 3. Opcjonalnie usuń portfele użytkowników
if ($Wallets) {
    if (Test-Path $WalletDir) {
        Remove-Item -Recurse -Force $WalletDir
        Write-Host "[OK] Usunięto portfele: $WalletDir" -ForegroundColor Green
    } else {
        Write-Host "[--] Brak katalogu portfeli ($WalletDir)" -ForegroundColor DarkGray
    }
} else {
    Write-Host "[--] Portfele użytkowników zachowane (użyj -Wallets, żeby je też usunąć)" -ForegroundColor DarkGray
}

# 4. Opcjonalnie wdróż od razu świeży kontrakt
if ($Deploy) {
    $Py = if ($env:PY) {
        $env:PY
    } elseif (Test-Path ".\.venv\Scripts\python.exe") {
        ".\.venv\Scripts\python.exe"
    } else {
        "python"
    }
    Write-Host ""
    Write-Host "Wdrażanie nowego kontraktu..." -ForegroundColor Cyan
    & $Py cli.py deploy
} else {
    Write-Host ""
    Write-Host "Stan zresetowany. Aby zacząć od zera na łańcuchu, uruchom: python cli.py deploy" -ForegroundColor Cyan
}
