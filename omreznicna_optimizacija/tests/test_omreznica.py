"""
Testi za izračun in optimizacijo omrežnine.
Pokriva: tarihe, fn_leCEST, q_koledar, kalkulator, optimizator, q_opt_moc, q_omreznina, config.
"""

import pytest
from datetime import date, datetime

from omreznica.tarihe import casovni_blok, blok_za_uro, CENE_BLOKOV, TarifniBlok
from omreznica.fn_leCEST import je_cest, cest_zacetek, cest_konec, _zadnja_nedelja
from omreznica.q_koledar import generiraj_koledar, prazniki_za_leto
from omreznica.kalkulator import UrniVnos, izracunaj_mesec
from omreznica.optimizator import optimizacija_moci, predlog_premika_bremen
from omreznica.q_opt_moc import (
    optimiziraj_mesec, optimiziraj,
    IntervalnaMeritev, CenikVrstica,
)
from omreznica.q_omreznina import (
    sestavi, _presezena_moc, _presezena_jalova, _izracunaj_strosek,
)
from omreznica.entsoe import ENTSOEVrstica, _fill_down, _pocisti_dst
from omreznica.config import ParmStore, CfgStore


# ===========================================================================
# fn_leCEST
# ===========================================================================

class TestFnLeCEST:
    def test_zadnja_nedelja_januar_2026(self):
        # Zadnja nedelja januarja 2026: 25. jan
        d = _zadnja_nedelja(2026, 1)
        assert d == date(2026, 1, 25)
        assert d.weekday() == 6  # nedelja

    def test_cest_zacetek_2026(self):
        # Zadnja nedelja marca 2026 ob 02:00
        start = cest_zacetek(2026)
        assert start.month == 3
        assert start.weekday() == 6
        assert start.hour == 2

    def test_cest_konec_2026(self):
        end = cest_konec(2026)
        assert end.month == 10
        assert end.weekday() == 6
        assert end.hour == 3

    def test_januar_je_cet(self):
        assert not je_cest(datetime(2026, 1, 15, 12, 0))

    def test_julij_je_cest(self):
        assert je_cest(datetime(2026, 7, 15, 12, 0))

    def test_december_je_cet(self):
        assert not je_cest(datetime(2026, 12, 1, 0, 0))


# ===========================================================================
# Tarifni bloki – casovni_blok (1:1 z Power Query q_koledar)
# ===========================================================================

class TestCasovniBlok:
    # Višja sezona (jan), delavnik (ponedeljek=0)
    def test_visja_delavnik_konicna_ura(self):
        assert casovni_blok(10, 1, 0) == 1   # 07–14

    def test_visja_delavnik_nocna_ura(self):
        assert casovni_blok(3, 1, 0) == 3    # h<6

    def test_visja_delavnik_ura_14_15(self):
        assert casovni_blok(14, 1, 0) == 2   # 14–16

    def test_visja_delavnik_ura_16_do_20(self):
        assert casovni_blok(17, 1, 0) == 1   # 16–20

    def test_visja_dela_prost_konicna(self):
        assert casovni_blok(10, 1, 5) == 2   # vikend, 7–14

    def test_visja_dela_prost_nocna(self):
        assert casovni_blok(3, 1, 5) == 4    # vikend, h<6

    def test_nizja_delavnik_konicna(self):
        assert casovni_blok(10, 5, 0) == 2   # maj, 7–14

    def test_nizja_delavnik_nocna(self):
        assert casovni_blok(3, 5, 0) == 4    # maj, h<6

    def test_nizja_dela_prost_nocna(self):
        assert casovni_blok(3, 5, 5) == 5    # maj, vikend, h<6

    def test_nizja_dela_prost_vmesna(self):
        assert casovni_blok(10, 5, 5) == 3   # maj, vikend, 7–14

    def test_praznik_enako_vikend(self):
        # Praznik na ponedeljek = dela prost → enako kot vikend
        assert casovni_blok(10, 1, 0, je_praznik=True) == casovni_blok(10, 1, 5)

    def test_vsi_bloki_v_cene(self):
        for b in range(1, 6):
            assert b in CENE_BLOKOV


# ===========================================================================
# q_koledar
# ===========================================================================

class TestQKoledar:
    def test_stevilo_intervalov_2026(self):
        kal = generiraj_koledar(2026)
        # 365 dni * 96 = 35040; minus DST preskok (4 intervali)
        assert 35036 <= len(kal) <= 35040

    def test_novo_leto_je_praznik(self):
        kal = generiraj_koledar(2026)
        prv = next(v for v in kal if v.DateTime == datetime(2026, 1, 1, 0, 0))
        assert prv.Praznik == 1
        assert prv.ImePraznika == "Novo leto"

    def test_vikend_sobota(self):
        kal = generiraj_koledar(2026)
        # 3. jan 2026 je sobota
        sob = next(v for v in kal if v.Datum == date(2026, 1, 3) and v.DateTime.hour == 12)
        assert sob.Vikend == 1

    def test_sezona_hi_januar(self):
        kal = generiraj_koledar(2026)
        v = next(v for v in kal if v.Datum == date(2026, 1, 15))
        assert v.SezonaHi == 1

    def test_sezona_lo_maj(self):
        kal = generiraj_koledar(2026)
        v = next(v for v in kal if v.Datum == date(2026, 5, 1))
        assert v.SezonaLo == 1

    def test_prazniki_2026_stevilo(self):
        pr = prazniki_za_leto(2026)
        assert len(pr) >= 15  # vsaj 15 dni


