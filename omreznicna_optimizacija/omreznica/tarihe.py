"""
Tarifni podatki za omrežnino električne energije (Slovenija).

Vir: Akt o metodologiji za obračun omrežnine (AGEN-RS), veljavnost od 1. 1. 2024.

Bloki (1 = najdražji, 5 = najcenejši):
  - Blok 1: višja sezona, delavnik, koničke ure (07–14 in 16–20)
  - Blok 2: višja sezona, delavnik, vmesne ure  |  nižja sezona, delavnik, koničke
  - Blok 3: višja sezona, dela prost vmesne  |  nižja sezona, delavnik, vmesne
  - Blok 4: višja sezona, dela prost nočne   |  nižja sezona, dela prost vmesne
  - Blok 5: nižja sezona, dela prost, nočne ure

Sezona:
  - Višja (SezonaHi): november, december, januar, februar
  - Nižja (SezonaLo): preostali meseci

Dela prost dan = vikend (sob/ned) ALI praznik.

Logika direktno povzeta iz Power Query q_koledar.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

# ---------------------------------------------------------------------------
# Stroški omrežnine za nizkonapetostni priključek
# (EUR/kW/mesec za moč, EUR/kWh za energijo)
# – orientacijske vrednosti po metodologiji AGEN-RS 2024
# ---------------------------------------------------------------------------

# blok -> (cena_moci EUR/kW/mesec, cena_energije EUR/kWh)
CENE_BLOKOV: Dict[int, Tuple[float, float]] = {
    1: (8.60,  0.02200),
    2: (4.30,  0.01100),
    3: (1.80,  0.00600),
    4: (0.90,  0.00300),
    5: (0.00,  0.00100),
}


# ---------------------------------------------------------------------------
# Pomožne funkcije
# ---------------------------------------------------------------------------

def je_visja_sezona(mesec: int) -> bool:
    """Višja sezona = november, december, januar, februar."""
    return mesec in (11, 12, 1, 2)


def je_dela_prost(dan_v_tednu: int, je_praznik: bool = False) -> bool:
    """
    Dela prost dan = vikend (sob=5, ned=6) ali praznik.
    dan_v_tednu: 0=ponedeljek … 6=nedelja (Python weekday()).
    """
    return dan_v_tednu >= 5 or je_praznik


def casovni_blok(ura: int, mesec: int, dan_v_tednu: int, je_praznik: bool = False) -> int:
    """
    Izračunaj tarifni blok (1–5) po logiki q_koledar.

    Args:
        ura:          Ura dneva (0–23).
        mesec:        Mesec (1–12).
        dan_v_tednu:  Python weekday() – 0=pon … 6=ned.
        je_praznik:   True, če je dan državni praznik.

    Returns:
        Tarifni blok 1–5.
    """
    h = ura
    dela_prost = je_dela_prost(dan_v_tednu, je_praznik)
    visja = je_visja_sezona(mesec)

    if visja:
        if dela_prost:
            # Višja sezona | Dela prost dan
            if h < 6 or h >= 22:
                return 4
            if h < 7 or (20 <= h < 22):
                return 3
            if 14 <= h < 16:
                return 3
            return 2   # 7–14 in 16–20
        else:
            # Višja sezona | Delavnik
            if h < 6 or h >= 22:
                return 3
            if h < 7 or (20 <= h < 22):
                return 2
            if 7 <= h < 14:
                return 1
            if 16 <= h < 20:
                return 1
            return 2   # 14–16
    else:
        if dela_prost:
            # Nižja sezona | Dela prost dan
            if h < 6 or h >= 22:
                return 5
            if h < 7 or (20 <= h < 22):
                return 4
            if 14 <= h < 16:
                return 4
            return 3   # 7–14 in 16–20
        else:
            # Nižja sezona | Delavnik
            if h < 6 or h >= 22:
                return 4
            if h < 7 or (20 <= h < 22):
                return 3
            if 7 <= h < 14:
                return 2
            if 16 <= h < 20:
                return 2
            return 3   # 14–16


# Ohrani staro ime za združljivost
def blok_za_uro(ura: int, mesec: int, dan_v_tednu: int, je_praznik: bool = False) -> int:
    """Alias za casovni_blok – za nazadnjo združljivost."""
    return casovni_blok(ura, mesec, dan_v_tednu, je_praznik)


# ---------------------------------------------------------------------------
# Podatkovni razred za agregacijo po bloku
# ---------------------------------------------------------------------------

@dataclass
class TarifniBlok:
    """Agregiran podatek o porabi/moči v enem tarifnem bloku."""
    blok: int
    energija_kwh: float = 0.0
    max_moc_kw: float = 0.0

    @property
    def strosek_energije(self) -> float:
        _, ce = CENE_BLOKOV[self.blok]
        return self.energija_kwh * ce

    @property
    def strosek_moci(self) -> float:
        cm, _ = CENE_BLOKOV[self.blok]
        return self.max_moc_kw * cm

    @property
    def skupni_strosek(self) -> float:
        return self.strosek_energije + self.strosek_moci
