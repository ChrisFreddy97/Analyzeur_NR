"""Chargement d'un dossier de relève V2 (NR<n>_<jjMMaa>_<jjMMaa>)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .constants import CLIENTS, is_unknown_forfait
from .decoder import FileKind, Row, classify_file, parse_file

FOLDER_PATTERN = re.compile(r"^NR(\w*?)_(\d{6})_(\d{6})$")


class NotAV2Releve(ValueError):
    """Le dossier choisi n'est pas une relève V2."""


@dataclass
class ReleveV2:
    folder: Path
    nr: str                               # numéro du NR (chiffres du nom de dossier)
    start: datetime                       # début de la période, 00:00:00
    end: datetime                         # fin de la période, 23:59:59.999999
    forfaits: dict[str, str]              # « 01 » -> « ECO »
    voltage_inst: str | None              # ex. « 13.055 V »
    voltage_date: str | None
    # Lignes décodées par clé : « E01 »…« E06 », « C01 »…« C06 », « T », « EvNR », « EC », « R »
    data: dict[str, list[Row]] = field(default_factory=dict)
    files: dict[str, Path] = field(default_factory=dict)
    version: str = "V2"                   # « V1 » : relève V1 convertie (v1/conversion.py)
    forfait_sources: dict[str, str] = field(default_factory=dict)   # V1 : d'où vient le forfait
    ignored_rows: int = 0                 # V1 : lignes à date fausse (horloge déréglée) ignorées

    @property
    def total_days(self) -> int:
        return (self.end.date() - self.start.date()).days + 1

    def has_file(self, key: str) -> bool:
        return key in self.files

    def rows(self, key: str) -> list[Row]:
        return self.data.get(key, [])

    def client_label(self, client: str) -> str:
        """« Client 01 - ECO » (ou « Client 01 » si forfait inconnu), comme les onglets de l'application."""
        forfait = self.forfaits.get(client)
        return f"Client {client}" if is_unknown_forfait(forfait) else f"Client {client} - {forfait}"


def _data_key(kind: FileKind, client: str | None) -> str:
    return f"{kind.value}{client}" if client else kind.value


def is_v2_folder(folder: Path) -> bool:
    if FOLDER_PATTERN.match(folder.name):
        return True
    return folder.is_dir() and any(classify_file(f.name) for f in folder.iterdir() if f.is_file())


def load_releve(folder: str | Path) -> ReleveV2:
    folder = Path(folder)
    if not folder.is_dir():
        raise NotAV2Releve(f"Dossier introuvable : {folder}")

    m = FOLDER_PATTERN.match(folder.name)
    if not m:
        raise NotAV2Releve(
            f"« {folder.name} » n'est pas un dossier de relève V2 "
            "(nom attendu : NR<numéro>_<jjMMaa>_<jjMMaa>)."
        )
    raw_nr, start_s, end_s = m.groups()
    try:
        start = datetime.strptime(start_s, "%d%m%y")
        end = datetime.strptime(end_s, "%d%m%y") + timedelta(days=1) - timedelta(microseconds=1)
    except ValueError as exc:
        raise NotAV2Releve(f"Dates invalides dans le nom du dossier « {folder.name} ».") from exc

    nr = re.sub(r"\D", "", raw_nr) or raw_nr
    expected_year = start_s[4:6]

    releve = ReleveV2(
        folder=folder, nr=nr, start=start, end=end,
        forfaits=_read_forfaits(folder), voltage_inst=None, voltage_date=None,
    )
    releve.voltage_inst, releve.voltage_date = _read_voltage(folder)

    # Premier fichier trouvé pour chaque clé (comme l'application)
    for f in sorted(folder.iterdir(), key=lambda p: p.name):
        if not f.is_file():
            continue
        info = classify_file(f.name)
        if info is None:
            continue
        key = _data_key(*info)
        if key not in releve.files:
            releve.files[key] = f

    for key, f in releve.files.items():
        kind, _ = classify_file(f.name)  # type: ignore[misc]
        releve.data[key] = parse_file(f, kind, expected_year, (start, end))

    return releve


def _read_forfaits(folder: Path) -> dict[str, str]:
    """Fichier forfait_NR<n>.txt : lignes « Client 1:ECO »."""
    out: dict[str, str] = {}
    f = next((p for p in folder.iterdir() if p.is_file() and p.name.startswith("forfait_NR")), None)
    if f is None:
        return out
    for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
        if ":" in line:
            left, right = line.split(":", 1)
            num = left.replace("Client", "").strip().zfill(2)
            if num in CLIENTS:
                out[num] = right.strip()
    return out


def _read_voltage(folder: Path) -> tuple[str | None, str | None]:
    """Fichier voltage.txt : « 13.055 V|22/09/2026 08:57:25 »."""
    f = folder / "voltage.txt"
    if not f.is_file():
        return None, None
    text = f.read_text(encoding="utf-8", errors="replace").strip()
    value, _, date = text.partition("|")
    return (value.strip() or None), (date.strip() or None)
