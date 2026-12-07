"""Décodage des fichiers bruts d'une relève V2.

Portage de ``AnalysisResultActivity.parseFileToRows`` de l'application NanoConnect.
Chaque fichier contient, après la ligne ``=== DONNÉES BRUTES ===``, des octets hexadécimaux
séparés par des espaces. Les marqueurs reconnus :

    A2 B2 C2 D2 E2 F2  + 5 octets   repère de temps : JJ MM AA HH MM
    A3 / B3 / C3       + 5 octets   JJ MM AA + valeur 16 bits (énergie / crédit / tension)
    (sans marqueur)      5 octets   bloc suivant : JJ MM AA + valeur 16 bits
    D3                 + 8 octets   évènement NR
    E3                 + 9 octets   évènement client
    F3                 + 12 octets  recharge
    FF                              octet de remplissage, ignoré

Points repris tels quels de l'application (à confirmer avec le firmware) :
  * les dates des marqueurs x2 / x3 / E3 sont lues en décimal (BCD : ``15`` = 15),
    celles des marqueurs D3 / F3 en hexadécimal (``15`` = 21) ;
  * l'heure des valeurs A3 / B3 / C3 n'est pas transmise : elle est reconstituée
    (+1 h par bloc dans la même journée, 00:00 au changement de date) ;
  * un bloc sans marqueur n'est accepté que si son année est celle du début de la relève.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path

from .constants import forfait_name

_DIGITS = re.compile(r"[0-9]+")
_TIME_MARKERS = {"D2", "E2", "A2", "B2", "C2", "F2"}
_VALUE_MARKERS = {"A3", "B3", "C3"}


class FileKind(Enum):
    """Type de fichier, déduit de son nom."""

    ENERGY = "E"      # E01_…  à E06_…
    CREDIT = "C"      # C01_…  à C06_…
    TENSION = "T"     # T_…
    EVNR = "EvNR"     # EvNR_…
    EC = "EC"         # EC_…
    RECHARGE = "R"    # R_…

    @property
    def value_marker(self) -> str | None:
        return {FileKind.ENERGY: "A3", FileKind.CREDIT: "B3", FileKind.TENSION: "C3"}.get(self)


_FILE_PATTERNS: list[tuple[re.Pattern[str], FileKind]] = [
    (re.compile(r"^E(0[1-6])_", re.I), FileKind.ENERGY),
    (re.compile(r"^C(0[1-6])_", re.I), FileKind.CREDIT),
    (re.compile(r"^T_", re.I), FileKind.TENSION),
    (re.compile(r"^EvNR_", re.I), FileKind.EVNR),
    (re.compile(r"^EC_", re.I), FileKind.EC),
    (re.compile(r"^R_", re.I), FileKind.RECHARGE),
]


def classify_file(name: str) -> tuple[FileKind, str | None] | None:
    """(type, n° client) d'un fichier de relève V2, ou None s'il n'en est pas un."""
    for pattern, kind in _FILE_PATTERNS:
        m = pattern.match(name)
        if m:
            return kind, (m.group(1) if m.groups() else None)
    return None


# ---------------------------------------------------------------------------
# Lignes décodées
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Row:
    date: str                 # JJ/MM/AAAA
    time: str                 # HH:MM
    ts: datetime | None       # None si la date est invalide (ligne exclue de la période)


@dataclass(frozen=True)
class MeasureRow(Row):
    """Valeur horaire : énergie (Wh), crédit (jours) ou tension (mV)."""
    value: int
    hex_value: str


@dataclass(frozen=True)
class TensionRow(MeasureRow):
    """Mesure de tension V1 : valeur instantanée (``value``), plus le min et le max relevés (mV)."""
    low: int | None = None
    high: int | None = None


@dataclass(frozen=True)
class NrEventRow(Row):
    etat: str                 # NORMAL / Délestage Total / Délestage Partiel
    t_batt: str               # ex. « 13.2V »
    state_hex: str
    voltage: float | None = None    # tension batterie (V)


@dataclass(frozen=True)
class ClientEventRow(Row):
    client: str               # octet brut, ex. « 01 »
    etat: str                 # ex. « Surcharge, Puissance Dépassée »
    courant: str              # « 2.3A » ou « 150 Wh »
    state_hex: str
    value: float | None = None      # valeur relevée : Wh (énergie épuisée) ou A
    unit: str = ""                  # « Wh » ou « A »


