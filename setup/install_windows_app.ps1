<#
  Install the MAX Windows app: Start menu + desktop shortcuts (with the MAX icon), and optionally start it at logon.

      powershell -ExecutionPolicy Bypass -File setup\install_windows_app.ps1              # shortcuts
      powershell -ExecutionPolicy Bypass -File setup\install_windows_app.ps1 -Autostart   # + start in the tray at logon
      powershell -ExecutionPolicy Bypass -File setup\install_windows_app.ps1 -Remove

  The app starts MAX (and Ollama) by itself when they aren't running, so with -Autostart you don't need
  setup\autostart.ps1 as well (it removes that older scheduled task to avoid starting MAX twice).
#>
param([switch]$Autostart, [switch]$Remove)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$pyw = Join-Path $Root ".venv\Scripts\pythonw.exe"
$app = Join-Path $Root "apps\windows\max_app.py"
$ico = Join-Path $Root "apps\windows\max.ico"
$startMenu = Join-Path ([Environment]::GetFolderPath("Programs")) "MAX.lnk"
$desktop = Join-Path ([Environment]::GetFolderPath("Desktop")) "MAX.lnk"
$startup = Join-Path ([Environment]::GetFolderPath("Startup")) "MAX.lnk"

if ($Remove) {
  foreach ($l in @($startMenu, $desktop, $startup)) { Remove-Item $l -ErrorAction SilentlyContinue }
  Write-Host "MAX shortcuts removed."
  exit 0
}
if (-not (Test-Path $pyw)) { throw "Run setup\install.ps1 first (.venv missing)." }

& (Join-Path $Root ".venv\Scripts\python.exe") -c "import webview, pystray" 2>$null
if ($LASTEXITCODE -ne 0) {
  Write-Host "Installing the desktop window and tray libraries..."
  & (Join-Path $Root ".venv\Scripts\python.exe") -m pip install --quiet "pywebview>=5.0" "pystray>=0.19"
}
if (-not (Test-Path $ico)) { & (Join-Path $Root ".venv\Scripts\python.exe") (Join-Path $Root "setup\make_icons.py") }

$shell = New-Object -ComObject WScript.Shell
function New-Link($path, $arguments, $description) {
  $s = $shell.CreateShortcut($path)
  $s.TargetPath = $pyw
  $s.Arguments = $arguments
  $s.WorkingDirectory = $Root
  $s.IconLocation = "$ico,0"
  $s.Description = $description
  $s.Save()
}
New-Link $startMenu "`"$app`"" "MAX - your private assistant"
New-Link $desktop "`"$app`"" "MAX - your private assistant"
Write-Host "Added MAX to the Start menu and the desktop." -ForegroundColor Green

if ($Autostart) {
  New-Link $startup "`"$app`" --tray" "MAX in the tray"
  Unregister-ScheduledTask -TaskName "MAX Assistant" -Confirm:$false -ErrorAction SilentlyContinue
  Write-Host "MAX will start in the tray when you log in (Ctrl+Alt+M to talk)." -ForegroundColor Green
}
