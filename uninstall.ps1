# Removes Skyglow: its folder (with your lessons, notes and history), shortcuts and the Settings > Apps entry.
Add-Type -AssemblyName System.Windows.Forms
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$r = [System.Windows.Forms.MessageBox]::Show("Remove Skyglow from this PC?`n`nYour lessons, notes and history are deleted too.", "Uninstall Skyglow", "YesNo", "Question")
if ($r -ne "Yes") { exit }
Get-Process pythonw, python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$here*" } | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 800
Remove-Item (Join-Path ([Environment]::GetFolderPath("Desktop")) "Skyglow.lnk") -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path ([Environment]::GetFolderPath("Programs")) "Skyglow.lnk") -Force -ErrorAction SilentlyContinue
Remove-Item "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Skyglow" -Recurse -Force -ErrorAction SilentlyContinue
# the folder is deleted by a separate process, after this script has closed
Start-Process cmd.exe -ArgumentList "/c timeout /t 2 >nul & rmdir /s /q `"$here`"" -WindowStyle Hidden
[System.Windows.Forms.MessageBox]::Show("Skyglow has been removed.", "Uninstall Skyglow") | Out-Null
