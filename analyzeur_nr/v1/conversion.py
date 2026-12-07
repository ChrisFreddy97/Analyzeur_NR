"""Conversion d'une relève V1 en relève V2.

Une relève V1 est affichée exactement comme une relève V2 (mêmes vues, mêmes calculs, même style) :
ses fichiers texte sont traduits en lignes du modèle V2 (``v2/decoder.py``) :

    ENERGIE  E;date;Cl01..Cl06            -> E01..E06  (Wh, cumul de la journée)
    SOLDE    S;date;Cl01..Cl06            -> C01..C06  (crédit en jours)
    TENS     T;date;inst;min;max          -> T         (instantanée, min et max de la mesure, en mV)
    EVENT    E;date;état;ID;valeur;cpt    -> EvNR (délestages) et EC (alertes des clients)
    RECHARGE R;date;code;type;résultat;client;ID;jours;forfait -> R

Les catégories FONC, INT et SERIAL n'ont pas d'équivalent V2 : elles ne sont pas affichées.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from ..v2.constants import CLIENTS, forfait_name
from ..v2.decoder import ClientEventRow, MeasureRow, NrEventRow, RechargeRow, Row, TensionRow
from ..v2.releve import ReleveV2
from .releve import ReleveV1, load_releve_v1

# État V1 (en minuscules, sans accents) -> état V2
_CLIENT_STATES = (
    ("suspendp", "Puissance Dépassée", "A"),
    ("suspende", "Énergie Épuisée", "Wh"),
    ("surcharge", "Surcharge", "A"),
    ("creditnul", "Crédit Nul", ""),
    ("credit nul", "Crédit Nul", ""),
    ("crédit nul", "Crédit Nul", ""),
)


def _num(s: str | None) -> float | None:
    if s is None:
        return None
    try:
        return float(s.strip().replace(",", "."))
    except ValueError:
        return None


# Horloge de contrôleur déréglée (remise à zéro en 2000, 2010…) : toute ligne datée d'avant cette
# année est fausse et ignorée. Sinon une relève irait par exemple du 01/01/2000 au 07/11/2025.
MIN_YEAR = 2017


def _parse(s: str) -> datetime | None:
    s = s.strip()
    for fmt, n in (("%Y-%m-%d %H:%M:%S", 19), ("%Y-%m-%d %H:%M", 16), ("%Y-%m-%d", 10)):
        try:
            return datetime.strptime(s[:n], fmt)
        except ValueError:
            continue
    return None


def _ts(s: str) -> datetime | None:
    """Date d'une ligne ; None si illisible ou fausse (avant 2017)."""
    ts = _parse(s)
    return None if ts is None or ts.year < MIN_YEAR else ts


def count_false_dates(r: ReleveV1) -> int:
    """Lignes ignorées car datées d'une année d'horloge déréglée (toutes catégories converties)."""
    n = 0
    for cat in ("ENERGIE", "SOLDE", "TENS", "EVENT", "RECHARGE"):
        for parts in r.lines(cat):
            date = next((p for p in parts[:2] if p[:1].isdigit()), None)
            ts = _parse(date) if date else None
            if ts is not None and ts.year < MIN_YEAR:
                n += 1
    return n


def _date_time(ts: datetime) -> tuple[str, str]:
    return f"{ts:%d/%m/%Y}", f"{ts:%H:%M}"


def _round(value: float, decimals: int) -> int | float:
    """Arrondi au plus proche, moitié vers le haut (comme l'application) ; entier si 0 décimale."""
    q = 10 ** decimals
    v = int(abs(value) * q + 0.5) / q
    v = -v if value < 0 else v
    return int(v) if decimals == 0 or float(v).is_integer() else v


def _measure(ts: datetime, value: float, decimals: int = 0) -> MeasureRow:
    return MeasureRow(*_date_time(ts), ts, _round(value, decimals), "")


