# pixcheck installer for Windows PowerShell (5.1+) and PowerShell 7.
# macOS / Linux / Git Bash: use install.sh instead.
#
#   irm https://raw.githubusercontent.com/KaliforniaGator/pixcheck/main/install.ps1 | iex
#   & ([scriptblock]::Create((irm https://raw.githubusercontent.com/KaliforniaGator/pixcheck/main/install.ps1))) -Project
#   .\install.ps1 [-Dir PATH | -Project] [-Uninstall]
#
#   -Dir PATH    install into PATH instead of ~\.claude\skills\pixcheck
#   -Project     install into .\.claude\skills\pixcheck (this project only)
#   -Uninstall   remove pixcheck from the install folder

param(
    [string]$Dir,
    [switch]$Project,
    [switch]$Uninstall
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # makes Invoke-WebRequest much faster on 5.1

$Repo   = 'https://github.com/KaliforniaGator/pixcheck'
$ZipUrl = "$Repo/archive/refs/heads/main.zip"

function Say($msg)  { Write-Host "[pixcheck] $msg" }
# throw, not exit: under "irm | iex" an exit would close the user's PowerShell window.
function Fail($msg) { Write-Host "[pixcheck] ERROR: $msg" -ForegroundColor Red; throw "pixcheck install failed" }

if ($Dir)         { $Target = [IO.Path]::GetFullPath(($Dir -replace '^~', $HOME)) }
elseif ($Project) { $Target = Join-Path (Get-Location) '.claude\skills\pixcheck' }
else              { $Target = Join-Path $HOME '.claude\skills\pixcheck' }

if ($Uninstall) {
    if (-not (Test-Path (Join-Path $Target 'SKILL.md'))) { Fail "no pixcheck install found at $Target" }
    Remove-Item -Recurse -Force $Target
    Say "removed $Target"
    return
}

# --- find Python 3.8+ ------------------------------------------------------
# The Microsoft Store "python" stub fails this check, so it is skipped.
$Py = $null
foreach ($cand in @(@('py', '-3'), @('python'), @('python3'))) {
    if (-not (Get-Command $cand[0] -ErrorAction SilentlyContinue)) { continue }
    $exe = $cand[0]; $pre = @($cand | Select-Object -Skip 1)
    & $exe @pre -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { $Py = (& $exe @pre -c 'import sys; print(sys.executable)').Trim(); break }
}
if (-not $Py) { Fail 'Python 3.8 or newer is required. Install it from https://www.python.org/downloads/ (tick "Add python.exe to PATH") and run this again.' }
Say "using $Py"

function Test-Pillow($python) {
    & $python -c 'import PIL' 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}

# --- get the files ---------------------------------------------------------
$Src = $null
if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot 'SKILL.md')) -and (Test-Path (Join-Path $PSScriptRoot 'scripts\pixcheck.py'))) {
    $Src = $PSScriptRoot   # running from a clone
}
$Tmp = Join-Path ([IO.Path]::GetTempPath()) ("pixcheck-" + [guid]::NewGuid())
New-Item -ItemType Directory -Force -Path $Tmp | Out-Null

try {
    if ($Src -and ((Resolve-Path $Src).Path.TrimEnd('\') -eq $Target.TrimEnd('\'))) {
        Say "running inside $Target; keeping files as they are"
    }
    elseif ((Test-Path (Join-Path $Target '.git')) -and (Get-Command git -ErrorAction SilentlyContinue)) {
        Say "updating the git checkout at $Target"
        git -C $Target pull --ff-only -q
        if ($LASTEXITCODE -ne 0) { Fail "git pull failed in $Target; fix it there, or delete the folder and run this again" }
    }
    else {
        if (-not $Src) {
            Say "downloading $Repo"
            $zip = Join-Path $Tmp 'p.zip'
            [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
            Invoke-WebRequest -Uri $ZipUrl -OutFile $zip -UseBasicParsing
            Expand-Archive -Path $zip -DestinationPath (Join-Path $Tmp 'x') -Force
            $Src = (Get-ChildItem (Join-Path $Tmp 'x') -Directory | Select-Object -First 1).FullName
        }
        New-Item -ItemType Directory -Force -Path $Target | Out-Null
        $skip = @('.git', '.venv', 'venv', 'assets', '__pycache__', '.DS_Store')
        Get-ChildItem -Force $Src | Where-Object { $skip -notcontains $_.Name } | ForEach-Object {
            $dest = Join-Path $Target $_.Name
            if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
            Copy-Item -Recurse -Force $_.FullName $dest
        }
        Say "files installed to $Target"
    }
}
finally {
    Remove-Item -Recurse -Force $Tmp -ErrorAction SilentlyContinue
}

# --- Pillow ----------------------------------------------------------------
$VPy = Join-Path $Target '.venv\Scripts\python.exe'
if (Test-Pillow $Py) {
    $RunPy = $Py; Say 'Pillow already installed'
}
elseif ((Test-Path $VPy) -and (Test-Pillow $VPy)) {
    $RunPy = $VPy; Say "Pillow found in pixcheck's private .venv"
}
else {
    Say 'installing Pillow'
    & $Py -m pip install --quiet --disable-pip-version-check --user pillow 2>$null | Out-Null
    if (($LASTEXITCODE -eq 0) -and (Test-Pillow $Py)) {
        $RunPy = $Py
    }
    else {
        Say "this Python won't take pip installs; creating a private .venv in the skill folder"
        & $Py -m venv (Join-Path $Target '.venv')
        if ($LASTEXITCODE -ne 0) { Fail 'could not create a virtual environment' }
        & $VPy -m pip install --quiet --disable-pip-version-check pillow 2>$null | Out-Null
        if (($LASTEXITCODE -ne 0) -or -not (Test-Pillow $VPy)) { Fail "could not install Pillow; try: `"$VPy`" -m pip install pillow" }
        $RunPy = $VPy
    }
}

# --- self-test -------------------------------------------------------------
$test = @'
import os, subprocess, sys, tempfile
from PIL import Image
d = tempfile.mkdtemp()
a, b = os.path.join(d, "a.png"), os.path.join(d, "b.png")
Image.new("RGB", (8, 8), (10, 20, 30)).save(a)
Image.new("RGB", (8, 8), (10, 20, 30)).save(b)
sys.exit(subprocess.call([sys.executable, sys.argv[1], a, b, "-o", os.path.join(d, "d.png")], stdout=subprocess.DEVNULL))
'@
$testFile = Join-Path ([IO.Path]::GetTempPath()) "pixcheck-selftest-$([guid]::NewGuid()).py"
Set-Content -Path $testFile -Value $test -Encoding ASCII
& $RunPy $testFile (Join-Path $Target 'scripts\pixcheck.py')
$ok = ($LASTEXITCODE -eq 0)
Remove-Item -Force $testFile -ErrorAction SilentlyContinue
if (-not $ok) { Fail 'self-test failed: pixcheck did not run correctly' }
Say 'self-test passed'

Write-Host ''
Write-Host '  pixcheck is ready. Run it with:'
Write-Host "    python `"$(Join-Path $Target 'scripts\pixcheck.py')`" reference.png candidate.png --sheet"
Write-Host ''
Write-Host '  Agents that load skills from this folder pick it up in their next session.'
