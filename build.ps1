# Construit l'installeur Windows de « Traitement des relèves NR ».
#
#   .\build.ps1     # tests, exécutable (PyInstaller) puis installeur (Inno Setup) :
#                   # dist\TraitementRelevesNR-Setup-<version>.exe, le fichier à partager
#
# Prérequis : l'environnement .venv avec requirements-dev.txt installé, et Inno Setup 6
# (winget install JRSoftware.InnoSetup). La version vient de analyzeur_nr/__init__.py.

# Pas de $ErrorActionPreference = "Stop" : sous Windows PowerShell 5.1, la sortie stderr de python
# (unittest, PyInstaller) serait prise pour une erreur. On vérifie $LASTEXITCODE à la place.
Set-Location $PSScriptRoot

$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Environnement .venv introuvable : voir la section Installation du README."
}

# Inno Setup : installé pour l'utilisateur ou pour tous, ou dans le PATH
$iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { $iscc = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source }
if (-not $iscc) { throw "Inno Setup 6 introuvable : winget install JRSoftware.InnoSetup" }

# Les tests doivent passer avant de livrer une version
& $python -m unittest discover -s tests
if ($LASTEXITCODE -ne 0) { throw "Les tests échouent : construction annulée." }

$version = & $python -c "import analyzeur_nr; print(analyzeur_nr.__version__)"
Write-Host "Version $version"

# Icône (le logo, dessiné par le code) et fichier de version de l'exécutable
$icone = Join-Path $env:TEMP "TraitementRelevesNR.ico"
& $python -m analyzeur_nr.ui.icon $icone
if ($LASTEXITCODE -ne 0) { throw "Impossible de créer l'icône." }
$infos = Join-Path $env:TEMP "TraitementRelevesNR-version.txt"
& $python -m installer.version_info $infos
if ($LASTEXITCODE -ne 0) { throw "Impossible de créer le fichier de version." }

# 1. Exécutable : dossier dist\TraitementRelevesNR\ (démarrage rapide)
& $python -m PyInstaller main.py `
    --name TraitementRelevesNR `
    --icon $icone `
    --version-file $infos `
    --onedir `
    --windowed `
    --noconfirm `
    --clean
if ($LASTEXITCODE -ne 0) { throw "Échec de PyInstaller." }

# 2. Installeur : dist\TraitementRelevesNR-Setup-<version>.exe
& $iscc /Q "/DAppVersion=$version" "/DAppIcon=$icone" installer\TraitementRelevesNR.iss
if ($LASTEXITCODE -ne 0) { throw "Échec d'Inno Setup." }

Write-Host ""
Write-Host "Installeur prêt : dist\TraitementRelevesNR-Setup-$version.exe"
