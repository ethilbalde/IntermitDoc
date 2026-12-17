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
