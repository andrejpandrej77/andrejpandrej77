"""
q_koledar – Python ekvivalent Power Query q_koledar.

Generira tabelo vseh 15-minutnih intervalov za dano leto z vsemi stolpci:
  DateTime, Datum, Vikend, ImePraznika, Praznik, DelaProstPraznik,
  Delavnik, DelaProstDan, Odmik_Ur, UTC_Odmik, DST_Prehod,
  SezonaHi, SezonaLo, CasovniBlok

Prazniki so določeni za vsako leto posebej.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from .fn_leCEST import je_cest, odmik_ur, utc_odmik_beseda, dst_prehod
from .tarihe import casovni_blok, je_visja_sezona, je_dela_prost


# ---------------------------------------------------------------------------
# Prazniki
# ---------------------------------------------------------------------------

# Fiksni državni prazniki (mesec, dan) – isti vsako leto
_FIKSNI_PRAZNIKI: Dict[tuple, str] = {
    (1,  1):  "Novo leto",
    (1,  2):  "Novo leto",
    (2,  8):  "Prešernov dan",
    (4,  27): "Dan upora proti okupatorju",
    (5,  1):  "Praznik dela",
    (5,  2):  "Praznik dela",
    (6,  25): "Dan državnosti",
    (8,  15): "Marijino vnebovzetje",
    (10, 31): "Dan reformacije",
    (11, 1):  "Dan spomina na mrtve",
    (12, 25): "Božič",
    (12, 26): "Dan samostojnosti in enotnosti",
}

# Gibljivi prazniki po letih (Velika noč + ponedeljek + Binkošti)
_GIBLJIVI: Dict[int, Dict[tuple, str]] = {
    2024: {
        (3, 31): "Velika noč",
        (4,  1): "Velikonočni ponedeljek",
        (5, 19): "Binkošti",
    },
    2025: {
        (4, 20): "Velika noč",
        (4, 21): "Velikonočni ponedeljek",
        (6,  8): "Binkošti",
    },
    2026: {
        (4,  5): "Velika noč",
        (4,  6): "Velikonočni ponedeljek",
        (5, 24): "Binkošti",
    },
    2027: {
        (3, 28): "Velika noč",
        (3, 29): "Velikonočni ponedeljek",
        (5, 16): "Binkošti",
    },
    2028: {
        (4, 16): "Velika noč",
        (4, 17): "Velikonočni ponedeljek",
        (6,  4): "Binkošti",
    },
}


def prazniki_za_leto(leto: int) -> Dict[date, str]:
    """
    Vrni slovar {datum: ime_praznika} za dano leto.
    Gibljivi prazniki so podprti za leta 2024–2028.
    """
    rezultat: Dict[date, str] = {}
    for (m, d), ime in _FIKSNI_PRAZNIKI.items():
        try:
            rezultat[date(leto, m, d)] = ime
        except ValueError:
            pass  # prestopno leto ali neveljaven datum
    for (m, d), ime in _GIBLJIVI.get(leto, {}).items():
        rezultat[date(leto, m, d)] = ime
    return rezultat


# ---------------------------------------------------------------------------
# Vrstica koledarja
# ---------------------------------------------------------------------------

@dataclass
class KoledarVrstica:
    """Ena vrstica v q_koledar tabeli (en 15-minutni interval)."""
    DateTime:         datetime
    Datum:            date
    Vikend:           int          # 0/1
    ImePraznika:      Optional[str]
    Praznik:          int          # 0/1
    DelaProstPraznik: int          # 0/1 (praznik in NI vikend)
    Delavnik:         int          # 0/1
    DelaProstDan:     int          # 0/1
    Odmik_Ur:         int          # 1 ali 2
    UTC_Odmik:        str          # "UTC+1 (CET)" ali "UTC+2 (CEST)"
    DST_Prehod:       Optional[str]
    SezonaHi:         int          # 0/1
    SezonaLo:         int          # 0/1
    CasovniBlok:      int          # 1–5


# ---------------------------------------------------------------------------
# Generator
# ---------------------------------------------------------------------------

def generiraj_koledar(leto: int) -> List[KoledarVrstica]:
    """
    Generiraj vse 15-minutne intervale za dano leto.
    Ekvivalent Power Query q_koledar.

    Args:
        leto: Leto (npr. 2026).

    Returns:
        Seznam KoledarVrstica, urejen po DateTime.
    """
    prazniki = prazniki_za_leto(leto)
    vrstice: List[KoledarVrstica] = []

    start = datetime(leto, 1, 1, 0, 0, 0)
    end   = datetime(leto, 12, 31, 23, 45, 0)
    korak = timedelta(minutes=15)

    dt = start
    while dt <= end:
        datum       = dt.date()
        vikend      = 1 if datum.weekday() >= 5 else 0
        ime_praznika = prazniki.get(datum)
        praznik     = 1 if ime_praznika is not None else 0
        dela_prost_praznik = 1 if praznik == 1 and vikend == 0 else 0
        delavnik    = 1 if vikend == 0 and praznik == 0 else 0
        dela_prost_dan = 1 if vikend == 1 or praznik == 1 else 0

        je_cest_flag = je_cest(dt)
        odmik        = odmik_ur(dt)
        utc_odmik    = utc_odmik_beseda(dt)
        dst          = dst_prehod(dt)

        sezona_hi = 1 if je_visja_sezona(datum.month) else 0
        sezona_lo = 1 - sezona_hi

        blok = casovni_blok(
            ura=dt.hour,
            mesec=datum.month,
            dan_v_tednu=datum.weekday(),
            je_praznik=bool(praznik),
        )

        vrstice.append(KoledarVrstica(
            DateTime=dt,
            Datum=datum,
            Vikend=vikend,
            ImePraznika=ime_praznika,
            Praznik=praznik,
            DelaProstPraznik=dela_prost_praznik,
            Delavnik=delavnik,
            DelaProstDan=dela_prost_dan,
            Odmik_Ur=odmik,
            UTC_Odmik=utc_odmik,
            DST_Prehod=dst,
            SezonaHi=sezona_hi,
            SezonaLo=sezona_lo,
            CasovniBlok=blok,
        ))
        dt += korak

    return vrstice


def v_slovar(vrstice: List[KoledarVrstica]) -> List[dict]:
    """Pretvori seznam KoledarVrstica v seznam slovarjev (za pandas, CSV …)."""
    from dataclasses import asdict
    return [asdict(v) for v in vrstice]