@dataclass(frozen=True)
class RechargeRow(Row):
    type_code: str            # ex. « RECHARGE » ou « ÉCO/EP »
    id_recharge: str
    details: str              # colonne « Détails » de l'application
    infos: str                # colonne « Infos » de l'application
    client: str               # n° client sur 2 chiffres (recharges uniquement), sinon ""
    is_recharge: bool


# ---------------------------------------------------------------------------
# Conversions (équivalents de toIntOrNull() / toIntOrNull(16) en Kotlin)
# ---------------------------------------------------------------------------

def _dec(tok: str) -> int | None:
    return int(tok) if _DIGITS.fullmatch(tok) else None


def _hex(tok: str) -> int | None:
    try:
        return int(tok, 16)
    except ValueError:
        return None


def _pad2(n: int) -> str:
    return f"{n:02d}"


def _timestamp(date: str, time: str) -> datetime | None:
    try:
        return datetime.strptime(f"{date} {time}", "%d/%m/%Y %H:%M")
    except ValueError:
        return None


def _day(date: str) -> datetime | None:
    try:
        return datetime.strptime(date, "%d/%m/%Y")
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Décodage des champs
# ---------------------------------------------------------------------------

def decode_etat_nr(state_hex: str) -> str:
    v = _hex(state_hex)
    if v is None:
        return state_hex
    parts = []
    if v & 0x02:
        parts.append("Délestage Total")
    if v & 0x04:
        parts.append("Délestage Partiel")
    return " + ".join(parts) if parts else "NORMAL"


def decode_t_batt(pf: str, pb: str) -> str:
    v = _hex(pf + pb)
    return f"{(v / 100.0) if v is not None else 0.0:.1f}V"


def decode_etat_client(state_hex: str) -> str:
    v = _hex(state_hex)
    if v is None:
        return state_hex
    parts = []
    if not (v & 0x1E):  # ACTIF / INACTIF seulement s'il n'y a pas d'alerte
        parts.append("ACTIF" if v & 0x01 else "INACTIF")
    if v & 0x02:
        parts.append("Crédit Nul")
    if v & 0x04:
        parts.append("Énergie Épuisée")
    if v & 0x08:
        parts.append("Surcharge")
    if v & 0x10:
        parts.append("Puissance Dépassée")
    return ", ".join(parts)


def ec_value(pf: str, pb: str, state_hex: str) -> tuple[float, str]:
    """(valeur, unité) : énergie en Wh si énergie épuisée, sinon courant (mA) en A."""
    state = _hex(state_hex) or 0
    val = _hex(pf + pb) or 0
    return (float(val), "Wh") if state & 0x04 else (val / 1000.0, "A")


def format_ec_value(pf: str, pb: str, state_hex: str) -> str:
    """Énergie épuisée -> Wh ; sinon courant en mA affiché en A."""
    state = _hex(state_hex) or 0
    val = _hex(pf + pb) or 0
    if state & 0x04:
        return f"{val} Wh"
    return f"{val / 1000.0:.1f}A"


def _decode_recharge(p: list[str]) -> tuple[str, str, str, str, str, bool]:
    """(type, id, détails, infos, client, est_recharge) d'un bloc F3 (12 octets)."""
    type_int = _hex(p[5]) or 0
    id_hex = p[6] + p[7]
    id_val = _hex(id_hex)
    id_recharge = str(id_val) if id_val is not None else id_hex
    d1, d2, d3, d4 = p[8], p[9], p[10], p[11]

    def h(tok: str) -> int:
        return _hex(tok) or 0

    labels = []
    for bit, label in ((0x01, "RECHARGE"), (0x02, "ÉCO"), (0x04, "EP"), (0x08, "TOLÉRANCE"), (0x10, "FORFAIT")):
        if type_int & bit:
            labels.append(label)

    details = infos = ""
    if type_int & 0x01:
        details = f"Cl.{h(d1)} | +{h(d2)} Cred."
        infos = f"Durée:{h(d3)} | {forfait_name(_hex(d4), d4)}"
    elif type_int & 0x02:
        details = f"Mode:{'ON' if d2 == '01' else 'OFF'}"
        infos = f"P:{h(d3)}V | T:{h(d4)}V"
    elif type_int & 0x04:
        details = f"Type:{'Gratuit' if d2 == '01' else 'Payant'}"
        infos = f"Start:{h(d3)}h"
    elif type_int & 0x08:
        details = f"Tol.E:{h(d2)}"
        infos = f"Tol.P:{h(d3)}"
    elif type_int & 0x10:
        details = f"{forfait_name(_hex(d2), d2)} | {h(d3)}W"
        infos = f"{h(d4)}h/j"

    is_recharge = bool(type_int & 0x01)
    client = _pad2(h(d1)) if is_recharge else ""
    return "/".join(labels), id_recharge, details, infos, client, is_recharge


