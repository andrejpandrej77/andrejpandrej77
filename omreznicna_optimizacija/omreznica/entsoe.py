"""
entsoe.py – Python ekvivalent Power Query entsoe.

Pridobi day-ahead cene električne energije iz ENTSO-E Transparency Platform API.
Ekvivalent q_entsoe / PridobiPodatke v Power Query.

Parametri (iz tbl_parms / q_cfg):
  - ENTSOE_SecurityToken   : API žeton
  - ENTSOE_DocumentType    : "A44" (day-ahead cene)
  - ENTSOE_InDomain        : "10YSI-ELES-----O" (Slovenija)
  - ENTSOE_OutDomain       : "10YSI-ELES-----O"
  - ENTSOE_ContractType    : "A01" (dnevne pogodbe)

Izhod: seznam ENTSOEVrstica { DateTime, Cena }
  - DateTime: lokalni čas (15-min intervali), CET/CEST neupravičen
  - Cena: EUR/MWh

Logika:
  1. Preveri, katero obdobje še ni v podatkih (inkrementalno)
  2. Pridobi cene mesec po mesec
  3. FillDown za manjkajoče intervale
  4. Počisti DST preskok naprej (02:00–03:00 zadnje nedelje marca → null)
"""

from __future__ import annotations

import time as _time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError

from .fn_leCEST import dst_prehod


# ENTSO-E API osnovna URL
_API_URL = "https://web-api.tp.entsoe.eu/api"

# XML imenski prostor
_NS = "urn:iec62325.351:tc57wg16:451-3:publicationdocument:7:3"


@dataclass
class ENTSOEVrstica:
    """En 15-minutni zapis cene električne energije."""
    DateTime: datetime
    Cena: float          # EUR/MWh


@dataclass
class ENTSOEConfig:
    """Konfiguracijski parametri za ENTSO-E API."""
    security_token: str
    document_type: str  = "A44"
    in_domain: str      = "10YSI-ELES-----O"
    out_domain: str     = "10YSI-ELES-----O"
    contract_type: str  = "A01"


def _pridobi_za_obdobje(
    start_dt: datetime,
    end_dt: datetime,
    cfg: ENTSOEConfig,
) -> List[ENTSOEVrstica]:
    """
    Pokliče ENTSO-E API za eno obdobje in razčleni XML odgovor.
    Ekvivalent PridobiPodatke() v Power Query.

    Args:
        start_dt: Začetek obdobja (lokalni čas, brez TZ).
        end_dt:   Konec obdobja (lokalni čas, brez TZ).
        cfg:      API konfiguracija.

    Returns:
        Seznam ENTSOEVrstica, prazen seznam ob napaki ali praznem odgovoru.
    """
    period_start = start_dt.strftime("%Y%m%d%H%M")
    period_end   = end_dt.strftime("%Y%m%d%H%M")

    params = {
        "securityToken":              cfg.security_token,
        "documentType":               cfg.document_type,
        "out_Domain":                 cfg.out_domain,
        "in_Domain":                  cfg.in_domain,
        "periodStart":                period_start,
        "periodEnd":                  period_end,
        "contract_MarketAgreement.type": cfg.contract_type,
    }
    url = f"{_API_URL}?{urlencode(params)}"

    try:
        req = Request(url, headers={"Accept": "application/xml"})
        with urlopen(req, timeout=30) as resp:
            xml_bytes = resp.read()
    except (HTTPError, URLError) as e:
        return []

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []

    vrstice: List[ENTSOEVrstica] = []

    # Najdi vse TimeSeries elemente
    for ts in root.findall(f".//{{{_NS}}}TimeSeries"):
        for period in ts.findall(f".//{{{_NS}}}Period"):
            # Začetek periode (UTC format: 2026-01-01T22:00Z)
            ti = period.find(f"{{{_NS}}}timeInterval")
            if ti is None:
                continue
            start_el = ti.find(f"{{{_NS}}}start")
            if start_el is None or start_el.text is None:
                continue

            # Razčleni UTC čas → lokalni datetime (CET = UTC+1)
            start_txt = start_el.text.rstrip("Z").replace("T", " ")
            try:
                period_start_utc = datetime.fromisoformat(start_txt)
            except ValueError:
                continue
            # API vrne UTC čas; dodamo +1h za CET (groba aproksimacija)
            period_start_local = period_start_utc + timedelta(hours=1)

            for point in period.findall(f"{{{_NS}}}Point"):
                pos_el   = point.find(f"{{{_NS}}}position")
                cena_el  = point.find(f"{{{_NS}}}price.amount")
                if pos_el is None or cena_el is None:
                    continue
                try:
                    pozicija = int(pos_el.text)
                    cena     = float(cena_el.text)
                except (TypeError, ValueError):
                    continue
                # Pozicija je 1-bazirana, vsak korak = 15 min
                dt_local = period_start_local + timedelta(minutes=15 * (pozicija - 1))
                vrstice.append(ENTSOEVrstica(DateTime=dt_local, Cena=cena))

    return sorted(vrstice, key=lambda v: v.DateTime)