def _client_of(raw_id: str) -> str | None:
    """Client 1 à 6 : dernier chiffre de l'ID de l'évènement (741 -> 01), comme l'application."""
    raw_id = raw_id.strip()
    if raw_id and raw_id[-1] in "123456":
        return f"0{raw_id[-1]}"
    return None


def _per_client(r: ReleveV1, cat: str, key: str, data: dict[str, list[Row]], decimals: int) -> None:
    for parts in r.lines(cat):
        if len(parts) < 3:
            continue
        ts = _ts(parts[1])
        if ts is None:
            continue
        for i, client in enumerate(CLIENTS):
            v = _num(parts[2 + i]) if 2 + i < len(parts) else None
            if v is not None:
                data[f"{key}{client}"].append(_measure(ts, v, decimals))


def _events(r: ReleveV1, data: dict[str, list[Row]]) -> None:
    for parts in r.lines("EVENT"):
        if len(parts) < 3:
            continue
        ts = _ts(parts[1])
        if ts is None:
            continue
        name = parts[2].strip()
        low = name.lower()
        value = _num(parts[4]) if len(parts) > 4 else None
        date, time = _date_time(ts)
        if "lestage" in low:
            etat = "Délestage Total" if "total" in low else "Délestage Partiel" if "partiel" in low else name
            data["EvNR"].append(NrEventRow(date, time, ts, etat, f"{value or 0.0:.1f}V", "", value))
            continue
        client = _client_of(parts[3]) if len(parts) > 3 else None
        if client is None:
            continue
        etat, unit = next(((e, u) for key, e, u in _CLIENT_STATES if key in low), (name, ""))
        if unit == "Wh":
            courant = f"{int(value or 0)} Wh"
        elif unit == "A":
            courant = f"{value or 0.0:.1f}A"
        else:
            courant = ""
        data["EC"].append(ClientEventRow(date, time, ts, client, etat, courant, "",
                                         value if unit and value else None, unit))


def _recharges(r: ReleveV1, data: dict[str, list[Row]]) -> dict[str, list[tuple[datetime, bool, str]]]:
    """Recharges ; renvoie, par client, les recharges dont la colonne forfait est remplie
    (date, réussie, nom du forfait), toutes dates confondues."""
    candidates: dict[str, list[tuple[datetime, bool, str]]] = {}
    for parts in r.lines("RECHARGE"):
        parts = [t for t in parts if t]           # champs vides ignorés, comme l'application
        p = parts[1:] if parts and parts[0] == "R" else parts
        if len(p) < 5:
            continue
        ts = _ts(p[0])
        if ts is None:
            continue
        code, kind, result = p[1], p[2], p[3]
        n = _num(p[4].replace("Cl", "")) if len(p) > 4 else None
        client = f"{int(n):02d}" if n is not None and 1 <= n <= 6 else ""
        id_recharge = p[5] if len(p) > 5 else ""
        days = int(_num(p[6]) or 0) if len(p) > 6 else 0
        fid = _num(p[7]) if len(p) > 7 else None
        forfait = forfait_name(int(fid), p[7]) if fid is not None else (p[7] if len(p) > 7 else "--")
        ok = "ussi" in result.lower()
        type_code = "RECHARGE" if ok else f"{kind} ({result})".strip()
        details = f"Cl.{int(n) if n is not None else '?'} | +{days} Cred."
        infos = f"Code:{code} | {forfait}"
        data["R"].append(RechargeRow(*_date_time(ts), ts, type_code, id_recharge, details, infos,
                                     client, ok and bool(client)))
        if client and len(p) > 7 and p[7]:
            candidates.setdefault(client, []).append((ts, ok, forfait))
    return candidates


