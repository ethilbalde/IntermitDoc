# -*- coding: utf-8 -*-
"""Tests for are.py (ARE estimation, annexes 8 and 10)."""
import pytest

import are


def test_aj_brute_floor_annexe_8():
    aj, *_ = are.aj_brute(0, 0, "8")
    assert aj == 38.00


def test_aj_brute_floor_annexe_10():
    aj, *_ = are.aj_brute(0, 0, "10")
    assert aj == 44.00


def test_aj_brute_formula_annexe_8():
    aj, a, b, c = are.aj_brute(507, 14400, "8")
    assert a == pytest.approx(31.96 * 0.42 * 14400 / 5000)
    assert b == pytest.approx(31.96 * 0.26)
    assert c == pytest.approx(31.96 * 0.40)
    assert aj == pytest.approx(a + b + c)


def test_aj_brute_ceiling():
    aj, *_ = are.aj_brute(5000, 10_000_000, "8")
    assert aj == are.PLAFOND_AJ


def test_sjm_uses_annexe_divisor():
    assert are.sjm(8000, 400, "8") == pytest.approx(8000 / 50)
    assert are.sjm(8000, 400, "10") == pytest.approx(8000 / 40)
    assert are.sjm(8000, 0, "8") == 0.0


def test_aj_nette_no_deduction_at_minimum():
    assert are.aj_nette(31.96, 150) == (31.96, 0.0, 0.0, 0.0)


def test_aj_nette_retraite_only_below_csg_threshold():
    net, retraite, csg, crds = are.aj_nette(62.0, 200)
    assert retraite == pytest.approx(200 * 0.0093)
    assert csg == 0.0 and crds == 0.0
    assert net == pytest.approx(62.0 - 1.86)


def test_aj_nette_csg_above_threshold_without_retraite():
    net, retraite, csg, crds = are.aj_nette(80.0, 200)
    assert retraite == 0.0
    assert csg == pytest.approx(80 * 0.9825 * 0.062)
    assert crds == pytest.approx(80 * 0.9825 * 0.005)
    assert net == pytest.approx(80 - csg - crds)


def test_aj_nette_reduced_csg():
    net, _, csg, crds = are.aj_nette(70.0, 200, "reduit")
    assert csg == pytest.approx(70 * 0.9825 * 0.038)
    assert net == pytest.approx(70 * (1 - 0.9825 * 0.043))


def test_aj_nette_csg_exempt():
    assert are.aj_nette(70.0, 200, "exonere") == (70.0, 0.0, 0.0, 0.0)


def test_aj_nette_unknown_rate_falls_back_to_full():
    assert are.aj_nette(70.0, 200, "???") == are.aj_nette(70.0, 200, "plein")


def test_franchise_cp_capped_at_30():
    assert are.franchise_cp(96 * 8, "8") == 10
    assert are.franchise_cp(5000, "8") == 30


def test_franchise_salaires_zero_for_modest_income():
    assert are.franchise_salaires(10800, 432, "8") == 0


def test_franchise_salaires_formula_high_income():
    sr, nht = 36000, 576  # 72 worked days, SJM = 500
    attendu = (sr / are.SMIC_MENSUEL) * (500 / (3 * are.SMIC_JOURNALIER)) - 27
    assert are.franchise_salaires(sr, nht, "8") == int(attendu)
    assert are.franchise_salaires(sr, nht, "8") == 23  # SMIC 12.51 (2026-12-01)


def test_franchise_salaires_spread_over_8_months():
    assert are.franchise_salaires_par_mois(25) == 4
    assert are.franchise_salaires_par_mois(0) == 0


def test_rappel_annuel_due_on_new_year():
    assert are.rappel_annuel_du(2026, 2027) is True


def test_rappel_annuel_not_due_same_year():
    assert are.rappel_annuel_du(2027, 2027) is False


def test_rappel_annuel_missing_value_not_due():
    assert are.rappel_annuel_du(None, 2027) is False
    assert are.rappel_annuel_du("abc", 2027) is False


def test_message_rappel_mentions_current_csg_rate():
    msg = are.message_rappel_annuel(2027, "reduit")
    assert "2027" in msg and "3,8" in msg


# ---------------------------------------------------------------------------
# 12-month sliding window
# ---------------------------------------------------------------------------
from datetime import date