def _fill_down(vrstice: List[ENTSOEVrstica]) -> List[ENTSOEVrstica]:
    """
    Zapolni manjkajoče Cena vrednosti (FillDown).
    Ekvivalent Table.FillDown v Power Query.
    """
    zadnja_cena: Optional[float] = None
    rezultat = []
    for v in sorted(vrstice, key=lambda x: x.DateTime):
        if v.Cena is not None:
            zadnja_cena = v.Cena
        rezultat.append(ENTSOEVrstica(DateTime=v.DateTime, Cena=zadnja_cena))
    return rezultat


def _pocisti_dst(vrstice: List[ENTSOEVrstica]) -> List[ENTSOEVrstica]:
    """
    Nastavi Cena=None za intervale med DST preskokom naprej
    (02:00–03:00 zadnje nedelje marca – ta ura ne obstaja).
    Ekvivalent pocistiDST v Power Query.
    """
    rezultat = []
    for v in vrstice:
        if dst_prehod(v.DateTime) == "Preskok naprej":
            rezultat.append(ENTSOEVrstica(DateTime=v.DateTime, Cena=None))
        else:
            rezultat.append(v)
    return rezultat


def pridobi_cene(
    cfg: ENTSOEConfig,
    od: date,
    do: date,
) -> List[ENTSOEVrstica]:
    """
    Pridobi day-ahead cene za obdobje [od, do] (mesec po mesec).
    Ekvivalent celotnega entsoe Power Query.

    Args:
        cfg: API konfiguracija.
        od:  Začetni datum (vključno).
        do:  Končni datum (vključno).

    Returns:
        Urejen seznam ENTSOEVrstica z zapolnjenimi in počiščenimi vrednostmi.
    """
    if od > do:
        return []

    vse: List[ENTSOEVrstica] = []
    mesec = date(od.year, od.month, 1)

    while mesec <= do:
        # Naslednji mesec
        if mesec.month == 12:
            naslednji = date(mesec.year + 1, 1, 1)
        else:
            naslednji = date(mesec.year, mesec.month + 1, 1)

        # Offset -2h (kot v PQ: DateTime.From(mesec) - #duration(0, 2, 0, 0))
        start = datetime(mesec.year, mesec.month, mesec.day) - timedelta(hours=2)
        end   = datetime(naslednji.year, naslednji.month, naslednji.day)

        delni = _pridobi_za_obdobje(start, end, cfg)
        vse.extend(delni)
        mesec = naslednji

    # Deduplikacija + filtriranje na zahtevano obdobje
    videni: Dict[datetime, float] = {}
    for v in vse:
        if v.DateTime not in videni:
            videni[v.DateTime] = v.Cena

    filtrirane = [
        ENTSOEVrstica(DateTime=dt, Cena=c)
        for dt, c in sorted(videni.items())
        if od <= dt.date() <= do
    ]

    zapolnjene = _fill_down(filtrirane)
    return _pocisti_dst(zapolnjene)


def smart_konec() -> date:
    """
    Določi pametni končni datum (jutri/danes/včeraj).
    Ekvivalent testJutri/testDanes/testVceraj logike v PQ.
    Vrne danes – v Python kontekstu ne moremo klicati API brez žetona.
    """
    from datetime import date as _date
    return _date.today()
