Set-Location $PSScriptRoot

$Py = if ($env:PY) {
    $env:PY
} elseif (Test-Path ".\.venv\Scripts\python.exe") {
    ".\.venv\Scripts\python.exe"
} else {
    "python"
}

function Invoke-Cli {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$CliArgs)
    Write-Host ""
    Write-Host "`$ python cli.py $($CliArgs -join ' ')" -ForegroundColor Cyan
    & $Py cli.py @CliArgs
}

function Write-Step {
    param([string]$Title)
    Write-Host ""
    Write-Host "================ $Title" -ForegroundColor Yellow
}

Write-Step "Czysty stan";      Invoke-Cli deploy
Write-Step "T1 ISSUE";         Invoke-Cli issue alice "Matrix" --alias A1
Write-Step "T2 owner";         Invoke-Cli owner A1
Write-Step "T3 transfer";      Invoke-Cli transfer A1 bob --as alice
Write-Step "T4 cudzy transfer"; Invoke-Cli transfer A1 charlie --as charlie
Write-Step "T5 redeem";        Invoke-Cli redeem A1 --as bob
Write-Step "T6 ponownie";      Invoke-Cli redeem A1 --as bob
                               Invoke-Cli transfer A1 charlie --as bob
Write-Step "T7 podpisy";       Invoke-Cli issue alice "Incepcja" --alias A2
                               Invoke-Cli transfer A2 bob --unsigned
                               Invoke-Cli transfer A2 bob --as bob
                               Invoke-Cli transfer A2 bob --as alice --save data/t7_operation.json
Write-Step "T8 replay";        Invoke-Cli submit data/t7_operation.json
Write-Step "T9 historia";      Invoke-Cli issue alice "Diuna" --alias A3
                               Invoke-Cli transfer A3 bob --as alice
                               Invoke-Cli transfer A3 charlie --as bob
                               Invoke-Cli redeem A3 --as charlie
                               Invoke-Cli history A3

Write-Step "T10 weryfikacja"
$aliases = Get-Content -Raw "data/aliases.json" | ConvertFrom-Json
$A3 = $aliases.aliases.A3
Write-Host ""
Write-Host "`$ python verify.py $A3 --expect-owner charlie --expect-status REDEEMED" -ForegroundColor Cyan
& $Py verify.py $A3 --expect-owner charlie --expect-status REDEEMED
