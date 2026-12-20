# =====================================================================
#  Installation du serveur GTA V (FiveM) sous Windows 10/11
#  Clic droit > "Exécuter avec PowerShell"
#  ou : powershell -ExecutionPolicy Bypass -File installer.ps1
# =====================================================================
$ErrorActionPreference = "Stop"
$Dossier   = Split-Path -Parent $MyInvocation.MyCommand.Path
$Artifacts = Join-Path $Dossier "artifacts"
$Data      = Join-Path $Dossier "server-data"
$Api       = "https://changelogs-live.fivem.net/api/changelog/versions/win32/server"

# 1) Binaires du serveur ------------------------------------------------
Write-Host "Recherche de la version du serveur..." -ForegroundColor Cyan
try {
    $Url = (Invoke-RestMethod $Api).recommended_download
} catch {
    Write-Host "Impossible de trouver la version automatiquement." -ForegroundColor Red
    Write-Host "Va sur https://runtime.fivem.net/artifacts/fivem/build_server_windows/master/"
    $Url = Read-Host "Colle ici le lien d'un server.7z"
}

if (Test-Path $Artifacts) { Remove-Item $Artifacts -Recurse -Force }
New-Item -ItemType Directory $Artifacts | Out-Null
$Archive = Join-Path $Artifacts ([IO.Path]::GetFileName(([Uri]$Url).AbsolutePath))

Write-Host "Telechargement de $Url" -ForegroundColor Cyan
$ProgressPreference = "SilentlyContinue"
Invoke-WebRequest $Url -OutFile $Archive
# tar.exe (inclus dans Windows 10+) sait ouvrir les .7z et .zip
tar -xf $Archive -C $Artifacts
Remove-Item $Archive

# 2) Ressources de base officielles ------------------------------------
Write-Host "Telechargement des ressources de base..." -ForegroundColor Cyan
$Zip = Join-Path $env:TEMP "cfx-server-data.zip"
$Tmp = Join-Path $env:TEMP "cfx-server-data"
Invoke-WebRequest "https://github.com/citizenfx/cfx-server-data/archive/refs/heads/master.zip" -OutFile $Zip
if (Test-Path $Tmp) { Remove-Item $Tmp -Recurse -Force }
Expand-Archive $Zip -DestinationPath $Tmp
$Defaut = Join-Path $Data "resources\[cfx-default]"
if (Test-Path -LiteralPath $Defaut) { Remove-Item -LiteralPath $Defaut -Recurse -Force }
Copy-Item -LiteralPath (Join-Path $Tmp "cfx-server-data-master\resources\[cfx-default]") -Destination (Join-Path $Data "resources") -Recurse
Remove-Item $Zip, $Tmp -Recurse -Force

# 3) Licence ------------------------------------------------------------
$Licence = Join-Path $Data "licence.cfg"
if (-not (Test-Path $Licence)) {
    Copy-Item (Join-Path $Data "licence.cfg.exemple") $Licence
    Write-Host ""
    Write-Host "Ouvre server-data\licence.cfg et colle ta cle (https://portal.cfx.re)." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Installation terminee. Double-clique sur demarrer.bat pour lancer le serveur." -ForegroundColor Green
Read-Host "Appuie sur Entree pour fermer"
