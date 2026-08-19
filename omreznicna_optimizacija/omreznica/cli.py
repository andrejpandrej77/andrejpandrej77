#!/usr/bin/env python3
"""
CLI vmesnik za izračun in optimizacijo omrežnine.

Uporaba:
    python -m omreznica.cli --help
    python -m omreznica.cli demo
    python -m omreznica.cli csv podatki.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime
from typing import List

from .kalkulator import UrniVnos, izracunaj_mesec
from .optimizator import povzetek_optimizacije, predlog_premika_bremen


# ---------------------------------------------------------------------------
# Demo podatki
# ---------------------------------------------------------------------------

def _generiraj_demo() -> List[UrniVnos]:
    """Ustvari sintetične urne podatke za januar 2024 (31 dni)."""
    import random
    random.seed(42)
    vnosi = []
    for dan in range(1, 32):
        for ura in range(24):
            cas = datetime(2024, 1, dan, ura)
            # višja moč v jutranjih in večernih konicah
            if 7 <= ura <= 9 or 17 <= ura <= 20:
                moc = random.uniform(4.0, 8.0)
            elif 0 <= ura <= 5:
                moc = random.uniform(0.2, 1.0)
            else:
                moc = random.uniform(1.5, 4.0)
            vnosi.append(UrniVnos(cas=cas, energija_kwh=moc * 0.95, max_moc_kw=moc))
    return vnosi


def _preberi_csv(pot: str) -> List[UrniVnos]:
    """
    Preberi CSV datoteko s stolpci:
      cas (ISO 8601), energija_kwh, max_moc_kw
    """
    vnosi = []
    with open(pot, newline="", encoding="utf-8") as f:
        bralec = csv.DictReader(f)
        for v in bralec:
            vnosi.append(UrniVnos(
                cas=datetime.fromisoformat(v["cas"]),
                energija_kwh=float(v["energija_kwh"]),
                max_moc_kw=float(v["max_moc_kw"]),
            ))
    return vnosi


# ---------------------------------------------------------------------------
# Glavna logika
# ---------------------------------------------------------------------------

def zaženi(vnosi: List[UrniVnos], fleksibilna_kwh: float = 2.0) -> None:
    meseci = izracunaj_mesec(vnosi)
    for m in meseci:
        print(m.povzetek())
        print(povzetek_optimizacije(m))
        predlogi = predlog_premika_bremen(vnosi, fleksibilna_kwh, m.mesec)
        if predlogi:
            print(f"\nPREDLOGI PREMIKA BREMEN ({fleksibilna_kwh} kWh):")
            print(f"  {'Iz ure':>6} | {'V uro':>5} | {'Blok iz':>7} | {'Blok v':>6} | {'Prihranek':>10}")
            print("  " + "-" * 48)
            for p in predlogi[:5]:  # prikaz top 5
                print(f"  {p.izvorna_ura:>6}h  | {p.ciljni_ura:>4}h  | {p.blok_iz:>7} | {p.blok_v:>6} | {p.prihranek_eur:>9.4f}€")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Izračun in optimizacija omrežnine (Slovenija, 5-blokovna tarifa)"
    )
    sub = parser.add_subparsers(dest="ukaz")

    # demo ukaz
    sub.add_parser("demo", help="Zaženi z demo podatki (januar 2024)")

    # csv ukaz
    p_csv = sub.add_parser("csv", help="Naloži urne podatke iz CSV datoteke")
    p_csv.add_argument("datoteka", help="Pot do CSV datoteke")
    p_csv.add_argument(
        "--fleksibilno", type=float, default=2.0,
        help="Fleksibilna energija za premik bremen (kWh, privzeto=2.0)"
    )

    args = parser.parse_args()

    if args.ukaz == "demo":
        print("Generiranje demo podatkov (januar 2024)…")
        zaženi(_generiraj_demo())
    elif args.ukaz == "csv":
        zaženi(_preberi_csv(args.datoteka), args.fleksibilno)
    else:
        parser.print_help()
        sys.exit(0)


if __name__ == "__main__":
    main()
