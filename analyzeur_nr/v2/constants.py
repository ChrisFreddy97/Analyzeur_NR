"""Tables partagées de l'analyse V2 (reprises de l'application NanoConnect)."""

from __future__ import annotations

CLIENTS = ["01", "02", "03", "04", "05", "06"]

# Code forfait -> nom (utilisé pour décoder les recharges F3 ; « F.#<code> » si inconnu)
FORFAIT_NAMES: dict[int, str] = {
    1: "ECO",
    2: "ECLAIRAGE",
    3: "ECLAIRAGE +",
    4: "MULTIMEDIA",
    5: "MULTIMEDIA +",
    6: "PRENIUM",
    7: "ECLAIRAGE + PREF",
    8: "Eclairage Public 5h",
    9: "Eclairage Public Pref",
    12: "CONGEL",
    14: "FRIGO",
    16: "CSB",
    17: "CSB Congel",
    32: "CONGEL -5°C",
    34: "CONGEL -10°C",
}

# Énergie journalière de base (Wh) de chaque forfait, pour les futures vues commerciales.
# Forfait inconnu : 250 Wh (comme l'application).
FORFAIT_BASE_WH: dict[str, float] = {
    "ECO": 50,
    "ECLAIRAGE": 90,
    "ECLAIRAGE +": 150,
    "MULTIMEDIA": 210,
    "MULTIMEDIA +": 210,
    "PRENIUM": 500,
    "ECLAIRAGE + PREF": 150,
    "Eclairage Public 5h": 150,
    "Eclairage Public Pref": 150,
    "CONGEL": 1250,
    "FRIGO": 500,
    "CSB": 1250,
    "CSB Congel": 1250,
    "CONGEL -5°C": 1250,
    "CONGEL -10°C": 1250,
}
DEFAULT_BASE_WH = 250.0


def forfait_name(code: int | None, raw: str = "") -> str:
    """Nom d'un forfait à partir de son code (« F.#<code> » si inconnu)."""
    if code is None:
        return raw
    return FORFAIT_NAMES.get(code, f"F.#{code}")
