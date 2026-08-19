"""
mojElektroMap.py – Python ekvivalent Power Query mojElektroMap.

Dnevna statistika porabe električne energije.
Ekvivalent logike iz PQ mojElektroMap:
  - Pivot po urah (HH:MM = stolpci), vsota kWh
  - MAX kWh, Ura MAX, MIN kWh, Ura MIN, kWh skupaj, AVG kWh
  - Strošek € skupaj, AVG Cena
  - Trigger: "when_new_date" (samo ob novih podatkih iz mojElektro)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List, Optional

from .mojElektro import MojElektroVrstica


@dataclass
class MojElektroDnevnaStatistika:
    """Dnevna statistika porabe za en dan."""
    Datum: date
    MAX_kWh: Optional[float] = None
    Ura_MAX: Optional[str] = None
    MIN_kWh: Optional[float] = None
    Ura_MIN: Optional[str] = None
    kWh_skupaj: Optional[float] = None
    AVG_kWh: Optional[float] = None
    Strosek_EUR_skupaj: Optional[float] = None
    AVG_Cena: Optional[float] = None
    # Poraba po intervalih (HH:MM → kWh)
    poraba_po_urah: Dict[str, float] = field(default_factory=dict)


def _zaokrozi(v: Optional[float], n: int = 4) -> Optional[float]:
    if v is None:
        return None
    return round(v, n)


def izracunaj_mojElektro_map(
    meritve: List[MojElektroVrstica],
    cene_idx: Dict[datetime, float] | None = None,
    od: Optional[date] = None,
) -> List[MojElektroDnevnaStatistika]:
    """
    Izračunaj dnevno statistiko porabe.
    Ekvivalent noviMap dela v PQ mojElektroMap.

    Args:
        meritve:   Seznam MojElektroVrstica.
        cene_idx:  {DateTime: EUR/MWh} – za izračun Strošek € in AVG Cena.
        od:        Če podano, obdelaj samo dneve > od.

    Returns:
        Seznam MojElektroDnevnaStatistika, urejen po datumu.
    """
    # Grupiraj meritve po datumu
    po_datumu_kwh: Dict[date, Dict[str, float]] = {}
    po_datumu_strosek: Dict[date, List[float]] = {}
    po_datumu_cena: Dict[date, List[float]] = {}

    for v in meritve:
        if v.Ap_kWh is None or v.DateTime is None:
            continue
        d = v.DateTime.date()
        if od is not None and d <= od:
            continue

        cas_str = v.DateTime.strftime("%H:%M")
        if d not in po_datumu_kwh:
            po_datumu_kwh[d] = {}
            po_datumu_strosek[d] = []
            po_datumu_cena[d] = []

        # Vsota kWh po intervalu (List.Sum v PQ)
        po_datumu_kwh[d][cas_str] = po_datumu_kwh[d].get(cas_str, 0.0) + v.Ap_kWh

        # Strošek in cena
        if cene_idx:
            cena = cene_idx.get(v.DateTime)
            if cena is not None and v.Ap_kWh is not None:
                strosek = round(cena / 1000.0 * v.Ap_kWh, 6)
                po_datumu_strosek[d].append(strosek)
                po_datumu_cena[d].append(cena)

    rezultati: List[MojElektroDnevnaStatistika] = []
    for d in sorted(po_datumu_kwh.keys()):
        poraba = po_datumu_kwh[d]
        vrednosti = list(poraba.values())

        if not vrednosti:
            continue

        max_kwh = max(vrednosti)
        min_kwh = min(vrednosti)
        kwh_skupaj = _zaokrozi(sum(vrednosti), 4)
        avg_kwh    = _zaokrozi(sum(vrednosti) / len(vrednosti), 4)

        ura_max = next((k for k, v in sorted(poraba.items()) if v == max_kwh), None)
        ura_min = next((k for k, v in sorted(poraba.items()) if v == min_kwh), None)

        stroski = po_datumu_strosek.get(d, [])
        cene_d  = po_datumu_cena.get(d, [])
        strosek_skupaj = _zaokrozi(sum(stroski), 4) if stroski else None
        avg_cena       = _zaokrozi(sum(cene_d) / len(cene_d), 2) if cene_d else None

        rezultati.append(MojElektroDnevnaStatistika(
            Datum=d,
            MAX_kWh=_zaokrozi(max_kwh, 4),
            Ura_MAX=ura_max,
            MIN_kWh=_zaokrozi(min_kwh, 4),
            Ura_MIN=ura_min,
            kWh_skupaj=kwh_skupaj,
            AVG_kWh=avg_kwh,
            Strosek_EUR_skupaj=strosek_skupaj,
            AVG_Cena=avg_cena,
            poraba_po_urah=dict(sorted(poraba.items())),
        ))

    return rezultati


def posodobi_mojElektro_map(
    obstoječe: List[MojElektroDnevnaStatistika],
    meritve: List[MojElektroVrstica],
    cene_idx: Dict[datetime, float] | None = None,
) -> List[MojElektroDnevnaStatistika]:
    """
    Inkrementalna posodobitev: združi obstoječe + nove dneve.
    Ekvivalent combined = Table.Combine({obstojeciMap, noviMap}) v PQ.
    """
    zadnji_datum = max((s.Datum for s in obstoječe), default=None)
    novi = izracunaj_mojElektro_map(meritve, cene_idx, od=zadnji_datum)

    skupaj = {s.Datum: s for s in obstoječe}
    for s in novi:
        skupaj[s.Datum] = s

    return sorted(skupaj.values(), key=lambda x: x.Datum)
