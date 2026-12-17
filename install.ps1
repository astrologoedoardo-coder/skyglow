# Skyglow installer: Python venv + packages, ffmpeg and Deno (for video links), shortcuts, uninstaller.
# Run by Skyglow-Setup.exe (with a window and a progress bar) or by install.bat. Safe to run again.
param([string]$Progress = "")
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here
try { Start-Transcript -Path (Join-Path $here "install.log") -Force | Out-Null } catch {}

function Step($pct, $t) {
    Write-Host "  $t" -ForegroundColor Cyan
    if ($Progress) { try { "$pct|$t" | Set-Content -Encoding UTF8 $Progress } catch {} }
}
function Have($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function RefreshPath {
    $m = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $u = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$m;$u"
}
function FindPython {
    $c = @((Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"), "C:\Program Files\Python312\python.exe", "C:\Python312\python.exe")
    foreach ($p in $c) { if (Test-Path $p) { return $p } }
    if (Have "py") {
        $p = (& py -3.12 -c "import sys; print(sys.executable)" 2>$null)
        if ($LASTEXITCODE -eq 0 -and $p -and (Test-Path $p)) { return $p.Trim() }
    }
    return $null
}
function Shortcut($path) {
    $sh = New-Object -ComObject WScript.Shell
    $s = $sh.CreateShortcut($path)
    $s.TargetPath = Join-Path $here ".venv\Scripts\pythonw.exe"
    $s.Arguments = "`"$(Join-Path $here 'app.py')`""
    $s.WorkingDirectory = $here
    $s.IconLocation = Join-Path $here "skyglow_ui\icon.ico"
    $s.Description = "Skyglow"
    $s.Save()
}

try {
    # 1. Python 3.12
    Step 5 "Checking Python..."
    $py = FindPython
    if (-not $py) {
        Step 10 "Installing Python 3.12..."
        if (Have "winget") {
            winget install -e --id Python.Python.3.12 --scope user --silent --disable-interactivity --accept-source-agreements --accept-package-agreements | Out-Null
            RefreshPath; $py = FindPython
        }
        if (-not $py) {
            Step 15 "Downloading Python from python.org..."
            $exe = Join-Path $env:TEMP "python-3.12-setup.exe"
            Invoke-WebRequest -UseBasicParsing "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe" -OutFile $exe
            Start-Process $exe -ArgumentList "/quiet", "InstallAllUsers=0", "PrependPath=1", "Include_launcher=1", "Include_test=0" -Wait
            RefreshPath; $py = FindPython
        }
        if (-not $py) { throw "Python 3.12 could not be installed. Install it from python.org and run the setup again." }
    }

    # 2. Virtual environment + packages
    if (-not (Test-Path ".venv\Scripts\python.exe")) {
        Step 25 "Preparing Skyglow..."
        & $py -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw "Could not create the Python environment." }
    }
    $vpy = Join-Path $here ".venv\Scripts\python.exe"
    Step 30 "Installing components (a few minutes)..."
    & $vpy -m pip install --upgrade pip --quiet --disable-pip-version-check | Out-Null
    & $vpy -m pip install -r requirements.txt --quiet --disable-pip-version-check | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Installing the components failed. Check your internet connection and run the setup again." }
    & $vpy -m pip install yt-dlp-ejs --quiet --disable-pip-version-check | Out-Null

    # 2b. The voice models (about 1 GB), so Skyglow works right after setup. The bar follows the downloaded MB.
    Step 45 "Downloading the voice (about 1 GB)..."
    $hfHome = if ($env:HF_HOME) { $env:HF_HOME } else { Join-Path $env:USERPROFILE ".cache\huggingface" }
    $watch = @((Join-Path $hfHome "hub\models--istupakov--parakeet-tdt-0.6b-v3-onnx"), (Join-Path $here "models"))
    $total = 1050MB
    $log = Join-Path $here "models.log"
    $p = Start-Process -FilePath $vpy -ArgumentList "`"$(Join-Path $here 'fetch_models.py')`"" -WorkingDirectory $here `
        -WindowStyle Hidden -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err"
    $null = $p.Handle    # keeps the exit code readable after the process ends
    while (-not $p.HasExited) {
        $done = 0
        foreach ($d in $watch) {
            if (Test-Path $d) { $s = (Get-ChildItem $d -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum; if ($s) { $done += $s } }
        }
        $done = [math]::Min($done, $total)
        Step ([int](45 + 27 * $done / $total)) ("Downloading the voice... {0} / {1} MB" -f [int]($done / 1MB), [int]($total / 1MB))
        Start-Sleep -Milliseconds 800
    }
    $p.WaitForExit()
    if ($p.ExitCode -ne 0) { throw "Downloading the voice failed. Check your internet connection and run the setup again." }

    # 3. ffmpeg and Deno: used to watch video links (optional)
    if (Have "winget") {
        if (-not (Have "ffmpeg")) { Step 75 "Installing video tools (ffmpeg)..."; winget install -e --id Gyan.FFmpeg --scope user --silent --disable-interactivity --accept-source-agreements --accept-package-agreements | Out-Null }
        if (-not (Have "deno")) { Step 85 "Installing video tools (Deno)..."; winget install -e --id DenoLand.Deno --scope user --silent --disable-interactivity --accept-source-agreements --accept-package-agreements | Out-Null }
        RefreshPath
    }

    # 4. Shortcuts (desktop + Start menu) and an entry in Settings > Apps, so it can be uninstalled
    Step 93 "Creating shortcuts..."
    Shortcut (Join-Path ([Environment]::GetFolderPath("Desktop")) "Skyglow.lnk")
    $start = Join-Path ([Environment]::GetFolderPath("Programs")) "Skyglow.lnk"
    Shortcut $start
    $key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Skyglow"
    New-Item -Path $key -Force | Out-Null
    $vals = @{ DisplayName = "Skyglow"; DisplayVersion = "0.1.0"; Publisher = "Skyglow contributors"; InstallLocation = $here;
               DisplayIcon = (Join-Path $here "skyglow_ui\icon.ico"); NoModify = 1; NoRepair = 1;
               UninstallString = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$(Join-Path $here 'uninstall.ps1')`"" }
    foreach ($k in $vals.Keys) { New-ItemProperty -Path $key -Name $k -Value $vals[$k] -Force | Out-Null }

    # 5. Claude Code (Skyglow runs on it, with your own Claude plan)
    $claude = Join-Path $env:USERPROFILE ".local\bin\claude.exe"
    $needClaude = (-not (Have "claude")) -and (-not (Test-Path $claude))
    if ($Progress) { "100|DONE|$([int]$needClaude)" | Set-Content -Encoding UTF8 $Progress }
    Write-Host "`n  Done. Open Skyglow from the shortcut on your desktop." -ForegroundColor Green
    if ($needClaude) { Write-Host "  One more step: install Claude Code from https://claude.com/claude-code and sign in." -ForegroundColor Yellow }
}
catch {
    $msg = $_.Exception.Message
    if ($Progress) { "0|ERROR|$msg" | Set-Content -Encoding UTF8 $Progress }
    Write-Host "`n  Setup stopped: $msg" -ForegroundColor Red
}
finally { try { Stop-Transcript | Out-Null } catch {} }
