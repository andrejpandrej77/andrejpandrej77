"""
mojElektro.py – Python ekvivalent Power Query q_mojElektro.

Pridobi 15-minutne meritve aktivne (A+) in jalove (R+) energije
iz mojelektro.si API (https://api.informatika.si/mojelektro/v1/).

Parametri (iz ParmStore / tbl_parms):
  MOJELEKTRO_ApiToken          : X-API-TOKEN
  MOJELEKTRO_MerilnoMesto      : usage point ID (npr. "6-5414")
  MOJELEKTRO_ZakasnitevSek     : zakasnitev med klici v sekundah (privzeto 2)
  MOJELEKTRO_DelitelAp         : delitelj za A+ (privzeto 10 000 000)
  MOJELEKTRO_DelitelRp         : delitelj za R+ (privzeto 10 000)
  MOJELEKTRO_RtAp              : reading type za A+ aktivno energijo
  MOJELEKTRO_RtRp              : reading type za R+ jalovo energijo

Izhod: seznam MojElektroVrstica { DateTime, Ap_kWh, Rp_kVArh }
  - DateTime: lokalni čas (začetek 15-minutnega intervala)
  - Ap_kWh:   aktivna energija v kWh (A+ kWh)
  - Rp_kVArh: jalova energija v kVArh (R+ kVArh)

Opomba o pretvorbah:
  raw_value / delitelAp → MWh → * 1000 = kWh  (kot v PQ: zKonverzijo)
"""

from __future__ import annotations

import json
import time as _time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

_API_BASE = "https://api.informatika.si/mojelektro/v1/meter-readings"

# Privzeti reading type-i (konfigurabilen prek parametrov)
_RT_AP_DEFAULT = "32.0.2.4.1.2.12.0.0.0.0.0.0.0.0.3.72.0"
_RT_RP_DEFAULT = "32.0.2.4.1.2.12.0.0.0.0.0.0.0.0.3.73.0"


@dataclass
class MojElektroVrstica:
    """En 15-minutni zapis meritve."""
    DateTime: datetime
    Ap_kWh: Optional[float]    # A+ kWh (aktivna energija)
    Rp_kVArh: Optional[float]  # R+ kVArh (jalova energija)


@dataclass
class MojElektroConfig:
    """Konfiguracijski parametri za mojelektro.si API."""
    api_token: str
    merilno_mesto: str  = "6-5414"
    zakasnitvev_sek: float = 2.0
    delitel_ap: float  = 10_000_000.0
    delitel_rp: float  = 10_000.0
    rt_ap: str = _RT_AP_DEFAULT
    rt_rp: str = _RT_RP_DEFAULT


def _pridobi_dan(d: date, cfg: MojElektroConfig) -> List[MojElektroVrstica]:
    """
    Pokliče mojelektro API za en dan in vrne seznam meritev.
    Ekvivalent PridobiDan() v Power Query.
    """
    params = urlencode({
        "usagePoint": cfg.merilno_mesto,
        "startTime":  d.strftime("%Y-%m-%d"),
        "endTime":    (d + timedelta(days=1)).strftime("%Y-%m-%d"),
        "option":     [f"ReadingType%3D{cfg.rt_ap}", f"ReadingType%3D{cfg.rt_rp}"],
    }, doseq=True)
    url = f"{_API_BASE}?{params}"

    headers = {
        "X-API-TOKEN": cfg.api_token,
        "accept":      "application/json",
    }

    try:
        req = Request(url, headers=headers)
        with urlopen(req, timeout=30) as resp:
            status = resp.status
            body   = resp.read()
    except HTTPError as e:
        return []
    except URLError:
        return []

    if status != 200:
        return []

    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return []

    blocks = data.get("intervalBlocks", [])
    if not blocks:
        return []

    # Poišči blok za rt_ap
    ap_block = next((b for b in blocks if b.get("readingType") == cfg.rt_ap), None)
    if ap_block is None:
        return []
    rp_block = next((b for b in blocks if b.get("readingType") == cfg.rt_rp), None)

    ap_readings = ap_block.get("intervalReadings", [])
    rp_readings = rp_block.get("intervalReadings", []) if rp_block else []

    vrstice: List[MojElektroVrstica] = []
    for i, r in enumerate(ap_readings):
        # Timestamp je UTC ISO format; odštej 15 min, pretvori v lokalni čas
        ts_str = r.get("timestamp", "")
        try:
            # Razčleni ISO 8601 z TZ (npr. "2026-01-01T01:15:00Z")
            ts_utc = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
            ts_local = ts_utc.astimezone().replace(tzinfo=None) - timedelta(minutes=15)
        except (ValueError, AttributeError):
            continue

        raw_ap = r.get("value")
        ap_kwh = None
        if raw_ap is not None:
            try:
                # Ekvivalent PQ: Number.From(value) / delitelAp * 1000
                ap_kwh = round(float(raw_ap) / cfg.delitel_ap * 1000, 4)
            except (TypeError, ValueError):
                pass

        rp_kvarh = None
        if i < len(rp_readings):
            raw_rp = rp_readings[i].get("value")
            if raw_rp is not None:
                try:
                    rp_kvarh = round(float(raw_rp) / cfg.delitel_rp, 4)
                except (TypeError, ValueError):
                    pass

        vrstice.append(MojElektroVrstica(
            DateTime=ts_local,
            Ap_kWh=ap_kwh,
            Rp_kVArh=rp_kvarh,
        ))

    return sorted(vrstice, key=lambda v: v.DateTime)


def pridobi_meritve(
    cfg: MojElektroConfig,
    od: date,
    do: date,
) -> List[MojElektroVrstica]:
    """
    Pridobi meritve za obdobje [od, do] (dan po dan z zakasnitvijo).
    Ekvivalent celotnega q_mojElektro Power Query.

    Args:
        cfg: API konfiguracija.
        od:  Začetni datum (vključno).
        do:  Končni datum (vključno), tipično včeraj.

    Returns:
        Urejen seznam MojElektroVrstica, brez null DateTime vrednosti.
    """
    if od > do:
        return []

    vse: List[MojElektroVrstica] = []
    d = od
    while d <= do:
        dnev = _pridobi_dan(d, cfg)
        vse.extend(dnev)
        d += timedelta(days=1)
        if cfg.zakasnitvev_sek > 0:
            _time.sleep(cfg.zakasnitvev_sek)

    # Filtriraj null DateTime, deduplikacija, sortiranje
    seen: dict = {}
    for v in vse:
        if v.DateTime is not None and v.DateTime not in seen:
            seen[v.DateTime] = v

    return sorted(seen.values(), key=lambda v: v.DateTime)
