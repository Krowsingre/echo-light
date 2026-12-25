# Builds packaging\out\Echo-Light-Setup.exe.
# Needs Inno Setup 6, and a Python that has requirements.txt and
# packaging\requirements-build.txt installed (.venv is used if it is there).
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$out = Join-Path $PSScriptRoot 'out'
Set-Location $root
New-Item -ItemType Directory -Force $out | Out-Null

$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { $python = 'python' }
$version = (Get-Content VERSION.txt -Raw).Trim() -replace '^v([\d.]+).*$', '$1'

function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with exit code $LASTEXITCODE" }
}

Invoke-Checked $python @('-c', "from PIL import Image; Image.open('assets/app_icon.png').convert('RGBA').save('packaging/out/echo_light.ico', sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])")
Invoke-Checked $python @('-m', 'PyInstaller', '--noconfirm', '--log-level', 'WARN', '--distpath', "$out\dist", '--workpath', "$out\work", 'packaging\echo_light.spec')

# The self-test has no console here; its exit code says whether the build is complete.
$check = Start-Process "$out\dist\Echo Light\Echo Light.exe" -ArgumentList '--self-test' -Wait -PassThru
if ($check.ExitCode -ne 0) { throw 'The built app failed its self-test.' }

Invoke-Checked "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" @('/Qp', "/DAppVersion=$version", 'packaging\installer.iss')
Get-Item "$out\Echo-Light-Setup.exe" | Select-Object FullName, Length