def _c(debut, fin, heures=10, salaire=100):
    return {"date_debut": debut, "date_fin": fin, "heures": str(heures), "salaire": str(salaire)}


def test_ajouter_mois_end_of_month():
    assert are.ajouter_mois(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert are.ajouter_mois(date(2024, 2, 29), 12) == date(2025, 2, 28)
    assert are.ajouter_mois(date(2026, 3, 15), -12) == date(2025, 3, 15)


def test_date_sortie_fenetre():
    assert are.date_sortie_fenetre("2026-04-10") == date(2027, 4, 10)
    assert are.date_sortie_fenetre("") is None


def test_fenetre_reference_drops_old_contracts():
    contrats = [_c("2025-01-05", "2025-01-06", 20),
                _c("2025-06-01", "2025-06-02", 30),
                _c("2026-03-01", "2026-03-10", 40)]
    f = are.fenetre_reference(contrats)
    assert f["fin"] == date(2026, 3, 10)
    assert f["debut"] == date(2025, 3, 11)
    assert f["heures"] == 70
    assert len(f["exclus"]) == 1


def test_fenetre_reference_respects_limit():
    contrats = [_c("2026-01-01", "2026-01-02", 10), _c("2026-05-01", "2026-05-02", 99)]
    f = are.fenetre_reference(contrats, date_limite=date(2026, 3, 28))
    assert f["fin"] == date(2026, 1, 2)
    assert f["heures"] == 10


def test_fenetre_reference_empty():
    f = are.fenetre_reference([])
    assert f["fin"] is None and f["heures"] == 0


def test_prochaine_sortie_groups_hours():
    contrats = [_c("2026-02-01", "2026-02-01", 8), _c("2026-02-01", "2026-02-02", 12),
                _c("2026-05-01", "2026-05-01", 5)]
    d, h = are.prochaine_sortie(contrats, date(2026, 12, 18))
    assert d == date(2027, 2, 1) and h == 20


def test_droit_option_needs_507h():
    r = are.droit_option(400, 15, 100, 80)
    assert not r["possible"] and r["aj_ok"]


def test_droit_option_low_general_aj():
    r = are.droit_option(510, 20, 300, 40)
    assert r["possible"] and r["aj_ok"]


def test_droit_option_global_amount_30_percent():
    # general: 50 x 200 = 10 000 ; intermittent: 40 x 365 = 14 600 >= 13 000
    r = are.droit_option(600, 50, 200, 40)
    assert r["possible"] and r["montant_ok"] and not r["aj_ok"]
    assert r["seuil_montant"] == pytest.approx(13000)


def test_droit_option_refused_when_not_enough_gain():
    r = are.droit_option(600, 50, 300, 40)
    assert not r["possible"]


def test_droit_option_empty_general():
    r = are.droit_option(600, 0, 0, 40)
    assert not r["possible"]


def test_meilleure_aj_picks_best_annexe():
    brute, nette, annexe = are.meilleure_aj(600, 15000, "8+10", "reduit")
    assert brute == max(are.aj_brute(600, 15000, "8")[0], are.aj_brute(600, 15000, "10")[0])
    assert nette <= brute


def test_jours_general_a_consommer():
    # general 50 x 300 = 15 000 ; intermittent 14 600 -> remaining must be <= 14 600 / 1.3 / 50 = 224.6 days
    assert are.jours_general_a_consommer(50, 300, 14600) == 76
    assert are.jours_general_a_consommer(50, 200, 14600) == 0
    assert are.jours_general_a_consommer(0, 0, 14600) == 0


def test_brut_manquant_option_reaches_threshold():
    nht, sr = 600, 10000
    aj0 = are.meilleure_aj(nht, sr, "8")[0]
    seuil = (aj0 + 5) * 365
    extra = are.brut_manquant_option(nht, sr, "8", seuil)
    assert are.meilleure_aj(nht, sr + extra, "8")[0] * 365 >= seuil
    assert are.meilleure_aj(nht, sr + extra - 2, "8")[0] * 365 < seuil


def test_brut_manquant_option_zero_or_unreachable():
    assert are.brut_manquant_option(600, 10000, "8", 1000) == 0.0
    assert are.brut_manquant_option(600, 10000, "8", (are.PLAFOND_AJ + 1) * 365) is None
