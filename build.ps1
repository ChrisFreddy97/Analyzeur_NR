# Construit l'exécutable Windows de « Traitement des relèves NR » avec PyInstaller.
#
#   .\build.ps1            # dossier dist\TraitementRelevesNR\ (démarrage rapide)
#   .\build.ps1 -OneFile   # un seul fichier dist\TraitementRelevesNR.exe (démarrage plus lent)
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

# Icône de l'exécutable : le logo de l'application, dessiné par le code (analyzeur_nr/ui/icon.py)
$icone = Join-Path $env:TEMP "TraitementRelevesNR.ico"
& $python -m analyzeur_nr.ui.icon $icone
if ($LASTEXITCODE -ne 0) { throw "Impossible de créer l'icône." }

& $python -m PyInstaller main.py `
    --name TraitementRelevesNR `
    --icon $icone `
    $mode `
    --windowed `
    --noconfirm `
    --clean
if ($LASTEXITCODE -ne 0) { throw "Échec de PyInstaller." }

$version = & $python -c "import analyzeur_nr; print(analyzeur_nr.__version__)"
if ($OneFile) {
    $sortie = "dist\TraitementRelevesNR.exe"
} else {
    # Archive à distribuer : il suffit de la décompresser et de lancer TraitementRelevesNR.exe
    $sortie = "dist\TraitementRelevesNR-$version.zip"
    Compress-Archive -Path "dist\TraitementRelevesNR" -DestinationPath $sortie -Force
}
Write-Host ""
Write-Host "Exécutable prêt : $sortie"
