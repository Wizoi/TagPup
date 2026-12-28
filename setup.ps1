# setup.ps1
# Setup script for TagPup: makes .venv with uv and installs the locks, as GitHub's runs do
# (.github/workflows/tests.yml).
#   -Variant cu121   (default) torch with CUDA 12.1, for a machine with an NVIDIA card
#   -Variant cpu     for a machine without one
#   -DryRun          prints the commands and changes nothing
param(
    [ValidateSet("cu121", "cpu")]
    [string]$Variant = "cu121",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

# Run a native command; stop the script when it fails.
function Invoke-Step {
    param([string]$What, [string[]]$Command)
    if ($DryRun) {
        Write-Host ($Command -join " ")
        return
    }
    $program = $Command[0]
    $rest = @($Command | Select-Object -Skip 1)
    & $program @rest
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Setup stopped: $What failed (exit code $LASTEXITCODE). See uv's message above." -ForegroundColor Red
        exit 1
    }
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Setup stopped: uv is not on PATH. Install it with" -ForegroundColor Red
    Write-Host "    winget install --id astral-sh.uv"
    Write-Host "then open a new terminal and run setup.ps1 again."
    exit 1
}

Push-Location $PSScriptRoot
$testList = "locks/test.txt"
$withoutTorch = $null
try {
    $python = ".venv/Scripts/python.exe"
    # The index strategy is the locks' own (tools/lock_packages.py).
    $locked = @("--python", $python, "--require-hashes", "--index-strategy", "unsafe-best-match")

    if (Test-Path ".venv") {
        Write-Host "Keeping the .venv already here. It is synced to the locks: any package they do not list is removed." -ForegroundColor Yellow
    } else {
        Write-Host "Creating the virtual environment..." -ForegroundColor Cyan
        Invoke-Step "making .venv" @("uv", "venv", "--python", "3.11.9", ".venv")
    }

    Write-Host "Installing locks/$Variant.txt..." -ForegroundColor Cyan
    Invoke-Step "installing locks/$Variant.txt" (@("uv", "pip", "sync") + $locked + @("locks/$Variant.txt"))

    # locks/test.txt pins the CPU torch and torchvision (it is locked over locks/cpu.txt), so over another
    # variant it would replace the CUDA builds. There it is installed without those two; --no-deps because the
    # lock already lists every dependency.
    $extra = @()
    if ($Variant -ne "cpu") {
        $testList = "locks/test.txt without torch and torchvision"
        $withoutTorch = Join-Path ([IO.Path]::GetTempPath()) "tagpup-test-lock-$PID.txt"
        $skipping = $false
        $kept = foreach ($line in Get-Content "locks/test.txt") {
            if ($line -match "^\S") { $skipping = $line -match "^(torch|torchvision)==" }
            if (-not $skipping) { $line }
        }
        if (-not $DryRun) { Set-Content -Path $withoutTorch -Value $kept -Encoding ascii }
        $extra = @("--no-deps")
    }
    $testFile = if ($withoutTorch) { $withoutTorch } else { "locks/test.txt" }
    Write-Host "Installing $testList..." -ForegroundColor Cyan
    Invoke-Step "installing $testList" (@("uv", "pip", "install") + $locked + $extra + @("-r", $testFile))

    # There is no settings file to make: each library holds its own settings, and a new
    # library is made with the defaults (tagpup.services.settings).
    if (-not $DryRun -and -not (Test-Path "data")) {
        New-Item -ItemType Directory -Path "data" | Out-Null
        Write-Host "Created directory: data" -ForegroundColor Green
    }
} finally {
    if ($withoutTorch -and (Test-Path $withoutTorch)) { Remove-Item $withoutTorch }
    Pop-Location
}

if ($DryRun) {
    Write-Host "Dry run: nothing was changed." -ForegroundColor Yellow
} else {
    Write-Host "Setup complete!" -ForegroundColor Green
}
