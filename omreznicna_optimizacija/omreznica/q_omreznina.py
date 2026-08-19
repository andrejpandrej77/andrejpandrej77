"""
q_omreznina.py – Python ekvivalent Power Query q_omreznina.

Osrednja integracija vseh podatkovnih tokov:
  1. q_koledar   – časovna dimenzija (15-min intervali)
  2. entsoe      – day-ahead cene (EUR/MWh)
  3. mojElektro  – poraba (A+ kWh, R+ kVArh)
  4. tbl_dogovorjena_moc – dogovorjena moč po mesec+CB

Izračunani stolpci:
  - Strošek €         = Cena/1000 * A+kWh
  - Presezena_kW_Akt  = max(0, A+kWh*4 - AktualnaDogovorjena_kW)  (per interval)
  - Presezena_kVArh   = max(0, R+kVArh - A+kWh * 0.32868)          (per interval, tan(18.2°))

Logika:
  - DST preskok naprej: Cena=None (ura ne obstaja)
  - FillDown za cene do zadnjega znana datuma
  - Inkrementalno: obstoječe vrstice se posodobijo z novimi cenami/porabo
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

from .q_koledar import KoledarVrstica, generiraj_koledar
from .entsoe import ENTSOEVrstica
from .mojElektro import MojElektroVrstica
from .fn_leCEST import dst_prehod

# tan(φ) pri cos(φ)=0.95 → φ=18.195°, tan=0.32868
_TAN_PHI_095 = 0.32868


@dataclass
class OmrezninaVrstica:
    """Ena vrstica v tbl_data (q_omreznina izhod)."""
    DateTime: datetime
    Datum: date
    Vikend: int
    ImePraznika: Optional[str]
    Praznik: int
    DelaProstPraznik: int
    Delavnik: int
    DelaProstDan: int
    Odmik_Ur: int
    UTC_Odmik: str
    DST_Prehod: Optional[str]
    SezonaHi: int
    SezonaLo: int
    CasovniBlok: int
    # Cene
    Cena: Optional[float]              # EUR/MWh (day-ahead)
    # Poraba
    Ap_kWh: Optional[float]            # A+ kWh
    Rp_kVArh: Optional[float]          # R+ kVArh
    # Izpeljani
    Strosek_EUR: Optional[float]       # EUR (Cena/1000 * Ap_kWh)
    # Dogovorjena moč in presežki
    AktualnaDogovorjena_kW: Optional[float]
    Presezena_kW_Akt: Optional[float]  # per interval
    Presezena_kVArh: Optional[float]   # per interval


def _fill_down_cene(
    vrstice: List[OmrezninaVrstica],
) -> List[OmrezninaVrstica]:
    """
    FillDown za stolpec Cena do zadnjega znane vrednosti.
    Ekvivalent Table.FillDown v Power Query.
    """
    zadnji_datum_z_ceno = None
    for v in sorted(vrstice, key=lambda x: x.DateTime):
        if v.Cena is not None:
            zadnji_datum_z_ceno = v.DateTime

    if zadnji_datum_z_ceno is None:
        return vrstice

    zadnja_cena: Optional[float] = None
    rezultat = []
    for v in sorted(vrstice, key=lambda x: x.DateTime):
        if v.DateTime <= zadnji_datum_z_ceno:
            if v.Cena is not None:
                zadnja_cena = v.Cena
            elif zadnja_cena is not None and v.DST_Prehod != "Preskok naprej":
                v.Cena = zadnja_cena
        rezultat.append(v)
    return rezultat


def _izracunaj_strosek(cena: Optional[float], ap_kwh: Optional[float]) -> Optional[float]:
    """Strošek €: Cena/1000 * A+kWh (EUR/MWh → EUR/kWh)."""
    if cena is None or ap_kwh is None:
        return None
    return round(cena / 1000.0 * ap_kwh, 6)


def _presezena_moc(ap_kwh: Optional[float], dog_moc: Optional[float]) -> Optional[float]:
    """Presežena moč [kW] = max(0, A+kWh*4 - DogovorjenaMoc)."""
    if ap_kwh is None or dog_moc is None:
        return None
    return max(0.0, ap_kwh * 4.0 - dog_moc)


def _presezena_jalova(rp_kvarh: Optional[float], ap_kwh: Optional[float]) -> Optional[float]:
    """
    Presežena jalova energija [kVArh]:
    max(0, R+kVArh - A+kWh * tan(φ)) pri cos(φ)=0.95
    """
    if rp_kvarh is None or ap_kwh is None:
        return None
    return round(max(0.0, rp_kvarh - ap_kwh * _TAN_PHI_095), 4)


def sestavi(
    leto: int,
    cene: List[ENTSOEVrstica],
    meritve: List[MojElektroVrstica],
    dogovorjena_moc: Dict[Tuple[date, int], float] | None = None,
    prazniki: Dict[date, str] | None = None,
) -> List[OmrezninaVrstica]:
    """
    Sestavi q_omreznina tabelo iz vseh virov.
    Ekvivalent celotnega q_omreznina Power Query (prvič / od začetka).

    Args:
        leto:             Leto analize (npr. 2026).
        cene:             Seznam ENTSOEVrstica (day-ahead cene).
        meritve:          Seznam MojElektroVrstica (poraba).
        dogovorjena_moc:  {(mesec, CB): kW} iz tbl_dogovorjena_moc.
        prazniki:         {datum: ime} – če None, uporabi privzete za leto.

    Returns:
        Urejen seznam OmrezninaVrstica.
    """
    # Zgradi slovarje za hiter lookup
    cene_idx: Dict[datetime, float] = {v.DateTime: v.Cena for v in cene if v.Cena is not None}
    meritve_idx: Dict[datetime, MojElektroVrstica] = {v.DateTime: v for v in meritve}

    # Dogovorjena moč: key = (mesec_date, CB)
    dog_moc = dogovorjena_moc or {}

    # Generiraj koledar
    kal = generiraj_koledar(leto)

    rezultat: List[OmrezninaVrstica] = []
    for k in kal:
        cena = cene_idx.get(k.DateTime)
        meritev = meritve_idx.get(k.DateTime)
        ap_kwh   = meritev.Ap_kWh if meritev else None
        rp_kvarh = meritev.Rp_kVArh if meritev else None

        # Dogovorjena moč za ta interval
        mesec = date(k.Datum.year, k.Datum.month, 1)
        dog = dog_moc.get((mesec, k.CasovniBlok))

        strosek    = _izracunaj_strosek(cena, ap_kwh)
        pres_moc   = _presezena_moc(ap_kwh, dog)
        pres_jal   = _presezena_jalova(rp_kvarh, ap_kwh)

        rezultat.append(OmrezninaVrstica(
            DateTime=k.DateTime,
            Datum=k.Datum,
            Vikend=k.Vikend,
            ImePraznika=k.ImePraznika,
            Praznik=k.Praznik,
            DelaProstPraznik=k.DelaProstPraznik,
            Delavnik=k.Delavnik,
            DelaProstDan=k.DelaProstDan,
            Odmik_Ur=k.Odmik_Ur,
            UTC_Odmik=k.UTC_Odmik,
            DST_Prehod=k.DST_Prehod,
            SezonaHi=k.SezonaHi,
            SezonaLo=k.SezonaLo,
            CasovniBlok=k.CasovniBlok,
            Cena=cena,
            Ap_kWh=ap_kwh,
            Rp_kVArh=rp_kvarh,
            Strosek_EUR=strosek,
            AktualnaDogovorjena_kW=dog,
            Presezena_kW_Akt=pres_moc,
            Presezena_kVArh=pres_jal,
        ))

    # FillDown cene + počisti DST
    rezultat = _fill_down_cene(rezultat)
    return sorted(rezultat, key=lambda v: v.DateTime)


def posodobi(
    obstoječe: List[OmrezninaVrstica],
    nove_cene: List[ENTSOEVrstica],
    nova_poraba: List[MojElektroVrstica],
    dogovorjena_moc: Dict[Tuple[date, int], float] | None = None,
) -> List[OmrezninaVrstica]:
    """
    Inkrementalna posodobitev obstoječih vrstic z novimi cenami in porabo.
    Ekvivalent else veje q_omreznina Power Query.

    Args:
        obstoječe:        Obstoječe vrstice iz tbl_data.
        nove_cene:        Nove cene iz entsoe.
        nova_poraba:      Nova poraba iz mojElektro.
        dogovorjena_moc:  {(mesec, CB): kW}.

    Returns:
        Posodobljene in razvrščene vrstice.
    """
    nove_cene_idx: Dict[datetime, float] = {
        v.DateTime: v.Cena for v in nove_cene if v.Cena is not None
    }
    nova_poraba_idx: Dict[datetime, MojElektroVrstica] = {
        v.DateTime: v for v in nova_poraba
    }
    dog_moc = dogovorjena_moc or {}

    posodobljene: List[OmrezninaVrstica] = []
    for v in obstoječe:
        # Posodobi ceno
        nova_c = nove_cene_idx.get(v.DateTime)
        if nova_c is not None:
            v.Cena = nova_c

        # Posodobi porabo
        nov_m = nova_poraba_idx.get(v.DateTime)
        if nov_m is not None:
            v.Ap_kWh   = nov_m.Ap_kWh
            v.Rp_kVArh = nov_m.Rp_kVArh

        # Posodobi dogovorjeno moč
        mesec = date(v.Datum.year, v.Datum.month, 1)
        dog = dog_moc.get((mesec, v.CasovniBlok))
        if dog is not None:
            v.AktualnaDogovorjena_kW = dog

        # Ponovno izračunaj izpeljane
        v.Strosek_EUR       = _izracunaj_strosek(v.Cena, v.Ap_kWh)
        v.Presezena_kW_Akt  = _presezena_moc(v.Ap_kWh, v.AktualnaDogovorjena_kW)
        v.Presezena_kVArh   = _presezena_jalova(v.Rp_kVArh, v.Ap_kWh)

        posodobljene.append(v)

    # Deduplikacija in sortiranje
    videni: Dict[datetime, OmrezninaVrstica] = {}
    for v in posodobljene:
        videni[v.DateTime] = v

    return _fill_down_cene(sorted(videni.values(), key=lambda x: x.DateTime))