# ---------------------------------------------------------------------------
# Lecture d'un fichier
# ---------------------------------------------------------------------------

def _data_tokens(text: str) -> list[str]:
    """Octets situés après « DONNÉES BRUTES » (avec ou sans accent). Vide si absent."""
    tokens = text.split()
    for i in range(len(tokens) - 1):
        if tokens[i].upper() in ("DONNÉES", "DONNEES") and tokens[i + 1].upper() == "BRUTES":
            # Comme l'application : on saute le jeton suivant (« === »)
            return tokens[i + 3:]
    return []


# Évènements clients : chaque marqueur E3 ouvre une page de 7 enregistrements de 9 octets
# (JJ MM AA HH MM CLIENT ÉTAT VV VV). L'application ne lit que le premier : écart volontaire.
EC_PAGE_RECORDS = 7
# Tolérance autour de la période de la relève pour accepter la date d'un évènement client
EC_DATE_MARGIN = timedelta(days=2)


def _is_ec_record(buf: list[str]) -> bool:
    """Enregistrement d'évènement client plausible : date et heure en BCD valides."""
    if len(buf) != 9 or not all(t.isdigit() for t in buf[:5]):
        return False
    jj, mm, hh, mi = int(buf[0]), int(buf[1]), int(buf[3]), int(buf[4])
    return 1 <= jj <= 31 and 1 <= mm <= 12 and hh <= 23 and mi <= 59


