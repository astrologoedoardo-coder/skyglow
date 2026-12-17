# The window of Skyglow-Setup.exe: welcome, progress bar, finish. The work is done by install.ps1.
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
$pkg = Split-Path -Parent $MyInvocation.MyCommand.Path
$target = Join-Path $env:LOCALAPPDATA "Programs\Skyglow"
$progressFile = Join-Path $env:TEMP "skyglow-setup-progress.txt"
Remove-Item $progressFile -ErrorAction SilentlyContinue

$paper = [System.Drawing.Color]::FromArgb(246, 243, 238)
$ink = [System.Drawing.Color]::FromArgb(23, 23, 26)
$mute = [System.Drawing.Color]::FromArgb(110, 106, 100)
$accent = [System.Drawing.Color]::FromArgb(255, 138, 61)
function F($size, $style = "Regular") { New-Object System.Drawing.Font("Segoe UI", $size, [System.Drawing.FontStyle]::$style) }

$form = New-Object System.Windows.Forms.Form
$form.Text = "Skyglow Setup"
$form.ClientSize = New-Object System.Drawing.Size(560, 340)
$form.StartPosition = "CenterScreen"
$form.FormBorderStyle = "FixedSingle"
$form.MaximizeBox = $false
$form.BackColor = $paper
$form.Font = F 10
if (Test-Path "$pkg\icon.ico") { $form.Icon = New-Object System.Drawing.Icon("$pkg\icon.ico") }

$pic = New-Object System.Windows.Forms.PictureBox
$pic.Location = New-Object System.Drawing.Point(40, 36); $pic.Size = New-Object System.Drawing.Size(72, 72); $pic.SizeMode = "Zoom"
if (Test-Path "$pkg\icon.png") { $pic.Image = [System.Drawing.Image]::FromFile("$pkg\icon.png") }
$form.Controls.Add($pic)

$title = New-Object System.Windows.Forms.Label
$title.Text = "Skyglow"; $title.Font = F 24 "Bold"; $title.ForeColor = $ink; $title.AutoSize = $true
$title.Location = New-Object System.Drawing.Point(128, 34); $form.Controls.Add($title)

$sub = New-Object System.Windows.Forms.Label
$sub.Text = "Talk to your PC. It does the work."; $sub.Font = F 11; $sub.ForeColor = $mute; $sub.AutoSize = $true
$sub.Location = New-Object System.Drawing.Point(132, 80); $form.Controls.Add($sub)

$info = New-Object System.Windows.Forms.Label
$info.Text = "Skyglow will be installed for your Windows user. It also installs Python and a few free tools it needs. It takes a few minutes and needs an internet connection."
$info.ForeColor = $ink; $info.Location = New-Object System.Drawing.Point(40, 136); $info.Size = New-Object System.Drawing.Size(480, 64)
$form.Controls.Add($info)

$bar = New-Object System.Windows.Forms.ProgressBar
$bar.Location = New-Object System.Drawing.Point(40, 210); $bar.Size = New-Object System.Drawing.Size(480, 14); $bar.Visible = $false
$form.Controls.Add($bar)

$status = New-Object System.Windows.Forms.Label
$status.ForeColor = $mute; $status.Location = New-Object System.Drawing.Point(40, 232); $status.Size = New-Object System.Drawing.Size(480, 40)
$form.Controls.Add($status)

$link = New-Object System.Windows.Forms.LinkLabel
$link.Text = "Install Claude Code (needed once)"; $link.AutoSize = $true; $link.Visible = $false
$link.LinkColor = $accent; $link.Location = New-Object System.Drawing.Point(40, 262)
$link.add_LinkClicked({ Start-Process "https://claude.com/claude-code" })
$form.Controls.Add($link)

function Btn($text, $x, $primary) {
    $b = New-Object System.Windows.Forms.Button
    $b.Text = $text; $b.Size = New-Object System.Drawing.Size(130, 36); $b.Location = New-Object System.Drawing.Point($x, 284)
    $b.FlatStyle = "Flat"; $b.Font = F 10 "Bold"; $b.Cursor = "Hand"
    if ($primary) { $b.BackColor = $accent; $b.ForeColor = [System.Drawing.Color]::White; $b.FlatAppearance.BorderSize = 0 }
    else { $b.BackColor = $paper; $b.ForeColor = $ink; $b.FlatAppearance.BorderColor = $mute }
    $form.Controls.Add($b); return $b
}
$go = Btn "Install" 390 $true
$cancel = Btn "Cancel" 250 $false
$script:state = "welcome"; $script:shown = 0; $script:proc = $null

