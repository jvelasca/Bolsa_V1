# Crea o actualiza el acceso directo del lanzador en el escritorio del usuario.
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Desktop = [Environment]::GetFolderPath("Desktop")
$Pythonw = Join-Path $Repo "apps\launcher\.venv\Scripts\pythonw.exe"
$Launch = Join-Path $Repo "apps\launcher\launch.pyw"
$Icon = Join-Path $Repo "apps\launcher\assets\bolsa-launcher.ico"
$WorkDir = Join-Path $Repo "apps\launcher"
$ShortcutPath = Join-Path $Desktop "Bolsa V1 Lanzador.lnk"

if (-not (Test-Path $Pythonw)) {
  throw "No existe $Pythonw. Ejecuta antes: pnpm launcher"
}
if (-not (Test-Path $Launch)) {
  throw "No existe $Launch"
}
if (-not (Test-Path $Icon)) {
  throw "No existe el icono $Icon"
}
if (-not (Test-Path $Desktop)) {
  New-Item -ItemType Directory -Path $Desktop | Out-Null
}

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($ShortcutPath)
$shortcut.TargetPath = $Pythonw
$shortcut.Arguments = "`"$Launch`""
$shortcut.WorkingDirectory = $WorkDir
$shortcut.WindowStyle = 1
$shortcut.IconLocation = "$Icon,0"
$shortcut.Description = "Lanzador Qt de Bolsa V1"
$shortcut.Save()

Write-Output "Acceso directo: $ShortcutPath"
Write-Output "Destino: $Pythonw $Launch"
Write-Output "Icono: $Icon"