# ===========================================================================
# Kalkulator
# ===========================================================================

class TestKalkulator:
    def _vnos(self, cas, energija=1.0, moc=2.0, je_praznik=False):
        return UrniVnos(cas=cas, energija_kwh=energija, max_moc_kw=moc, je_praznik=je_praznik)

    def test_en_mesec_vrne_en_rezultat(self):
        vnosi = [self._vnos(datetime(2026, 1, 15, 10))]
        r = izracunaj_mesec(vnosi)
        assert len(r) == 1 and r[0].mesec == 1

    def test_strosek_je_pozitiven(self):
        vnosi = [self._vnos(datetime(2026, 1, 15, 10))]
        assert izracunaj_mesec(vnosi)[0].skupni_strosek > 0

    def test_praznik_premakne_blok(self):
        # Ponedeljek, jan, ura 10 → brez praznika blok 1, s praznikom blok 2
        brez = casovni_blok(10, 1, 0, je_praznik=False)
        s_pr = casovni_blok(10, 1, 0, je_praznik=True)
        assert brez == 1
        assert s_pr == 2

    def test_energija_se_akumulira(self):
        cas = datetime(2026, 1, 6, 10)  # torek, ni praznik, višja sezona → blok 1
        vnosi = [
            UrniVnos(cas=cas, energija_kwh=1.0, max_moc_kw=2.0),
            UrniVnos(cas=cas, energija_kwh=1.0, max_moc_kw=3.0),
        ]
        m = izracunaj_mesec(vnosi)[0]
        bn = casovni_blok(10, 1, cas.weekday())
        blok = m.bloki[bn]
        assert abs(blok.energija_kwh - 2.0) < 1e-9
        assert abs(blok.max_moc_kw - 3.0) < 1e-9


# ===========================================================================
# Optimizator (obstoječ – enostavna logika)
# ===========================================================================

class TestOptimizator:
    def _mesecni_izracun(self):
        cas = datetime(2026, 1, 6, 10)  # torek
        vnosi = [UrniVnos(cas=cas, energija_kwh=5.0, max_moc_kw=4.0)]
        return izracunaj_mesec(vnosi)[0]

    def test_optimizacija_vrne_vse_bloke(self):
        m = self._mesecni_izracun()
        opt = optimizacija_moci(m)
        assert len(opt) == 5

    def test_varnostni_faktor(self):
        m = self._mesecni_izracun()
        opt = optimizacija_moci(m, varnostni_faktor=1.20)
        for o in opt:
            blok = m.bloki[o.blok]
            assert abs(o.priporocena_moc_kw - blok.max_moc_kw * 1.20) < 0.01

    def test_prihranek_ob_visoki_dogovorjeni(self):
        m = self._mesecni_izracun()
        dog = {1: 10.0, 2: 10.0, 3: 10.0, 4: 10.0, 5: 10.0}
        opt = optimizacija_moci(m, varnostni_faktor=1.10, dogovorjena_moc=dog)
        b1 = next(o for o in opt if o.blok == 1)
        assert b1.prihranek_eur > 0

    def test_premik_priporocila(self):
        predlogi = predlog_premika_bremen([], 2.0, mesec=1, dan_v_tednu=0)
        assert len(predlogi) > 0
        assert all(p.prihranek_eur >= 0 for p in predlogi)


# ===========================================================================
# q_opt_moc – optimizacijski algoritem (1:1 z Power Query)
# ===========================================================================

