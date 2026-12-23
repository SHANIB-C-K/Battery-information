param(
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"

$AppName = "battery-info"
$InstallDir = Join-Path $env:LOCALAPPDATA "Programs\battery-info"
$ScriptTarget = Join-Path $InstallDir "battery_info.py"
$ShimTarget = Join-Path $InstallDir "battery-info.cmd"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$SourceFile = Join-Path $ScriptDir "battery_info.py"

function Remove-FromUserPath {
    param([string]$Dir)
    $current = [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not $current) { return }
    $parts = $current -split ";" | Where-Object { $_ -and ($_.TrimEnd("\") -ine $Dir.TrimEnd("\")) }
    [Environment]::SetEnvironmentVariable("Path", ($parts -join ";"), "User")
}

if ($Uninstall) {
    if (Test-Path $InstallDir) {
        Remove-Item -Recurse -Force $InstallDir
        Remove-FromUserPath -Dir $InstallDir
        Write-Host "Removed $AppName from $InstallDir" -ForegroundColor Green
    } else {
        Write-Host "$AppName is not installed at $InstallDir"
    }
    exit 0
}

# Find Python executable
$PythonCmd = $null
foreach ($candidate in @("python", "python3", "py")) {
    $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
    if ($cmd) {
        $PythonCmd = $candidate
        break
    }
}

if (-not $PythonCmd) {
    Write-Host "Error: Python 3.8+ is required. Install it from https://www.python.org/downloads/ or 'winget install Python.Python.3.12'." -ForegroundColor Red
    exit 1
}

if (-not (Test-Path $SourceFile)) {
    Write-Host "Error: battery_info.py not found in $ScriptDir" -ForegroundColor Red
    exit 1
}

# Check / install 'rich'
& $PythonCmd -c "import rich" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing required Python package 'rich'..." -ForegroundColor Cyan
    & $PythonCmd -m pip install --user "rich>=13.0.0"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Error: Failed to install 'rich'. Run '$PythonCmd -m pip install rich' manually." -ForegroundColor Red
        exit 1
    }
}

# Copy standalone script and create launcher shim
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
Copy-Item -Force $SourceFile $ScriptTarget

$ShimContent = @"
@echo off
$PythonCmd "%~dp0battery_info.py" %*
"@
Set-Content -Path $ShimTarget -Value $ShimContent -Encoding ASCII

# Add install directory to User PATH if missing
$UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
$NormalizedDir = $InstallDir.TrimEnd("\")
$ExistsInPath = $false
if ($UserPath) {
    foreach ($entry in ($UserPath -split ";")) {
        if ($entry.TrimEnd("\") -ieq $NormalizedDir) {
            $ExistsInPath = $true
            break
        }
    }
}

if (-not $ExistsInPath) {
    $NewPath = if ($UserPath) { "$UserPath;$InstallDir" } else { $InstallDir }
    [Environment]::SetEnvironmentVariable("Path", $NewPath, "User")
    Write-Host "Added $InstallDir to your User PATH." -ForegroundColor Yellow
    Write-Host "Restart your terminal to use '$AppName' from anywhere." -ForegroundColor Yellow
}

Write-Host "Installed $AppName to $InstallDir" -ForegroundColor Green
Write-Host "Run '$AppName' to launch the dashboard."
