# pixcheck installer for Windows PowerShell (5.1+) and PowerShell 7.
# macOS / Linux / Git Bash: use install.sh instead.
#
#   irm https://raw.githubusercontent.com/KaliforniaGator/pixcheck/main/install.ps1 | iex
#   & ([scriptblock]::Create((irm https://raw.githubusercontent.com/KaliforniaGator/pixcheck/main/install.ps1))) -Only pixcheck,layoutcheck
#   .\install.ps1 [-Only LIST] [-Dir PATH | -Project] [-Uninstall]
#
#   -Only LIST   install only these skills: pixcheck, brightnesscheck, huecheck, layoutcheck, contrastcheck, vidcheck
#   -Dir PATH    skills folder to install into (default ~\.claude\skills); each skill gets its own subfolder
#   -Project     install into .\.claude\skills (this project only)
#   -Uninstall   remove the skills
#
# Pillow is installed if missing (into a private .venv if pip refuses), then every skill is self-tested.
# vidcheck also needs ffmpeg for video files.

param(
    [string[]]$Only,
    [string]$Dir,
    [switch]$Project,
    [switch]$Uninstall
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$Repo   = 'https://github.com/KaliforniaGator/pixcheck'
$ZipUrl = "$Repo/archive/refs/heads/main.zip"
$All    = @('pixcheck', 'brightnesscheck', 'huecheck', 'layoutcheck', 'contrastcheck', 'vidcheck')

function Say($msg)  { Write-Host "[pixcheck] $msg" }
# throw, not exit: under "irm | iex" an exit would close the user's PowerShell window.
function Fail($msg) { Write-Host "[pixcheck] ERROR: $msg" -ForegroundColor Red; throw "pixcheck install failed" }
function VenvPy($home_) { Join-Path $home_ '.venv\Scripts\python.exe' }
function Test-Pillow($python) {
    & $python -c 'import PIL' 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}

if ($Dir)         { $Dest = [IO.Path]::GetFullPath(($Dir -replace '^~', $HOME)) }
elseif ($Project) { $Dest = Join-Path (Get-Location) '.claude\skills' }
else              { $Dest = Join-Path $HOME '.claude\skills' }

$Skills = if ($Only) { @($Only | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ }) } else { $All }
foreach ($s in $Skills) { if ($All -notcontains $s) { Fail "unknown skill: $s (choose from: $($All -join ', '))" } }

if ($Uninstall) {
    foreach ($s in $Skills) {
        $p = Join-Path $Dest $s
        if (-not (Test-Path (Join-Path $p 'SKILL.md'))) { continue }
        $v = Join-Path $p '.venv'
        if (Test-Path $v) {
            foreach ($o in $All) {
                if ($Skills -contains $o) { continue }
                $op = Join-Path $Dest $o
                if ((Test-Path (Join-Path $op 'SKILL.md')) -and -not (Test-Path (Join-Path $op '.venv'))) {
                    Move-Item $v (Join-Path $op '.venv'); Say "moved the shared .venv to $op"; break
                }
            }
        }
        Remove-Item -Recurse -Force $p; Say "removed $p"
    }
    return
}

# --- find Python 3.8+ (the Microsoft Store "python" stub fails this check) --
$Py = $null
foreach ($cand in @(@('py', '-3'), @('python'), @('python3'))) {
    if (-not (Get-Command $cand[0] -ErrorAction SilentlyContinue)) { continue }
    $exe = $cand[0]; $pre = @($cand | Select-Object -Skip 1)
    & $exe @pre -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { $Py = (& $exe @pre -c 'import sys; print(sys.executable)').Trim(); break }
}
if (-not $Py) { Fail 'Python 3.8 or newer is required. Install it from https://www.python.org/downloads/ (tick "Add python.exe to PATH") and run this again.' }
Say "using $Py"

