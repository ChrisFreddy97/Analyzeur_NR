"""Chargement d'une relève V1.

Un dossier V1 s'appelle « NR » suivi du numéro du NR, sans date (ex. ``NR12``), comme dans
l'application (``V1AnalysisActivity`` : ``NR[0-9]+``). Il contient un sous-dossier par catégorie
(ENERGIE, EVENT, FONC, INT, RECHARGE, SERIAL, SOLDE, TENS), chacun avec un ou plusieurs fichiers
``.txt`` (ex. ENERGIE1.txt … ENERGIE11.txt). Une ligne = des champs séparés par « ; » :

    E;2025-05-09 11:00:01;12;0;35;0;0;0        (ENERGIE : Wh de chaque client)
    E;2025-05-09 11:00:01;SuspendP;742;14.00;1 (EVENT)

Les fichiers peuvent être gros (dizaines de milliers de lignes) : chaque catégorie n'est lue qu'une
fois, à la demande, puis gardée en mémoire. La lecture est sûre depuis plusieurs threads.
"""

from __future__ import annotations

import re
import threading
from pathlib import Path

FOLDER_RE = re.compile(r"NR[0-9]+")
CATEGORIES = ("ENERGIE", "EVENT", "FONC", "INT", "RECHARGE", "SERIAL", "SOLDE", "TENS")

NAMING_HELP = (
    "Le dossier d'une relève V1 doit s'appeler NR suivi du numéro du NR, sans date "
    "(exemple : NR12). Il contient les sous-dossiers copiés de la carte SD du contrôleur : "
    "ENERGIE, EVENT, FONC, INT, RECHARGE, SERIAL, SOLDE, TENS."
)


class NotAV1Releve(Exception):
    """Dossier qui n'est pas une relève V1 valable (nom ou contenu)."""


def v1_subdirs(folder: Path) -> dict[str, Path]:
    """Sous-dossiers de catégorie présents (nom en majuscules -> chemin), quelle que soit la casse."""
    out: dict[str, Path] = {}
    try:
        for p in sorted(folder.iterdir()):
            if p.is_dir() and p.name.upper() in CATEGORIES and p.name.upper() not in out:
                out[p.name.upper()] = p
    except OSError:
        pass
    return out


def looks_like_v1(folder: Path) -> bool:
    return bool(v1_subdirs(folder))


def is_v1_name(name: str) -> bool:
    return FOLDER_RE.fullmatch(name) is not None


def _natural_key(p: Path):
    """ENERGIE2.txt avant ENERGIE10.txt."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


class ReleveV1:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.nr = folder.name[2:]
        self.dirs = v1_subdirs(folder)
        self.forfaits = _read_forfaits(folder)
        self._cache: dict[str, list[list[str]]] = {}
        self._compact: dict[str, list[list[str]]] = {}
        self._locks = {c: threading.Lock() for c in CATEGORIES}

    def has(self, cat: str) -> bool:
        return cat in self.dirs

    def files(self, cat: str) -> list[Path]:
        d = self.dirs.get(cat)
        if d is None:
            return []
        try:
            return sorted((f for f in d.iterdir() if f.is_file() and f.suffix.lower() == ".txt"), key=_natural_key)
        except OSError:
            return []

    def lines(self, cat: str) -> list[list[str]]:
        """Toutes les lignes non vides de la catégorie, champs nettoyés, champs vides gardés
        (lecture de ``V1EventAnalyzer.readLines``)."""
        rows = self._cache.get(cat)
        if rows is not None:
            return rows
        with self._locks[cat]:
            rows = self._cache.get(cat)
            if rows is None:
                rows = []
                for f in self.files(cat):
                    with open(f, encoding="utf-8", errors="replace") as fh:
                        for line in fh:
                            if line.strip():
                                rows.append([t.strip() for t in line.split(";")])
                self._cache[cat] = rows
        return rows

    def compact(self, cat: str) -> list[list[str]]:
        """Mêmes lignes sans les champs vides (lecture de ``V1ResultsActivity``)."""
        rows = self._compact.get(cat)
        if rows is None:
            rows = [[t for t in r if t] for r in self.lines(cat)]
            self._compact[cat] = rows
        return rows

    def line_count(self) -> int:
        return sum(len(v) for v in self._cache.values())


def load_releve_v1(folder: str | Path) -> ReleveV1:
    """Vérifie le nom et le contenu du dossier ; les fichiers sont lus plus tard, à la demande."""
    folder = Path(folder)
    if not folder.is_dir():
        raise NotAV1Releve(f"Dossier introuvable : {folder}")
    if not is_v1_name(folder.name):
        raise NotAV1Releve(
            f"Le dossier « {folder.name} » n'est pas nommé comme une relève V1.\n\n{NAMING_HELP}\n\n"
            "Renommez le dossier (par exemple « NR12 » pour le NR 12), puis importez-le de nouveau.")
    if not looks_like_v1(folder):
        raise NotAV1Releve(
            f"Le dossier « {folder.name} » ne contient aucun sous-dossier de relève V1.\n\n{NAMING_HELP}")
    return ReleveV1(folder)


def _read_forfaits(folder: Path) -> dict[str, str]:
    """Fichier forfait_NR… facultatif : lignes « Client 1:ECO » (secours de l'application)."""
    out: dict[str, str] = {}
    try:
        f = next((p for p in folder.iterdir() if p.is_file() and p.name.startswith("forfait_NR")), None)
    except OSError:
        f = None
    if f is None:
        return out
    for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
        if ":" in line:
            a, b = line.split(":", 1)
            out[a.replace("Client ", "", 1).strip().zfill(2)] = b.strip()
    return out
