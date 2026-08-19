# Omrežnica – izračun in optimizacija omrežnine

Python knjižnica in CLI orodje za **izračun in optimizacijo omrežnine električne energije** v Sloveniji po veljavni 5-blokovni tarifi AGEN-RS (od 1. 1. 2024).

---

## Funkcionalnosti

| Modul | Opis |
|---|---|
| `tarihe.py` | Tarifni bloki, cene in razporeditev po urah/dnevih/sezonah |
| `kalkulator.py` | Mesečni izračun omrežnine iz urnih meritev moči/energije |
| `optimizator.py` | Optimalna dogovorjena moč + predlogi premika fleksibilnih bremen |
| `cli.py` | Ukazna vrstica (`demo` ali `csv`) |

---

## Hitri začetek

### Namestitev

```bash
cd omreznicna_optimizacija
pip install -e .
```

### CLI – demo podatki

```bash
omreznica demo
```

### CLI – lastni CSV

```bash
omreznica csv podatki.csv --fleksibilno 3.0
```

Pričakovana oblika CSV:

```
cas,energija_kwh,max_moc_kw
2024-01-01T00:00:00,0.35,0.42
2024-01-01T01:00:00,0.28,0.31
...
```

### Uporaba kot knjižnica

```python
from datetime import datetime
from omreznica.kalkulator import UrniVnos, izracunaj_mesec
from omreznica.optimizator import povzetek_optimizacije, predlog_premika_bremen

vnosi = [
    UrniVnos(cas=datetime(2024, 1, 15, 10), energija_kwh=3.5, max_moc_kw=4.2),
    UrniVnos(cas=datetime(2024, 1, 15, 22), energija_kwh=0.5, max_moc_kw=0.7),
]

meseci = izracunaj_mesec(vnosi)
for m in meseci:
    print(m.povzetek())
    print(povzetek_optimizacije(m))

predlogi = predlog_premika_bremen(vnosi, fleksibilna_energija_kwh=2.0, mesec=1)
for p in predlogi[:3]:
    print(f"Premakni {p.energija_kwh} kWh iz {p.izvorna_ura}h (blok {p.blok_iz}) v {p.ciljni_ura}h (blok {p.blok_v}) → prihranek {p.prihranek_eur:.4f} €")
```

---

## Tarifna razporeditev blokov

### Visoka sezona (november – februar)

| Ure | Delovni dan | Vikend |
|---|---|---|
| 00–05 | 5 | 5 |
| 06–07 | 4 | 5 |
| 08–08 | 3 | 5 |
| 09–10 | 2 | 5 |
| 11–13 | 1 | 5 |
| 14–15 | 2 | 5 |
| 16–17 | 1 | 5 |
| 18–18 | 1 | 5 |
| 19–20 | 2 | 5 |
| 21–21 | 2 | 5 |
| 22–22 | 3 | 5 |
| 23–23 | 4 | 5 |

### Nizka sezona (marec – oktober)

| Ure | Delovni dan | Vikend |
|---|---|---|
| 00–05 | 5 | 5 |
| 06–07 | 4 | 5 |
| 08–15 | 2–3 | 5 |
| 16–21 | 2–3 | 5 |
| 22–23 | 4–5 | 5 |

---

## Testi

```bash
pip install pytest
pytest
```

---

## Viri

- Akt o metodologiji za obračun omrežnine in kriterijih za ugotavljanje upravičenih stroškov za elektroenergetska omrežja (AGEN-RS)
- [Uradni list RS](https://www.uradni-list.si/)
