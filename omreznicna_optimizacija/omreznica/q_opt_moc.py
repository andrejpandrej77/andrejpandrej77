"""
q_opt_moc.py – Python ekvivalent Power Query q_opt_moc.

Optimizacija dogovorjene moči po mesecih in časovnih blokih (CB 1–5).

Algoritem (1:1 z Power Query):
  - Za vsak mesec obravnavaj bloke CB1→CB5 v vrstnem redu.
  - Monotono pravilo: OptimalnaDogovorjena_kW[CB_n] >= OptimalnaDogovorjena_kW[CB_{n-1}]
  - Za vsak blok poišči p ∈ {ceil(prevOpt)..maxKandidat} ki minimizira:
      p * CenaMoc_fin  +  sqrt(Σ max(0, moc_i - p)²) * CenaMoc * FaktorPresezene
  - Presezena_kW_Opt = sqrt(Σ max(0, moc_i - p)²),
    omejena na maksimalnaOmreznaMoc_kW - p
  - Bloki brez tarife (CenaMoc=0 ali None): ostani pri minKandidat, brez presežkov.

Vhodni podatki:
  - intervali: seznam IntervalnaMeritev (DateTime, A+kWh, CasovniBlok)
  - cenik: seznam CenikVrstica
  - dogovorjena_moc_vnosna: {(mesec, CB): kW} – iz tbl_dogovorjena_moc (override)
  - min_moc: OPT_MinimalnaDogovorjena_kW (privzeto 1051)
  - max_moc: OPT_MaksimalnaOmreznaMoc_kW (privzeto 7000)
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Podatkovni tipi
# ---------------------------------------------------------------------------

@dataclass
class IntervalnaMeritev:
    """En 15-minutni interval iz tbl_data (q_omreznina)."""
    datum: date
    ap_kwh: Optional[float]   # A+ kWh
    casovni_blok: int          # 1–5


@dataclass
class CenikVrstica:
    """Ena vrstica iz tbl_cenik."""
    velja_od: date
    velja_do: date
    cb: int
    cena_moc: Optional[float]           # EUR/kW/mesec (redna)
    cena_moc_znizana: Optional[float]   # EUR/kW/mesec (znižana, ima prioriteto)
    faktor_presezene: Optional[float]   # množitelj za preseženo moč


@dataclass
class OptMocVrstica:
    """Rezultat optimizacije za en mesec + CB."""
    mesec: date
    cb: int
    aktualna_dogovorjena_kw: Optional[float]
    optimalna_dogovorjena_kw: float
    presezena_kw_opt: Optional[float]
    strosek_moc_opt_eur: Optional[float]
    strosek_presezena_opt_eur: Optional[float]
    skupaj_opt_eur: Optional[float]


# ---------------------------------------------------------------------------
# Pomožne funkcije
# ---------------------------------------------------------------------------

def _cena_moc_fin(vrstica: CenikVrstica) -> Optional[float]:
    """Vrni efektivno ceno moči (znižana ima prioriteto)."""
    if vrstica.cena_moc_znizana is not None:
        return vrstica.cena_moc_znizana
    return vrstica.cena_moc


def _poišci_cenik(
    cenik: List[CenikVrstica],
    mesec: date,
    cb: int,
) -> Optional[CenikVrstica]:
    """Vrni veljavno vrstico cenika za mesec+CB."""
    for v in cenik:
        if v.cb == cb and v.velja_od <= mesec <= v.velja_do:
            return v
    return None


def _evalvacija(
    moci: List[float],
    p: float,
    cena_moc_fin: float,
    cena_moc: float,
    faktor: float,
    max_moc: float,
) -> Tuple[float, float, float, float, float]:
    """
    Izračunaj stroške za dano p (dogovorjeno moč).
    Vrne: (presezena_opt, strosek_moc, strosek_presezena, skupaj, p)
    """
    intervalski_presezki = [max(0.0, m - p) for m in moci]
    sqrt_sum_sq = math.sqrt(sum(x * x for x in intervalski_presezki)) if intervalski_presezki else 0.0
    presezena_opt = max(0.0, min(sqrt_sum_sq, max_moc - p))
    strosek_moc       = p * cena_moc_fin
    strosek_presezena = presezena_opt * cena_moc * faktor
    skupaj            = strosek_moc + strosek_presezena
    return presezena_opt, strosek_moc, strosek_presezena, skupaj, p


# ---------------------------------------------------------------------------
# Glavna optimizacija
# ---------------------------------------------------------------------------

def optimiziraj_mesec(
    moci_po_cb: Dict[int, List[float]],
    aktualna_po_cb: Dict[int, Optional[float]],
    cenik: List[CenikVrstica],
    mesec: date,
    min_moc: float = 1051.0,
    max_moc: float = 7000.0,
) -> List[OptMocVrstica]:
    """
    Optimiziraj dogovorjeno moč za en mesec (CB1→CB5, monotono pravilo).
    Ekvivalent fxOptMesec() v Power Query q_opt_moc.

    Args:
        moci_po_cb:    {CB: [moc_kw, ...]} – seznam 15-min moči po bloku
        aktualna_po_cb: {CB: kW} – aktualna dogovorjena moč (None = neznana)
        cenik:         seznam CenikVrstica
        mesec:         začetek meseca (date)
        min_moc:       minimalna dogovorjena moč [kW]
        max_moc:       maksimalna omrežna moč [kW]

    Returns:
        Seznam OptMocVrstica za CB1–CB5.
    """
    rezultati: List[OptMocVrstica] = []
    prev_opt = min_moc  # monotono pravilo

    for cb in range(1, 6):
        moci = moci_po_cb.get(cb, [])
        akt  = aktualna_po_cb.get(cb)
        cv   = _poišci_cenik(cenik, mesec, cb)

        cena_moc_r   = cv.cena_moc if cv else None
        cena_moc_fin = _cena_moc_fin(cv) if cv else None
        faktor       = cv.faktor_presezene if cv else None

        min_kandidat = math.ceil(prev_opt)
        max_iz_meritev = math.ceil(max(moci)) if moci else min_kandidat
        max_kandidat   = int(min(max_moc, max(min_kandidat, max_iz_meritev)))

        je_brez_tarife = (cena_moc_r is None or cena_moc_r == 0)

        if je_brez_tarife:
            # Brez tarife: ostani pri min_kandidat, brez presežkov
            rezultati.append(OptMocVrstica(
                mesec=mesec,
                cb=cb,
                aktualna_dogovorjena_kw=akt,
                optimalna_dogovorjena_kw=float(min_kandidat),
                presezena_kw_opt=None,
                strosek_moc_opt_eur=None,
                strosek_presezena_opt_eur=None,
                skupaj_opt_eur=None,
            ))
            prev_opt = float(min_kandidat)
            continue

        if faktor is None:
            raise ValueError(f"Manjka FaktorPresezene v tbl_cenik za Mesec={mesec}, CB={cb}")
        if cena_moc_fin is None:
            raise ValueError(f"Manjka CenaMoc v tbl_cenik za Mesec={mesec}, CB={cb}")

        # Evalviraj vse kandidate [min_kandidat..max_kandidat]
        najboljsi_skupaj = float("inf")
        najboljsi: Optional[Tuple] = None

        for p in range(min_kandidat, max_kandidat + 1):
            presezena, st_moc, st_pres, skupaj, _ = _evalvacija(
                moci, float(p), cena_moc_fin, cena_moc_r, faktor, max_moc
            )
            if skupaj < najboljsi_skupaj:
                najboljsi_skupaj = skupaj
                najboljsi = (float(p), presezena, st_moc, st_pres, skupaj)

        if najboljsi is None:
            opt_p, presezena, st_moc, st_pres, skupaj = float(min_kandidat), None, None, None, None
        else:
            opt_p, presezena, st_moc, st_pres, skupaj = najboljsi

        rezultati.append(OptMocVrstica(
            mesec=mesec,
            cb=cb,
            aktualna_dogovorjena_kw=akt,
            optimalna_dogovorjena_kw=opt_p,
            presezena_kw_opt=round(presezena, 4) if presezena is not None else None,
            strosek_moc_opt_eur=round(st_moc, 4) if st_moc is not None else None,
            strosek_presezena_opt_eur=round(st_pres, 4) if st_pres is not None else None,
            skupaj_opt_eur=round(skupaj, 4) if skupaj is not None else None,
        ))
        prev_opt = opt_p

    return rezultati


def optimiziraj(
    meritve: List[IntervalnaMeritev],
    cenik: List[CenikVrstica],
    dogovorjena_moc_vnosna: Dict[Tuple[date, int], float] | None = None,
    min_moc: float = 1051.0,
    max_moc: float = 7000.0,
) -> List[OptMocVrstica]:
    """
    Optimiziraj dogovorjeno moč za vsa obdobja v meritvah.
    Ekvivalent celotnega q_opt_moc Power Query.

    Args:
        meritve:                seznam IntervalnaMeritev
        cenik:                  seznam CenikVrstica
        dogovorjena_moc_vnosna: {(mesec, CB): kW} – override iz tbl_dogovorjena_moc
        min_moc:                OPT_MinimalnaDogovorjena_kW
        max_moc:                OPT_MaksimalnaOmreznaMoc_kW

    Returns:
        Urejen seznam OptMocVrstica (po mesec, CB).
    """
    from collections import defaultdict

    # Grupiraj meritve po mesec + CB
    moci_mesec_cb: Dict[Tuple[date, int], List[float]] = defaultdict(list)
    meseci_set: set = set()

    for m in meritve:
        if m.datum is None or m.casovni_blok is None:
            continue
        mesec = date(m.datum.year, m.datum.month, 1)
        meseci_set.add(mesec)
        if m.ap_kwh is not None:
            moc_kw = m.ap_kwh * 4  # 15-min energija → moč
            moci_mesec_cb[(mesec, m.casovni_blok)].append(moc_kw)

    # Aktualna dogovorjena moč iz meritev (max po mesec+CB)
    akt_po_mesec_cb: Dict[Tuple[date, int], Optional[float]] = {}
    for (mesec, cb), moci in moci_mesec_cb.items():
        akt_po_mesec_cb[(mesec, cb)] = max(moci) if moci else None

    vse: List[OptMocVrstica] = []
    for mesec in sorted(meseci_set):
        moci_po_cb = {cb: moci_mesec_cb.get((mesec, cb), []) for cb in range(1, 6)}
        # Override: vnosna tabela ima prioriteto
        akt_po_cb = {}
        for cb in range(1, 6):
            key = (mesec, cb)
            if dogovorjena_moc_vnosna and key in dogovorjena_moc_vnosna:
                akt_po_cb[cb] = dogovorjena_moc_vnosna[key]
            else:
                raw = akt_po_mesec_cb.get(key)
                akt_po_cb[cb] = raw

        vse.extend(optimiziraj_mesec(moci_po_cb, akt_po_cb, cenik, mesec, min_moc, max_moc))

    return sorted(vse, key=lambda r: (r.mesec, r.cb))
