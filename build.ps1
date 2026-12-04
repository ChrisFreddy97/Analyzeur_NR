# Construit l'exécutable Windows de l'Analyseur NR avec PyInstaller.
#
#   .\build.ps1            # dossier dist\AnalyseurNR\ (démarrage rapide)
#   .\build.ps1 -OneFile   # un seul fichier dist\AnalyseurNR.exe (démarrage plus lent)
#
# Prérequis : l'environnement .venv avec requirements-dev.txt installé.

param([switch]$OneFile)

# Pas de $ErrorActionPreference = "Stop" : sous Windows PowerShell 5.1, la sortie stderr de python
# (unittest, PyInstaller) serait prise pour une erreur. On vérifie $LASTEXITCODE à la place.
Set-Location $PSScriptRoot

$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Environnement .venv introuvable : voir la section Installation du README."
}

# Les tests doivent passer avant de livrer un exécutable
& $python -m unittest discover -s tests
if ($LASTEXITCODE -ne 0) { throw "Les tests échouent : construction annulée." }

$mode = if ($OneFile) { "--onefile" } else { "--onedir" }

& $python -m PyInstaller main.py `
    --name AnalyseurNR `
    $mode `
    --windowed `
    --noconfirm `
    --clean
if ($LASTEXITCODE -ne 0) { throw "Échec de PyInstaller." }

$version = & $python -c "import analyzeur_nr; print(analyzeur_nr.__version__)"
if ($OneFile) {
    $sortie = "dist\AnalyseurNR.exe"
} else {
    # Archive à distribuer : il suffit de la décompresser et de lancer AnalyseurNR.exe
    $sortie = "dist\AnalyseurNR-$version.zip"
    Compress-Archive -Path "dist\AnalyseurNR" -DestinationPath $sortie -Force
}
Write-Host ""
Write-Host "Exécutable prêt : $sortie"
