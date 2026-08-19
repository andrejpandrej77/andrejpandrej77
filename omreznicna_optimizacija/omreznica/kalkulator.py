"""
Kalkulator omrežnine.

Sprejme 15-minutne meritve (MojElektroVrstica ali UrniVnos) in izračuna
mesečne stroške omrežnine po 5-blokovnem sistemu z upoštevanjem praznikov.

Podpira dva načina vnosa:
  1. UrniVnos  – enostavni urni vnos (kompatibilnost z obstoječo kodo)
  2. q_omreznina.OmrezninaVrstica – polni 15-minutni podatki iz q_omreznina
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, date
from typing import List, Dict, Optional, Set

from .tarihe import TarifniBlok, casovni_blok, blok_za_uro, CENE_BLOKOV
from .q_koledar import prazniki_za_leto


@dataclass
class UrniVnos:
    """
    Podatek za eno uro (ali 15-min interval) merjenja.
    Za nazaj-združljiv vmesnik.
    """
    cas: datetime
    energija_kwh: float
    max_moc_kw: float
    je_praznik: bool = False


@dataclass
class MesecniIzracun:
    """Rezultat izračuna omrežnine za en mesec."""
    mesec: int
    leto: int
    bloki: Dict[int, TarifniBlok] = field(
        default_factory=lambda: {b: TarifniBlok(blok=b) for b in range(1, 6)}
    )

    @property
    def skupni_strosek(self) -> float:
        return sum(b.skupni_strosek for b in self.bloki.values())

    @property
    def strosek_energije(self) -> float:
        return sum(b.strosek_energije for b in self.bloki.values())

    @property
    def strosek_moci(self) -> float:
        return sum(b.strosek_moci for b in self.bloki.values())

    def povzetek(self) -> str:
        vrstica = (
            f"{'Blok':>5} | {'Moc kW':>8} | {'Energija kWh':>13} | "
            f"{'Strosek MOC':>12} | {'Strosek EN':>11} | {'Skupaj':>10}"
        )
        crta = "-" * len(vrstica)
        vrstice = [f"\nOMREZNINA – {self.leto}/{self.mesec:02d}", crta, vrstica, crta]
        for bn, b in sorted(self.bloki.items()):
            vrstice.append(
                f"{bn:>5} | {b.max_moc_kw:>8.3f} | {b.energija_kwh:>13.3f} | "
                f"{b.strosek_moci:>11.2f}€ | {b.strosek_energije:>10.2f}€ | "
                f"{b.skupni_strosek:>9.2f}€"
            )
        vrstice.append(crta)
        vrstice.append(
            f"{'SKUPAJ':>5}   {'':>8}   "
            f"{sum(b.energija_kwh for b in self.bloki.values()):>13.3f}   "
            f"{self.strosek_moci:>11.2f}€   {self.strosek_energije:>10.2f}€   "
            f"{self.skupni_strosek:>9.2f}€"
        )
        return "\n".join(vrstice)


def _prazniki_za_vnose(vnosi: List[UrniVnos]) -> Set[date]:
    """Zberi nabor prazničnih datumov iz vnosov (kadar je je_praznik=True)."""
    return {v.cas.date() for v in vnosi if v.je_praznik}


def izracunaj_mesec(
    vnosi: List[UrniVnos],
    upostevaj_praznike: bool = True,
) -> List[MesecniIzracun]:
    """
    Iz seznama 15-minutnih (ali urnih) meritev vrni mesečne izračune omrežnine.

    Praznike se določi:
      1. Iz polja je_praznik na vnosu (če je nastavljeno).
      2. Samodejno iz q_koledar.prazniki_za_leto (za znana leta 2024–2028).

    Args:
        vnosi:               Seznam UrniVnos.
        upostevaj_praznike:  Če True, upošteva praznike pri določanju bloka.

    Returns:
        Urejen seznam MesecniIzracun.
    """
    meseci: Dict[tuple, MesecniIzracun] = {}
    # Prednaloženi prazniki po letu
    _prazniki_cache: Dict[int, Dict] = {}

    for v in vnosi:
        leto = v.cas.year
        kljuc = (leto, v.cas.month)
        if kljuc not in meseci:
            meseci[kljuc] = MesecniIzracun(leto=leto, mesec=v.cas.month)

        # Določi, ali je praznik
        je_pr = v.je_praznik
        if upostevaj_praznike and not je_pr:
            if leto not in _prazniki_cache:
                try:
                    _prazniki_cache[leto] = prazniki_za_leto(leto)
                except Exception:
                    _prazniki_cache[leto] = {}
            je_pr = v.cas.date() in _prazniki_cache[leto]

        bn = casovni_blok(v.cas.hour, v.cas.month, v.cas.weekday(), je_pr)
        blok = meseci[kljuc].bloki[bn]
        blok.energija_kwh += v.energija_kwh
        if v.max_moc_kw > blok.max_moc_kw:
            blok.max_moc_kw = v.max_moc_kw

    return sorted(meseci.values(), key=lambda m: (m.leto, m.mesec))


def iz_omreznine(
    vrstice: list,  # List[OmrezninaVrstica] – izognemo se krožnemu importu
) -> List[MesecniIzracun]:
    """
    Izračunaj mesečne vsote neposredno iz q_omreznina vrstic.
    Vnos: seznam OmrezninaVrstica (iz q_omreznina.sestavi()).
    """
    meseci: Dict[tuple, MesecniIzracun] = {}

    for v in vrstice:
        if v.Ap_kWh is None:
            continue
        kljuc = (v.Datum.year, v.Datum.month)
        if kljuc not in meseci:
            meseci[kljuc] = MesecniIzracun(leto=v.Datum.year, mesec=v.Datum.month)

        bn   = v.CasovniBlok
        blok = meseci[kljuc].bloki[bn]
        blok.energija_kwh += v.Ap_kWh
        # Moč = A+kWh * 4 (15-min → kW)
        moc_kw = v.Ap_kWh * 4.0
        if moc_kw > blok.max_moc_kw:
            blok.max_moc_kw = moc_kw

    return sorted(meseci.values(), key=lambda m: (m.leto, m.mesec))
