"""
Optimizator omrežnine.

Cilj optimizacije:
  - Za vsak tarifni blok najde optimalno dogovorjeno (napovedano) moč,
    ki minimizira skupne stroške pri upoštevanju dejanske porabe.
  - Pomaga pri premiku fleksibilnih bremen (polnjenje EV, toplotna črpalka,
    pralni stroj …) iz dragih v cenejše bloke.

Metode:
  1. optimizacija_moci        – optimalna dogovorjena moč po blokih
  2. predlog_premika_bremen   – priporoča časovni premik porabe
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

from .kalkulator import MesecniIzracun, UrniVnos, izracunaj_mesec
from .tarihe import CENE_BLOKOV, blok_za_uro, casovni_blok


# ---------------------------------------------------------------------------
# 1. Optimizacija dogovorjene moči
# ---------------------------------------------------------------------------

@dataclass
class OptimalnaMoc:
    """Predlog optimalne dogovorjene moči po blokih."""
    blok: int
    priporocena_moc_kw: float
    prihranek_eur: float


def optimizacija_moci(
    izracun: MesecniIzracun,
    varnostni_faktor: float = 1.10,
    dogovorjena_moc: Dict[int, float] | None = None,
) -> List[OptimalnaMoc]:
    """
    Za vsak blok predlaga optimalno dogovorjeno moč.

    Logika:
      - Dogovorjena moč mora biti >= dejanske maksimalne izmerjene moči.
      - Z varnostnim faktorjem (npr. 1.10) pustimo 10 % rezervo.
      - Prihranek se izračuna kot razlika med obstoječo dogovorjeno močjo in
        novo optimalno vrednostjo, pomnožena s ceno moči.

    Args:
        izracun:          Mesečni izračun omrežnine.
        varnostni_faktor: Multiplikator max. izmerjene moči (priporočeno 1.05–1.20).
        dogovorjena_moc:  Trenutno dogovorjena moč po blokih {blok: kW}.
                          Če ni podana, prihranek ni izračunljiv (0.0).

    Returns:
        Seznam predlogov optimalne moči po blokih.
    """
    rezultati = []
    for bn, blok in izracun.bloki.items():
        cm, _ = CENE_BLOKOV[bn]
        opt_moc = blok.max_moc_kw * varnostni_faktor
        # Prihranek: znižanje dogovorjene moči × cena moči
        obstojecaa = (dogovorjena_moc or {}).get(bn, opt_moc)
        prihranek = max(0.0, obstojecaa - opt_moc) * cm
        rezultati.append(OptimalnaMoc(blok=bn, priporocena_moc_kw=round(opt_moc, 2), prihranek_eur=round(prihranek, 2)))
    return rezultati


# ---------------------------------------------------------------------------
# 2. Predlog premika fleksibilnih bremen
# ---------------------------------------------------------------------------

@dataclass
class PredlogPremika:
    """Predlog za premik bremena iz drage v cenejšo uro."""
    izvorna_ura: int
    ciljni_ura: int
    blok_iz: int
    blok_v: int
    energija_kwh: float
    prihranek_eur: float


def predlog_premika_bremen(
    vnosi: List[UrniVnos],
    fleksibilna_energija_kwh: float,
    mesec: int,
    dan_v_tednu: int = 0,
) -> List[PredlogPremika]:
    """
    Predlaga ure, v katere je smiselno premakniti fleksibilno porabo.

    Metoda primerja tarifni blok vsake ure in poišče ure z najnižjo ceno energije.

    Args:
        vnosi:                    Urni vnosi (se ne spremenijo, le za referenco).
        fleksibilna_energija_kwh: Koliko kWh je možno premakniti.
        mesec:                    Mesec analize (1–12).
        dan_v_tednu:              Dan v tednu (0=pon … 6=ned).

    Returns:
        Urejen seznam predlogov premika od najdražje ure proti najcenejši.
    """
    # Cene energije po urah
    ure: List[Tuple[int, int, float]] = []  # (ura, blok, cena_kwh)
    for h in range(24):
        bn = blok_za_uro(h, mesec, dan_v_tednu)
        _, ce = CENE_BLOKOV[bn]
        ure.append((h, bn, ce))

    ure_razvrscene = sorted(ure, key=lambda x: x[2])

    predlogi = []
    for drag in sorted(ure, key=lambda x: -x[2]):
        for cenen in ure_razvrscene:
            if cenen[2] < drag[2]:
                prihranek = fleksibilna_energija_kwh * (drag[2] - cenen[2])
                predlogi.append(PredlogPremika(
                    izvorna_ura=drag[0],
                    ciljni_ura=cenen[0],
                    blok_iz=drag[1],
                    blok_v=cenen[1],
                    energija_kwh=fleksibilna_energija_kwh,
                    prihranek_eur=round(prihranek, 4),
                ))
                break  # samo en najboljši premik na drago uro

    return sorted(predlogi, key=lambda p: -p.prihranek_eur)


def povzetek_optimizacije(
    izracun: MesecniIzracun,
    varnostni_faktor: float = 1.10,
    dogovorjena_moc: Dict[int, float] | None = None,
) -> str:
    """Vrni tekstovni povzetek priporočil za optimizacijo."""
    opt = optimizacija_moci(izracun, varnostni_faktor, dogovorjena_moc)
    vrstice = [f"\nOPTIMALNA MOČ – {izracun.leto}/{izracun.mesec:02d} (faktor={varnostni_faktor})"]
    vrstice.append(f"{'Blok':>5} | {'Opt. moč kW':>12} | {'Prihranek':>10}")
    vrstice.append("-" * 38)
    for o in opt:
        vrstice.append(f"{o.blok:>5} | {o.priporocena_moc_kw:>12.2f} | {o.prihranek_eur:>9.2f}€")
    return "\n".join(vrstice)