$cancel.add_Click({ $form.Close() })
$form.add_FormClosing({
    param($s, $e)
    if ($script:state -eq "installing") {
        $r = [System.Windows.Forms.MessageBox]::Show("Skyglow is still installing. Stop the setup?", "Skyglow Setup", "YesNo", "Warning")
        if ($r -ne "Yes") { $e.Cancel = $true; return }
        try { if ($script:proc -and -not $script:proc.HasExited) { $script:proc.Kill() } } catch {}
    }
})

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 400
$timer.add_Tick({
    $line = $null
    try { if (Test-Path $progressFile) { $line = (Get-Content $progressFile -Raw -ErrorAction Stop).Trim() } } catch {}
    if ($line) {
        $p = $line.Split("|", 3)
        if ($p[1] -eq "DONE") {
            $timer.Stop(); $script:state = "done"; $bar.Value = 100
            $info.Text = "Skyglow is installed. You'll find it on your desktop and in the Start menu."
            $status.Text = "The first start downloads the speech models once (about 1 GB)."
            if ($p.Count -gt 2 -and $p[2] -eq "1") { $link.Visible = $true; $status.Text = "One more step: Skyglow runs on Claude Code. Install it and sign in once." }
            $go.Text = "Open Skyglow"; $go.Enabled = $true; $cancel.Text = "Close"; $cancel.Enabled = $true
            return
        }
        if ($p[1] -eq "ERROR") {
            $timer.Stop(); $script:state = "error"; $bar.Visible = $false
            $status.ForeColor = [System.Drawing.Color]::FromArgb(190, 40, 40)
            $status.Text = "Setup stopped: " + $p[2]
            $cancel.Text = "Close"; $cancel.Enabled = $true; $go.Text = "Try again"; $go.Enabled = $true
            return
        }
        $want = [int]$p[0]
        if ($want -gt $script:shown) { $script:shown = $want }
        elseif ($script:shown -lt 72 -and $want -eq 30) { $script:shown += 0.12 }   # long download: keep the bar moving slowly
        $bar.Value = [Math]::Min(99, [int]$script:shown)
        $status.Text = $p[1]
    }
    if ($script:proc -and $script:proc.HasExited -and $script:state -eq "installing") {
        Start-Sleep -Milliseconds 300
        if ((Get-Content $progressFile -Raw -ErrorAction SilentlyContinue) -notmatch "DONE|ERROR") {
            "0|ERROR|the installer closed unexpectedly. See install.log in $target" | Set-Content $progressFile
        }
    }
})

$go.add_Click({
    if ($script:state -eq "done") {
        Start-Process (Join-Path $target ".venv\Scripts\pythonw.exe") -ArgumentList "`"$(Join-Path $target 'app.py')`"" -WorkingDirectory $target
        $form.Close(); return
    }
    Remove-Item $progressFile -ErrorAction SilentlyContinue
    $script:state = "installing"; $script:shown = 0
    $go.Enabled = $false; $go.Text = "Installing..."; $cancel.Enabled = $true
    $status.ForeColor = $mute; $bar.Visible = $true; $bar.Value = 2; $status.Text = "Copying files..."
    $info.Text = "Installing Skyglow. You can keep using your PC in the meantime."
    $form.Refresh()
    try {
        New-Item -ItemType Directory -Force $target | Out-Null
        Expand-Archive -Force -LiteralPath (Join-Path $pkg "Skyglow.zip") -DestinationPath $target
    } catch {
        "0|ERROR|could not copy the files: $($_.Exception.Message)" | Set-Content $progressFile
    }
    if (-not (Test-Path $progressFile)) {
        "3|Copying files..." | Set-Content $progressFile
        $script:proc = Start-Process powershell.exe -WindowStyle Hidden -PassThru -ArgumentList @(
            "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$(Join-Path $target 'install.ps1')`"", "-Progress", "`"$progressFile`"")
    }
    $timer.Start()
})

[void]$form.ShowDialog()
