[CmdletBinding()]
param(
    [switch]$CheckOnly
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$venvPython = Join-Path $root ".venv\Scripts\python.exe"

function Test-Python312 {
    param([string]$Path)
    if (-not $Path -or -not (Test-Path -LiteralPath $Path)) { return $false }
    try {
        & $Path -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)" 2>$null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

function Find-Python {
    $candidates = New-Object System.Collections.Generic.List[string]
    $candidates.Add($venvPython)

    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
        $out = & py -3.12 -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $out) { $candidates.Add($out.Trim()) }
    }

    $python = Get-Command python -ErrorAction SilentlyContinue
    if ($python) { $candidates.Add($python.Source) }

    $candidates.Add((Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"))
    $candidates.Add((Join-Path $env:ProgramFiles "Python312\python.exe"))
    if (${env:ProgramFiles(x86)}) {
        $candidates.Add((Join-Path ${env:ProgramFiles(x86)} "Python312\python.exe"))
    }

    foreach ($candidate in $candidates) {
        if (Test-Python312 $candidate) { return $candidate }
    }
    return $null
}

function Install-Python {
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        Write-Host "[bootstrap] Python 3.12 not found; trying winget ..."
        & winget install --id Python.Python.3.12 -e --scope user --accept-package-agreements --accept-source-agreements --silent
        $found = Find-Python
        if ($found) { return $found }
    }

    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $url = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe"
    $installer = Join-Path $env:TEMP "python-3.12.10-amd64.exe"
    Write-Host "[bootstrap] Downloading Python 3.12 from python.org ..."
    Invoke-WebRequest -Uri $url -OutFile $installer -UseBasicParsing

    $signature = Get-AuthenticodeSignature -FilePath $installer
    if ($signature.Status -ne "Valid") {
        throw "Python installer signature check failed: $($signature.Status)"
    }

    Write-Host "[bootstrap] Installing Python 3.12 for the current user ..."
    $process = Start-Process -FilePath $installer `
        -ArgumentList "/quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_test=0 SimpleInstall=1" `
        -Wait -PassThru
    if ($process.ExitCode -ne 0 -and $process.ExitCode -ne 3010) {
        throw "Python installer exited with code $($process.ExitCode)"
    }

    return Find-Python
}

$python = Find-Python
if (-not $python) {
    $python = Install-Python
}
if (-not $python) {
    throw "Python 3.12 installation could not be completed."
}

Write-Host "[bootstrap] Python: $python"
if ($CheckOnly) { exit 0 }

if (-not (Test-Path -LiteralPath $venvPython)) {
    Write-Host "[bootstrap] Creating .venv ..."
    & $python -m venv .venv
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to create .venv"
    }
}

exit 0