class TestQOptMoc:
    def _cenik(self):
        return [
            CenikVrstica(
                velja_od=date(2026, 1, 1), velja_do=date(2026, 12, 31),
                cb=cb,
                cena_moc=8.60 if cb == 1 else (4.30 if cb == 2 else (1.80 if cb == 3 else (0.90 if cb == 4 else 0.0))),
                cena_moc_znizana=None,
                faktor_presezene=2.0,
            )
            for cb in range(1, 6)
        ]

    def test_monotono_pravilo(self):
        mesec = date(2026, 1, 1)
        # Meritve samo v bloku 1 (visoka moč), bloki 2-5 prazni
        moci_po_cb = {1: [1200.0] * 10, 2: [], 3: [], 4: [], 5: []}
        akt = {cb: None for cb in range(1, 6)}
        rez = optimiziraj_mesec(moci_po_cb, akt, self._cenik(), mesec, min_moc=1051.0)
        opts = [r.optimalna_dogovorjena_kw for r in rez]
        # Monotono: vsak naslednji >= prejšnji
        for i in range(1, len(opts)):
            assert opts[i] >= opts[i - 1], f"CB{i+1}={opts[i]} < CB{i}={opts[i-1]}"

    def test_brez_meritev_ostani_na_min(self):
        mesec = date(2026, 1, 1)
        moci_po_cb = {cb: [] for cb in range(1, 6)}
        akt = {cb: None for cb in range(1, 6)}
        rez = optimiziraj_mesec(moci_po_cb, akt, self._cenik(), mesec, min_moc=1051.0)
        for r in rez:
            assert r.optimalna_dogovorjena_kw == 1051.0

    def test_brez_tarife_cb5_brez_presezka(self):
        mesec = date(2026, 1, 1)
        moci_po_cb = {cb: [2000.0] * 5 for cb in range(1, 6)}
        akt = {cb: None for cb in range(1, 6)}
        rez = optimiziraj_mesec(moci_po_cb, akt, self._cenik(), mesec, min_moc=1051.0)
        cb5 = next(r for r in rez if r.cb == 5)
        assert cb5.presezena_kw_opt is None
        assert cb5.skupaj_opt_eur is None

    def test_optimizacija_polni_seznam(self):
        meritve = [
            IntervalnaMeritev(datum=date(2026, 1, 15), ap_kwh=300.0, casovni_blok=1),
            IntervalnaMeritev(datum=date(2026, 1, 15), ap_kwh=200.0, casovni_blok=2),
        ]
        rez = optimiziraj(meritve, self._cenik(), min_moc=1051.0)
        assert len(rez) == 5  # CB 1-5 za jan 2026


# ===========================================================================
# q_omreznina – izračunani stolpci
# ===========================================================================

class TestQOmreznina:
    def test_strosek(self):
        # Cena=100 EUR/MWh, A+=1 kWh → Strošek = 0.10 EUR
        assert abs(_izracunaj_strosek(100.0, 1.0) - 0.10) < 1e-9

    def test_strosek_none_ce_ni_cene(self):
        assert _izracunaj_strosek(None, 1.0) is None

    def test_presezena_moc(self):
        # A+=0.5 kWh → moč = 2 kW, dogovorjena = 1.5 kW → presežek = 0.5 kW
        assert abs(_presezena_moc(0.5, 1.5) - 0.5) < 1e-9

    def test_presezena_moc_nicla_ce_pod_dogov(self):
        assert _presezena_moc(0.1, 10.0) == 0.0

    def test_presezena_jalova_tan_phi(self):
        # R=0.5, A=1.0 → presežek = max(0, 0.5 - 1.0*0.32868) = 0.17132
        pres = _presezena_jalova(0.5, 1.0)
        assert pres is not None
        assert abs(pres - 0.1713) < 0.0001

    def test_presezena_jalova_brez_presezka(self):
        # R=0.1, A=1.0 → 0.1 < 0.32868 → presežek = 0
        assert _presezena_jalova(0.1, 1.0) == 0.0

    def test_sestavi_vrne_vrstice(self):
        rez = sestavi(2026, cene=[], meritve=[])
        assert len(rez) == 35040 - 4 or len(rez) >= 35036


# ===========================================================================
# ENTSO-E fill_down in DST cleanup
# ===========================================================================

class TestEntsoe:
    def test_fill_down(self):
        vrstice = [
            ENTSOEVrstica(DateTime=datetime(2026, 1, 1, 0, 0), Cena=100.0),
            ENTSOEVrstica(DateTime=datetime(2026, 1, 1, 0, 15), Cena=None),
            ENTSOEVrstica(DateTime=datetime(2026, 1, 1, 0, 30), Cena=None),
        ]
        zapolnjene = _fill_down(vrstice)
        assert all(v.Cena == 100.0 for v in zapolnjene)

    def test_fill_down_brez_cene(self):
        vrstice = [ENTSOEVrstica(DateTime=datetime(2026, 1, 1, 0, 0), Cena=None)]
        zapolnjene = _fill_down(vrstice)
        assert zapolnjene[0].Cena is None


# ===========================================================================
# Config
# ===========================================================================

class TestConfig:
    def test_parm_store_get(self):
        ps = ParmStore.iz_seznama([
            {"Key": "test_num", "Value": "42.5", "Type": "number", "Enabled": True}
        ])
        assert ps.get("test_num") == 42.5

    def test_parm_store_default(self):
        ps = ParmStore()
        assert ps.get("neobstojeci", "privzeto") == "privzeto"

    def test_parm_store_logical(self):
        ps = ParmStore.iz_seznama([
            {"Key": "flag", "Value": "true", "Type": "logical", "Enabled": True}
        ])
        assert ps.get("flag") is True

    def test_parm_store_date(self):
        ps = ParmStore.iz_seznama([
            {"Key": "datum", "Value": "2026-01-01", "Type": "date", "Enabled": True}
        ])
        assert ps.get("datum") == date(2026, 1, 1)

    def test_cfg_store_get(self):
        cfg = CfgStore.iz_seznama([
            {"QueryName": "entsoe", "Enabled": True, "TriggerType": "always"}
        ])
        v = cfg.get("entsoe")
        assert v is not None
        assert v.enabled is True

    def test_cfg_store_privzeti(self):
        cfg = CfgStore.privzeti()
        assert cfg.je_aktiven("entsoe")
        assert cfg.get("entsoeMap").trigger_type == "when_new_date"
