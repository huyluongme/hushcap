<#
.SYNOPSIS
  Build the Windows release of hushcap: dist\hushcap\ and dist\hushcap-<version>-windows-x64.zip

.DESCRIPTION
  Uses a dedicated virtual environment (.venv-build) with only the runtime dependencies and the
  pinned PyInstaller, so the bundle contains nothing from your development environment.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1
#>
param(
    [string]$Python = "python"  # Python 3.9+ (64-bit) used to create the build environment
)
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root

function Invoke-Step([string]$Title, [scriptblock]$Action) {
    Write-Host "==> $Title" -ForegroundColor Cyan
    & $Action
    if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw "$Title failed (exit code $LASTEXITCODE)" }
}

$Venv = Join-Path $Root ".venv-build"
$Py = Join-Path $Venv "Scripts\python.exe"
$Version = (Select-String -Path "src\hushcap\__init__.py" -Pattern '__version__ = "([^"]+)"').Matches[0].Groups[1].Value

Invoke-Step "Create build environment" {
    if (-not (Test-Path $Py)) { & $Python -m venv $Venv }
    & $Py -m pip install --quiet --upgrade pip
    & $Py -m pip install --quiet ".[build]"
}

Invoke-Step "Bundle with PyInstaller" {
    & $Py -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyinstaller packaging\windows\hushcap.spec
}

Invoke-Step "Collect third-party licenses" {
    & $Py packaging\collect_licenses.py dist\hushcap
}

Invoke-Step "Smoke test" {
    $out = & dist\hushcap\hushcap-cli.exe --version
    if ($out -ne "hushcap $Version") { throw "unexpected --version output: $out" }
    Write-Host "    $out"
}

Invoke-Step "Check for user data" {
    # the app is portable: running dist\hushcap\hushcap.exe writes settings, models and transcripts
    # next to it, and none of that may end up in the release zip
    $userData = @("settings.json", "models", "transcripts") | Where-Object { Test-Path "dist\hushcap\$_" }
    if ($userData) { throw "dist\hushcap contains user data ($($userData -join ', ')); rebuild from scratch" }
}

$Zip = "dist\hushcap-$Version-windows-x64.zip"
Invoke-Step "Create $Zip" {
    if (Test-Path $Zip) { Remove-Item $Zip }
    Compress-Archive -Path dist\hushcap -DestinationPath $Zip -CompressionLevel Optimal
    $hash = (Get-FileHash $Zip -Algorithm SHA256).Hash.ToLower()
    # LF line ending and no BOM, so `sha256sum -c` works on Linux/macOS too (Set-Content writes CRLF)
    [IO.File]::WriteAllText((Join-Path $Root "$Zip.sha256"), "$hash  $(Split-Path $Zip -Leaf)`n",
        (New-Object Text.ASCIIEncoding))
    $mb = [math]::Round((Get-Item $Zip).Length / 1MB, 1)
    Write-Host "    $Zip ($mb MB)`n    sha256 $hash"
}