def client_forfaits(r: ReleveV1, candidates: dict[str, list[tuple[datetime, bool, str]]]
                    ) -> tuple[dict[str, str], dict[str, str]]:
    """Forfait de chaque client, règle de l'application (``V1ResultsActivity.latestForfaitId`` et
    ``clientForfaitName``) : colonne « Forfait » de la recharge réussie la plus récente, sinon de la
    recharge la plus récente (toutes dates) ; à défaut, fichier ``forfait_NR…`` (sauf « Inconnu »).
    Renvoie (forfaits, provenance de chaque forfait)."""
    forfaits: dict[str, str] = {}
    sources: dict[str, str] = {}
    for client in CLIENTS:
        rows = sorted(candidates.get(client, []), key=lambda x: x[0], reverse=True)
        best = next((x for x in rows if x[1]), rows[0] if rows else None)
        if best is not None:
            forfaits[client] = best[2]
            kind = "recharge" if best[1] else "recharge (non réussie)"
            sources[client] = f"Dernière {kind} du {best[0]:%d/%m/%Y}"
            continue
        name = r.forfaits.get(client, "").strip()
        if name and name != "Inconnu":
            forfaits[client] = name
            sources[client] = "Fichier forfait du NR"
    return forfaits, sources


def v1_to_v2(r: ReleveV1) -> ReleveV2:
    data: dict[str, list[Row]] = {f"{k}{c}": [] for k in ("E", "C") for c in CLIENTS}
    data.update(T=[], EvNR=[], EC=[], R=[])
    # Énergie au Wh près (les fichiers V1 ont des décimales : 213.92), comme les Wh entiers de la V2 ;
    # crédit à 0,1 jour près
    _per_client(r, "ENERGIE", "E", data, 0)
    _per_client(r, "SOLDE", "C", data, 1)
    # Tension : valeur instantanée, min, max. Par jour : min des min, max des max, moyenne des
    # valeurs instantanées (v2/technique.py)
    for parts in r.lines("TENS"):
        ts = _ts(parts[1]) if len(parts) > 2 else None
        v = _num(parts[2]) if ts is not None else None
        if ts is None or v is None:
            continue
        low = _num(parts[3]) if len(parts) > 3 else None
        high = _num(parts[4]) if len(parts) > 4 else None
        data["T"].append(TensionRow(*_date_time(ts), ts, round(v * 1000), "",
                                    round(low * 1000) if low is not None else None,
                                    round(high * 1000) if high is not None else None))
    _events(r, data)
    candidates = _recharges(r, data)
    for rows in data.values():
        rows.sort(key=lambda x: x.ts)

    # Période de la relève : des premières aux dernières mesures (énergie, crédit, tension, évènements)
    stamps = [rows[i].ts for k, rows in data.items() if k != "R" and rows for i in (0, -1)]
    if not stamps:
        stamps = [x.ts for x in data["R"]] or [datetime.now()]
    start = datetime.combine(min(stamps).date(), datetime.min.time())
    end = datetime.combine(max(stamps).date(), datetime.min.time()) + timedelta(days=1, microseconds=-1)

    forfaits, sources = client_forfaits(r, candidates)

    # Fichiers « présents » : la catégorie V1 d'origine, pour les messages « fichier non disponible »
    files: dict[str, Path] = {}
    source = {"E": "ENERGIE", "C": "SOLDE", "T": "TENS", "EvNR": "EVENT", "EC": "EVENT", "R": "RECHARGE"}
    for key in data:
        cat = source[key if key in source else key[0]]
        if r.has(cat):
            files[key] = r.dirs[cat]

    return ReleveV2(folder=r.folder, nr=r.nr, start=start, end=end, forfaits=forfaits,
                    voltage_inst=None, voltage_date=None, data=data, files=files, version="V1",
                    forfait_sources=sources, ignored_rows=count_false_dates(r))


def load_v1_as_v2(folder: str | Path) -> ReleveV2:
    """Vérifie le dossier V1 (nom ``NR<n>``, sous-dossiers) puis le convertit. Peut être long sur une
    grosse relève : à appeler hors du thread de l'interface."""
    return v1_to_v2(load_releve_v1(folder))
