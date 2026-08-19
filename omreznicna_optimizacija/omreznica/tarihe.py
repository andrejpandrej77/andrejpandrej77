"""
Tarifni podatki za omrežnino električne energije (Slovenija).

Vir: Splošni pogoji sistemskega operaterja / Akt o metodologiji za obračun omrežnine.
Veljavnost: od 1. 1. 2024 (5-blokovna tarifa).

Bloki:
  - Blok 1 (VT1): visoka tarifa, višja konična moč – najdražji
  - Blok 2 (VT2): visoka tarifa, srednja konična moč
  - Blok 3 (VT3): srednja tarifa, srednja konična moč
  - Blok 4 (VT4): nižja tarifa, nizka konična moč
  - Blok 5 (VT5): nočna / vikend tarifa – najcenejši

Razporeditev blokov po urah (delovni dan / vikend) in sezoni:
  - Visoka sezona: november – februar  (meseci 11,12,1,2)
  - Nizka sezona:  preostali meseci
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

# ---------------------------------------------------------------------------
# Stroški omrežnine za nizkonapetostni priključek (EUR/kW/mesec za moč,
# EUR/kWh za energijo) – orientacijske vrednosti po metodologiji AGEN-RS 2024.
# ---------------------------------------------------------------------------

# (blok: int 1–5) -> (cena_moci EUR/kW/mesec, cena_energije EUR/kWh)
CENE_BLOKOV: Dict[int, Tuple[float, float]] = {
    1: (8.60,  0.02200),
    2: (4.30,  0.01100),
    3: (1.80,  0.00600),
    4: (0.90,  0.00300),
    5: (0.00,  0.00100),
}

# ---------------------------------------------------------------------------
# Urna razporeditev blokov
# Oblika: {mesec: {dan_v_tednu: [blok_ura_0, blok_ura_1, ..., blok_ura_23]}}
# dan_v_tednu: 0=pon–pet (delovni), 6=sob+ned (vikend)
# ---------------------------------------------------------------------------

# Delovni dan, visoka sezona (nov–feb)
_DN_VS = [
    5, 5, 5, 5, 5, 5,   # 00–05
    4, 4, 3, 2, 1, 1,   # 06–11
    1, 1, 2, 2, 1, 1,   # 12–17
    1, 2, 2, 3, 4, 5,   # 18–23
]

# Delovni dan, nizka sezona (mar–okt)
_DN_NS = [
    5, 5, 5, 5, 5, 5,   # 00–05
    4, 4, 3, 3, 2, 2,   # 06–11
    2, 2, 3, 3, 2, 2,   # 12–17
    2, 3, 3, 4, 4, 5,   # 18–23
]

# Vikend + prazniki: vedno blok 5
_VIK = [5] * 24


def _je_visoka_sezona(mesec: int) -> bool:
    return mesec in (11, 12, 1, 2)


def _je_vikend(dan_v_tednu: int) -> bool:
    """dan_v_tednu: 0=ponedeljek … 6=nedelja"""
    return dan_v_tednu >= 5


def blok_za_uro(ura: int, mesec: int, dan_v_tednu: int) -> int:
    """Vrni tarifni blok (1–5) za dano uro, mesec in dan v tednu."""
    if _je_vikend(dan_v_tednu):
        return _VIK[ura]
    if _je_visoka_sezona(mesec):
        return _DN_VS[ura]
    return _DN_NS[ura]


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
