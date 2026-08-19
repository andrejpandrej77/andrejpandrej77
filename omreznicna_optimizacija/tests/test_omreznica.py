"""
Testi za izračun in optimizacijo omrežnine.
"""

import pytest
from datetime import datetime

from omreznica.tarihe import blok_za_uro, CENE_BLOKOV, TarifniBlok
from omreznica.kalkulator import UrniVnos, izracunaj_mesec
from omreznica.optimizator import optimizacija_moci, predlog_premika_bremen


# ---------------------------------------------------------------------------
# Tarifni bloki
# ---------------------------------------------------------------------------

class TestBlokZaUro:
    def test_visoka_sezona_delovni_dan_konicna_ura(self):
        # Januar, ponedeljek, 10h -> blok 1 (visoka tarifa)
        assert blok_za_uro(10, 1, 0) == 1

    def test_visoka_sezona_delovni_dan_nocna_ura(self):
        # Januar, ponedeljek, 02h -> blok 5
        assert blok_za_uro(2, 1, 0) == 5

    def test_visoka_sezona_vikend(self):
        # Januar, sobota, katera koli ura -> blok 5
        for h in range(24):
            assert blok_za_uro(h, 1, 5) == 5

    def test_nizka_sezona_delovni_dan_konicna_ura(self):
        # Maj, ponedeljek, 10h -> blok 2
        assert blok_za_uro(10, 5, 0) == 2

    def test_vsi_bloki_v_cene(self):
        for b in range(1, 6):
            assert b in CENE_BLOKOV


# ---------------------------------------------------------------------------
# Kalkulator
# ---------------------------------------------------------------------------

class TestKalkulator:
    def _vnosi_za_uro(self, ura: int, mesec: int, dan: int = 1) -> list:
        cas = datetime(2024, mesec, dan, ura)
        return [UrniVnos(cas=cas, energija_kwh=1.0, max_moc_kw=2.0)]

    def test_en_mesec_vrne_en_rezultat(self):
        vnosi = self._vnosi_za_uro(10, 1)
        rezultati = izracunaj_mesec(vnosi)
        assert len(rezultati) == 1
        assert rezultati[0].mesec == 1

    def test_dva_meseca_vrneta_dva_rezultata(self):
        vnosi = self._vnosi_za_uro(10, 1) + self._vnosi_za_uro(10, 3)
        rezultati = izracunaj_mesec(vnosi)
        assert len(rezultati) == 2

    def test_strosek_je_pozitiven(self):
        vnosi = self._vnosi_za_uro(10, 1)
        m = izracunaj_mesec(vnosi)[0]
        assert m.skupni_strosek > 0

    def test_energija_se_akumulira(self):
        # Dve isti uri -> dvakrat energija, max moč
        cas = datetime(2024, 1, 1, 10)
        vnosi = [
            UrniVnos(cas=cas, energija_kwh=1.0, max_moc_kw=2.0),
            UrniVnos(cas=cas, energija_kwh=1.0, max_moc_kw=3.0),
        ]
        m = izracunaj_mesec(vnosi)[0]
        blok = m.bloki[blok_za_uro(10, 1, cas.weekday())]
        assert abs(blok.energija_kwh - 2.0) < 1e-9
        assert abs(blok.max_moc_kw - 3.0) < 1e-9  # max, ne vsota


# ---------------------------------------------------------------------------
# Optimizator
# ---------------------------------------------------------------------------

class TestOptimizator:
    def _mesecni_izracun(self):
        cas = datetime(2024, 1, 2, 10)  # torek
        vnosi = [UrniVnos(cas=cas, energija_kwh=5.0, max_moc_kw=4.0)]
        return izracunaj_mesec(vnosi)[0]

    def test_optimizacija_moci_vrne_vse_bloke(self):
        m = self._mesecni_izracun()
        opt = optimizacija_moci(m)
        assert len(opt) == 5

    def test_optimalna_moc_vkljucuje_varnostni_faktor(self):
        m = self._mesecni_izracun()
        opt = optimizacija_moci(m, varnostni_faktor=1.20)
        for o in opt:
            blok = m.bloki[o.blok]
            assert abs(o.priporocena_moc_kw - blok.max_moc_kw * 1.20) < 0.01

    def test_prihranek_ob_visoki_dogovorjeni_moci(self):
        m = self._mesecni_izracun()
        # blok 1 ima max_moc_kw=4.0; dogovorjena je 10 kW -> prihranek = (10 - 4*1.1) * 8.6
        dogovorjena = {1: 10.0, 2: 10.0, 3: 10.0, 4: 10.0, 5: 10.0}
        opt = optimizacija_moci(m, varnostni_faktor=1.10, dogovorjena_moc=dogovorjena)
        blok1 = next(o for o in opt if o.blok == 1)
        assert blok1.prihranek_eur > 0

    def test_predlog_premika_vrne_priporocila(self):
        predlogi = predlog_premika_bremen([], 2.0, mesec=1, dan_v_tednu=0)
        assert len(predlogi) > 0

    def test_predlog_premika_prihranek_je_pozitiven(self):
        predlogi = predlog_premika_bremen([], 2.0, mesec=1, dan_v_tednu=0)
        assert all(p.prihranek_eur >= 0 for p in predlogi)