def parse_text(text: str, kind: FileKind, expected_year: str | None,
               period: tuple[datetime, datetime] | None = None) -> list[Row]:
    """Décode le contenu d'un fichier brut.

    :param kind: type du fichier (seuls les blocs de ce type sont retenus)
    :param expected_year: année sur 2 chiffres du début de la relève (ex. « 26 »),
        utilisée pour valider les blocs sans marqueur
    :param period: début et fin de la relève. Si donnée, un évènement client est gardé si sa date
        tombe dans la période (± 2 jours) ; sinon, règle de l'application : écart de plus de 2 jours
        avec l'évènement précédent = date incohérente
    """
    tokens = _data_tokens(text)
    rows: list[Row] = []
    n = len(tokens)
    i = 0

    cur_h = cur_m = 0
    last_date: str | None = None
    last_marker_date: str | None = None
    time_set_by_marker = False

    def take(count: int) -> list[str]:
        nonlocal i
        buf = tokens[i:i + count]
        i += len(buf)
        return buf

    while i < n:
        part = tokens[i]
        i += 1
        if part == "FF":
            continue

        # --- Repère de temps : JJ MM AA HH MM ------------------------------
        if part in _TIME_MARKERS:
            buf = take(5)
            if len(buf) == 5:
                jj, mm = _dec(buf[0]) or 0, _dec(buf[1]) or 0
                if 1 <= jj <= 31 and 1 <= mm <= 12:
                    last_date = f"{_pad2(jj)}/{_pad2(mm)}/20{buf[2]}"
                    last_marker_date = last_date
                    cur_h = (_dec(buf[3]) or 0) % 24
                    cur_m = (_dec(buf[4]) or 0) % 60
                    time_set_by_marker = True

        # --- Recharge : JJ MM AA HH MM TYPE ID ID D1 D2 D3 D4 (hexadécimal) --
        elif part == "F3":
            buf = take(12)
            if kind is FileKind.RECHARGE and len(buf) == 12:
                jj, mm = _hex(buf[0]) or 0, _hex(buf[1]) or 0
                if 1 <= jj <= 31:
                    date = f"{_pad2(jj)}/{_pad2(mm)}/20{buf[2]}"
                    time = f"{_pad2((_hex(buf[3]) or 0) % 24)}:{_pad2((_hex(buf[4]) or 0) % 60)}"
                    type_code, id_r, details, infos, client, is_rech = _decode_recharge(buf)
                    rows.append(RechargeRow(date, time, _timestamp(date, time),
                                            type_code, id_r, details, infos, client, is_rech))

        # --- Évènement NR : JJ MM AA HH MM ÉTAT TB TB (hexadécimal) ---------
        elif part == "D3":
            buf = take(8)
            if kind is FileKind.EVNR and len(buf) == 8:
                jj, mm = _hex(buf[0]) or 0, _hex(buf[1]) or 0
                if 1 <= jj <= 31:
                    date = f"{_pad2(jj)}/{_pad2(mm)}/20{buf[2]}"
                    time = f"{_pad2((_hex(buf[3]) or 0) % 24)}:{_pad2((_hex(buf[4]) or 0) % 60)}"
                    rows.append(NrEventRow(date, time, _timestamp(date, time),
                                           decode_etat_nr(buf[5]), decode_t_batt(buf[6], buf[7]), buf[5],
                                           (_hex(buf[6] + buf[7]) or 0) / 100.0))

        # --- Évènement client : JJ MM AA HH MM CLIENT ÉTAT VV VV (BCD) -------
        elif part == "E3":
            page = [take(9)]
            if kind is FileKind.EC:
                # Suite de la page : enregistrements sans marqueur, jusqu'à 7 au total
                while len(page) < EC_PAGE_RECORDS and _is_ec_record(tokens[i:i + 9]):
                    page.append(take(9))
            for buf in page:
                if kind is not FileKind.EC or len(buf) != 9:
                    continue
                jj, mm = _dec(buf[0]) or 0, _dec(buf[1]) or 0
                if not 1 <= jj <= 31:
                    continue
                date = f"{_pad2(jj)}/{_pad2(mm)}/20{buf[2]}"
                day = _day(date)
                if period is not None:
                    # Date hors de la période de la relève : incohérente, ignorée
                    suspicious = day is None or not (
                        period[0] - EC_DATE_MARGIN <= day <= period[1] + EC_DATE_MARGIN)
                else:
                    # Règle de l'application : > 2 jours d'écart avec le repère précédent
                    suspicious = False
                    if last_marker_date is not None:
                        d2 = _day(last_marker_date)
                        if day is not None and d2 is not None and abs((day - d2).days) > 2:
                            suspicious = True
                if not suspicious:
                    time = f"{_pad2((_dec(buf[3]) or 0) % 24)}:{_pad2((_dec(buf[4]) or 0) % 60)}"
                    rows.append(ClientEventRow(date, time, _timestamp(date, time), buf[5],
                                               decode_etat_client(buf[6]),
                                               format_ec_value(buf[7], buf[8], buf[6]), buf[6],
                                               *ec_value(buf[7], buf[8], buf[6])))
                    last_marker_date = date

        # --- Valeur horaire (A3/B3/C3 ou bloc sans marqueur) ----------------
        elif part in _VALUE_MARKERS or 1 <= (_dec(part) or 0) <= 31:
            is_marker = part in _VALUE_MARKERS
            marker_type = part if is_marker else kind.value_marker
            buf = take(5) if is_marker else [part] + take(4)

            if marker_type is not None and marker_type == kind.value_marker and len(buf) == 5:
                jj, mm, aa = _dec(buf[0]) or 0, _dec(buf[1]) or 0, buf[2]
                date_match = 1 <= jj <= 31 and 1 <= mm <= 12 and aa == expected_year
                if is_marker or date_match:
                    date = f"{_pad2(jj)}/{_pad2(mm)}/20{aa}"
                    if last_date is not None and last_date != date:
                        cur_h = cur_m = 0
                    elif last_date is not None and not time_set_by_marker:
                        cur_h = (cur_h + 1) % 24
                    last_date = date
                    time_set_by_marker = False

                    hex_value = buf[3] + buf[4]
                    value = _hex(hex_value)
                    # Crédit > 300 jours : valeur aberrante, rejetée
                    if value is not None and not (kind is FileKind.CREDIT and value > 300):
                        time = f"{_pad2(cur_h)}:{_pad2(cur_m)}"
                        rows.append(MeasureRow(date, time, _timestamp(date, time), value, hex_value))

    return rows


def parse_file(path: Path, kind: FileKind, expected_year: str | None,
               period: tuple[datetime, datetime] | None = None) -> list[Row]:
    text = path.read_text(encoding="utf-8", errors="replace")
    return parse_text(text, kind, expected_year, period)