$Src = $null
if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot 'skills\pixcheck\SKILL.md'))) { $Src = $PSScriptRoot }
$Tmp = Join-Path ([IO.Path]::GetTempPath()) ("pixcheck-" + [guid]::NewGuid())
New-Item -ItemType Directory -Force -Path $Tmp | Out-Null
try {
    if (-not $Src) {
        Say "downloading $Repo"
        $zip = Join-Path $Tmp 'p.zip'
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $ZipUrl -OutFile $zip -UseBasicParsing
        Expand-Archive -Path $zip -DestinationPath (Join-Path $Tmp 'x') -Force
        $Src = (Get-ChildItem (Join-Path $Tmp 'x') -Directory | Select-Object -First 1).FullName
    }

    # --- copy the skills, keeping an existing shared .venv ------------------
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    $VenvHome = $null
    foreach ($t in $All) { if (Test-Path (Join-Path (Join-Path $Dest $t) '.venv')) { $VenvHome = Join-Path $Dest $t; break } }
    foreach ($s in $Skills) {
        $from = Join-Path $Src "skills\$s"
        if (-not (Test-Path (Join-Path $from 'SKILL.md'))) { Fail "skill $s is missing from the download" }
        $to = Join-Path $Dest $s
        $keep = ($VenvHome -eq $to)
        if ($keep) { Move-Item (Join-Path $to '.venv') (Join-Path $Tmp 'venv-keep') }
        if (Test-Path $to) { Remove-Item -Recurse -Force $to }
        Copy-Item -Recurse -Force $from $to
        if ($keep) { Move-Item (Join-Path $Tmp 'venv-keep') (Join-Path $to '.venv') }
    }
    Say "copied: $($Skills -join ', ')"

    # --- Pillow --------------------------------------------------------------
    if (Test-Pillow $Py) { $RunPy = $Py; Say 'Pillow already installed' }
    elseif ($VenvHome -and (Test-Path (VenvPy $VenvHome)) -and (Test-Pillow (VenvPy $VenvHome))) {
        $RunPy = VenvPy $VenvHome; Say "Pillow found in the private .venv in $VenvHome"
    }
    else {
        Say 'installing Pillow'
        & $Py -m pip install --quiet --disable-pip-version-check --user pillow 2>$null | Out-Null
        if (($LASTEXITCODE -eq 0) -and (Test-Pillow $Py)) { $RunPy = $Py }
        else {
            $VenvHome = Join-Path $Dest $Skills[0]
            Say "this Python won't take pip installs; creating a private .venv in $VenvHome"
            & $Py -m venv (Join-Path $VenvHome '.venv')
            if ($LASTEXITCODE -ne 0) { Fail 'could not create a virtual environment' }
            $RunPy = VenvPy $VenvHome
            & $RunPy -m pip install --quiet --disable-pip-version-check pillow 2>$null | Out-Null
            if (($LASTEXITCODE -ne 0) -or -not (Test-Pillow $RunPy)) { Fail "could not install Pillow; try: `"$RunPy`" -m pip install pillow" }
        }
    }

    # --- self-test -----------------------------------------------------------
    $test = Join-Path $Tmp 'selftest.py'
    @'
import os, subprocess, sys, tempfile
from PIL import Image, ImageDraw
script, name = sys.argv[1], sys.argv[2]
d = tempfile.mkdtemp()
a, b = os.path.join(d, "a.png"), os.path.join(d, "b.png")
im = Image.new("RGB", (64, 48), (250, 250, 250))
ImageDraw.Draw(im).rectangle((8, 8, 40, 30), fill=(30, 40, 200))
im.save(a); im.save(b)
if name == "vidcheck":
    a, b = os.path.join(d, "a.gif"), os.path.join(d, "b.gif")
    im.save(a, save_all=True, append_images=[im.copy()], duration=100); im.save(b, save_all=True, append_images=[im.copy()], duration=100)
args = [a, "--ref", b] if name == "contrastcheck" else [a, b]
sys.exit(subprocess.call([sys.executable, script] + args + ["-o", os.path.join(d, "o.png")], stdout=subprocess.DEVNULL))
'@ | Set-Content -Encoding UTF8 $test
    foreach ($s in $Skills) {
        & $RunPy $test (Join-Path $Dest "$s\scripts\$s.py") $s
        if ($LASTEXITCODE -ne 0) { Fail "self-test failed for $s" }
        Say "self-test passed: $s"
    }
    if (($Skills -contains 'vidcheck') -and -not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
        Say 'note: vidcheck needs ffmpeg for video files (GIF/APNG/WebP work without it): https://ffmpeg.org/download.html'
    }
}
finally {
    Remove-Item -Recurse -Force $Tmp -ErrorAction SilentlyContinue
}

Write-Host ''
Write-Host "  Ready: $($Skills -join ', ')"
Write-Host "  Agents that load skills from $Dest pick them up in their next session."
Write-Host "  Run a tool directly with:  python `"$Dest\<skill>\scripts\<skill>.py`" --help"
