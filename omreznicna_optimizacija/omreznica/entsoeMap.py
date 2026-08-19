"""
entsoeMap.py – Python ekvivalent Power Query entsoeMap.

Dnevna statistika cen električne energije (pivot po urah + MAX/MIN/AVG/SPREAD/Δ AVG).
Ekvivalent logike iz PQ entsoeMap:
  - Privzeti trigger: "when_new_date" (samo ob novih podatkih)
  - Osnova: cene iz entsoe + Datum stolpec iz mojElektro
  - Za vsak nov dan: pivot (ure = stolpci), MAX, MIN, AVG, SPREAD, Δ AVG
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List, Optional

from .entsoe import ENTSOEVrstica


@dataclass
class EntsoeDnevnaStatistika:
    """Dnevna statistika cen za en dan."""
    Datum: date
    MAX: Optional[float] = None
    Ura_MAX: Optional[str] = None
    MIN: Optional[float] = None
    Ura_MIN: Optional[str] = None
    SPREAD: Optional[float] = None
    AVG: Optional[float] = None
    Delta_AVG: Optional[float] = None
    # Cene po urah (HH:MM → EUR/MWh)
    cene_po_urah: Dict[str, float] = field(default_factory=dict)


def _zaokrozi(v: Optional[float], n: int = 2) -> Optional[float]:
    if v is None:
        return None
    return round(v, n)


def izracunaj_entsoe_map(
    cene: List[ENTSOEVrstica],
    od: Optional[date] = None,
) -> List[EntsoeDnevnaStatistika]:
    """
    Izračunaj dnevno statistiko cen.
    Ekvivalent noviMap dela v PQ entsoeMap.

    Args:
        cene: Seznam ENTSOEVrstica (day-ahead cene).
        od:   Če podano, obdelaj samo dneve > od (inkrementalno).

    Returns:
        Seznam EntsoeDnevnaStatistika, urejen po datumu.
    """
    # Grupiraj cene po datumu
    po_datumu: Dict[date, Dict[str, float]] = {}
    for v in cene:
        if v.Cena is None:
            continue
        d = v.DateTime.date()
        if od is not None and d <= od:
            continue
        cas_str = v.DateTime.strftime("%H:%M")
        if d not in po_datumu:
            po_datumu[d] = {}
        # Povprečje, če je več vrednosti za isto uro (kot PQ List.Average)
        existing = po_datumu[d].get(cas_str)
        if existing is not None:
            po_datumu[d][cas_str] = (existing + v.Cena) / 2
        else:
            po_datumu[d][cas_str] = v.Cena

    rezultati: List[EntsoeDnevnaStatistika] = []
    zadnji_avg: Optional[float] = None

    for d in sorted(po_datumu.keys()):
        cene_ure = po_datumu[d]
        vrednosti = list(cene_ure.values())

        if not vrednosti:
            continue

        max_c = max(vrednosti)
        min_c = min(vrednosti)
        avg_c = _zaokrozi(sum(vrednosti) / len(vrednosti), 2)
        spread = _zaokrozi(max_c - min_c, 2)

        # Ura MAX / MIN (prva pojavitev)
        ura_max = next((k for k, v in sorted(cene_ure.items()) if v == max_c), None)
        ura_min = next((k for k, v in sorted(cene_ure.items()) if v == min_c), None)

        delta_avg = _zaokrozi(avg_c - zadnji_avg, 2) if zadnji_avg is not None and avg_c is not None else None
        zadnji_avg = avg_c

        rezultati.append(EntsoeDnevnaStatistika(
            Datum=d,
            MAX=_zaokrozi(max_c, 2),
            Ura_MAX=ura_max,
            MIN=_zaokrozi(min_c, 2),
            Ura_MIN=ura_min,
            SPREAD=spread,
            AVG=avg_c,
            Delta_AVG=delta_avg,
            cene_po_urah=dict(sorted(cene_ure.items())),
        ))

    return rezultati


def posodobi_entsoe_map(
    obstoječe: List[EntsoeDnevnaStatistika],
    cene: List[ENTSOEVrstica],
) -> List[EntsoeDnevnaStatistika]:
    """
    Inkrementalna posodobitev: združi obstoječe + nove dneve.
    Ekvivalent combined = Table.Combine({obstojeciMap, noviMap}) v PQ.
    """
    zadnji_datum = max((s.Datum for s in obstoječe), default=None)
    zadnji_avg   = obstoječe[-1].AVG if obstoječe else None

    novi = izracunaj_entsoe_map(cene, od=zadnji_datum)

    # Δ AVG za prvi novi dan se računa glede na zadnji obstoječi
    if novi and zadnji_avg is not None:
        prvi = novi[0]
        if prvi.AVG is not None:
            prvi.Delta_AVG = _zaokrozi(prvi.AVG - zadnji_avg, 2)

    skupaj = {s.Datum: s for s in obstoječe}
    for s in novi:
        skupaj[s.Datum] = s

    return sorted(skupaj.values(), key=lambda x: x.Datum)
