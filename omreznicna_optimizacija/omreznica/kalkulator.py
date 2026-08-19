"""
Kalkulator omrežnine.

Sprejme urne meritve moči/energije in izračuna mesečne stroške omrežnine
po 5-blokovnem sistemu.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict

from .tarihe import TarifniBlok, blok_za_uro, CENE_BLOKOV


@dataclass
class UrniVnos:
    """Podatek za eno uro merjenja."""
    cas: datetime          # začetek ure
    energija_kwh: float    # porabljena energija v tej uri
    max_moc_kw: float      # maksimalna izmerjena moč v tej uri


@dataclass
class MesecniIzracun:
    """Rezultat izračuna omrežnine za en mesec."""
    mesec: int
    leto: int
    bloki: Dict[int, TarifniBlok] = field(default_factory=lambda: {b: TarifniBlok(blok=b) for b in range(1, 6)})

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
        vrstica = f"{'Blok':>5} | {'Moc kW':>8} | {'Energija kWh':>13} | {'Strosek MOC':>12} | {'Strosek EN':>11} | {'Skupaj':>10}"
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
            f"{'SKUPAJ':>5}   {'':>8}   {sum(b.energija_kwh for b in self.bloki.values()):>13.3f}   "
            f"{self.strosek_moci:>11.2f}€   {self.strosek_energije:>10.2f}€   "
            f"{self.skupni_strosek:>9.2f}€"
        )
        return "\n".join(vrstice)


def izracunaj_mesec(vnosi: List[UrniVnos]) -> List[MesecniIzracun]:
    """
    Iz seznama urnih meritev vrni seznam mesečnih izračunov omrežnine.
    Vhodni podatki so lahko čez več mesecev.
    """
    meseci: Dict[tuple, MesecniIzracun] = {}

    for v in vnosi:
        kljuc = (v.cas.year, v.cas.month)
        if kljuc not in meseci:
            meseci[kljuc] = MesecniIzracun(leto=v.cas.year, mesec=v.cas.month)

        izracun = meseci[kljuc]
        bn = blok_za_uro(v.cas.hour, v.cas.month, v.cas.weekday())
        blok = izracun.bloki[bn]
        blok.energija_kwh += v.energija_kwh
        if v.max_moc_kw > blok.max_moc_kw:
            blok.max_moc_kw = v.max_moc_kw

    return sorted(meseci.values(), key=lambda m: (m.leto, m.mesec))
