"""
fn_leCEST – Python ekvivalent Power Query funkcije fn_leCEST.

Določi, ali je podani datetime v poletnem času (CEST = UTC+2) ali
zimskem času (CET = UTC+1) po pravilih EU:
  - CEST začne: zadnja nedelja v marcu ob 02:00 (lokalni čas)
  - CET začne:  zadnja nedelja v oktobru ob 03:00 (CEST = 02:00 UTC)

Rezultat:
  True  → CEST (UTC+2), UTC_Odmik = "UTC+2 (CEST)", Odmik_Ur = 2
  False → CET  (UTC+1), UTC_Odmik = "UTC+1 (CET)",  Odmik_Ur = 1
"""

from __future__ import annotations

import calendar
from datetime import date, datetime, time


def _zadnja_nedelja(leto: int, mesec: int) -> date:
    """Vrni datum zadnje nedelje v danem mesecu."""
    _, zadnji_dan = calendar.monthrange(leto, mesec)
    d = date(leto, mesec, zadnji_dan)
    # Pomakni nazaj do nedelje (weekday 6)
    d = d.replace(day=zadnji_dan - (d.weekday() + 1) % 7)
    return d


def cest_zacetek(leto: int) -> datetime:
    """Zadnja nedelja marca ob 02:00 – prehod CET→CEST."""
    return datetime.combine(_zadnja_nedelja(leto, 3), time(2, 0, 0))


def cest_konec(leto: int) -> datetime:
    """Zadnja nedelja oktobra ob 03:00 – prehod CEST→CET."""
    return datetime.combine(_zadnja_nedelja(leto, 10), time(3, 0, 0))


def je_cest(dt: datetime) -> bool:
    """
    Vrni True, če je dt v poletnem času (CEST, UTC+2).

    Upošteva lokalni čas brez timezone-aware objektov (ekvivalent PQ fn_leCEST).
    Med prehodom naprej (02:00–03:00 zadnje nedelje marca) → CEST.
    Med prehodom nazaj (02:00–03:00 zadnje nedelje oktobra) → CET (ponavljanje).
    """
    leto = dt.year
    start = cest_zacetek(leto)
    end   = cest_konec(leto)
    return start <= dt < end


def odmik_ur(dt: datetime) -> int:
    """Vrni UTC odmik v urah: 2 (CEST) ali 1 (CET)."""
    return 2 if je_cest(dt) else 1


def utc_odmik_beseda(dt: datetime) -> str:
    """Vrni besedilni UTC odmik, npr. 'UTC+2 (CEST)' ali 'UTC+1 (CET)'."""
    return "UTC+2 (CEST)" if je_cest(dt) else "UTC+1 (CET)"


def dst_prehod(dt: datetime) -> str | None:
    """
    Vrni opis DST prehoda, če je dt v prehodnem oknu, sicer None.
    Ekvivalent stolpca DST_Prehod v q_koledar.
    """
    leto = dt.year
    datum = dt.date()
    ura   = dt.time()

    zn = _zadnja_nedelja(leto, 3)
    zo = _zadnja_nedelja(leto, 10)

    if datum == zn and time(2, 0, 0) <= ura < time(3, 0, 0):
        return "Preskok naprej"
    if datum == zo and time(2, 0, 0) <= ura < time(3, 0, 0):
        return "Ponavljanje"
    return None
