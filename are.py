# -*- coding: utf-8 -*-
"""
ARE estimation for intermittents (annexes 8 and 10) — pure functions, no tkinter.

Values checked on 2026-12-16 (SMIC and AE rates re-checked on 2026-12-17) against the France Travail intermittents guide
(September 2026) and service-public / info.gouv pages. They are estimates:
only France Travail computes the real rights.
"""
import math

VALEURS_AU = "janvier 2027"

AJ_MIN = 31.96            # Since 2023-07-01; not revalued on 2026-07-01
PLAFOND_AJ = 174.80       # Since 2024-01-01
CARENCE = 7               # Délai d'attente (days)
SEUIL_HEURES = 507

SMIC_HORAIRE = 12.51      # 2026-12-01, décret n° 2026-1082 (no new raise on 2027-01-01)
SMIC_MENSUEL = 1897.35    # 2026-12-01, 35 h
# Calendar-based daily SMIC (35 h / 7 days), as used by the franchise formula
SMIC_JOURNALIER = SMIC_HORAIRE * 35 / 7

TAUX_RETRAITE_SJM = 0.0093   # Retraite complémentaire: 0.93 % of the SJM
SEUIL_CSG = 62.0             # Above it: CSG/CRDS instead of retraite complémentaire
TAUX_CRDS = 0.005
# CSG rate depends on the revenu fiscal de référence (shown on the admission letter)
TAUX_CSG = {"plein": 0.062, "reduit": 0.038, "exonere": 0.0}
LIBELLES_CSG = {"plein": "Taux plein 6,2 %", "reduit": "Taux réduit 3,8 %",
                "exonere": "Exonéré"}
ASSIETTE_CSG = 0.9825

FRANCHISE_CP_MAX = 30
FRANCHISE_SAL_MOIS_MAX = 8

# (coeff_SR1, seuil_SR, coeff_SR2, coeff_NHT1, seuil_NHT, coeff_NHT2, coeff_C, plancher)
ANNEXE_PARAMS = {
    "8":  (0.42, 14400, 0.05, 0.26, 720, 0.08, 0.40, 38.00),
    "10": (0.36, 13700, 0.05, 0.26, 690, 0.08, 0.70, 44.00),
}

# Hours per worked day used by France Travail for the SJM
DIVISEUR_JOURS = {"8": 8, "10": 10}


def aj_brute(nht: float, sr: float, annexe: str) -> tuple:
    """Return (aj, part_a, part_b, part_c) with the official A+B+C formula."""
    a1, seuil_sr, a2, b1, seuil_nht, b2, coeff_c, plancher = ANNEXE_PARAMS[annexe]
    partie_a = AJ_MIN * (a1 * min(sr, seuil_sr) + a2 * max(0.0, sr - seuil_sr)) / 5000
    partie_b = AJ_MIN * (b1 * min(nht, seuil_nht) + b2 * max(0.0, nht - seuil_nht)) / 507
    partie_c = AJ_MIN * coeff_c
    aj = max(plancher, min(PLAFOND_AJ, partie_a + partie_b + partie_c))
    return aj, partie_a, partie_b, partie_c


def jours_travailles(nht: float, annexe: str) -> float:
    return nht / DIVISEUR_JOURS.get(annexe, 8) if nht > 0 else 0.0


def sjm(sr: float, nht: float, annexe: str) -> float:
    """Salaire journalier moyen = SR / (NHT / 8) (annexe 8) or / 10 (annexe 10)."""
    jours = jours_travailles(nht, annexe)
    return sr / jours if jours > 0 else 0.0


def aj_nette(aj: float, sjm_val: float, taux_csg: str = "plein") -> tuple:
    """Return (net, retraite, csg, crds).

    Tiers from the France Travail guide, confirmed by a real admission letter:
    retraite complémentaire only up to 62 EUR, CSG/CRDS only above.
    """
    if aj <= AJ_MIN:
        return aj, 0.0, 0.0, 0.0
    if aj <= SEUIL_CSG:
        retraite = sjm_val * TAUX_RETRAITE_SJM
        return aj - retraite, retraite, 0.0, 0.0
    if taux_csg == "exonere":
        return aj, 0.0, 0.0, 0.0
    csg = aj * ASSIETTE_CSG * TAUX_CSG.get(taux_csg, TAUX_CSG["plein"])
    crds = aj * ASSIETTE_CSG * TAUX_CRDS
    return aj - csg - crds, 0.0, csg, crds


def franchise_cp(nht: float, annexe: str) -> int:
    """2.5 days per 24 worked days, capped at 30."""
    jours = jours_travailles(nht, annexe)
    return min(FRANCHISE_CP_MAX, round(jours * 2.5 / 24))


def franchise_salaires(sr: float, nht: float, annexe: str) -> int:
    """(SR / SMIC mensuel) x (SJM / (3 x SMIC journalier)) - 27, floored, never capped."""
    sjm_val = sjm(sr, nht, annexe)
    if sr <= 0 or sjm_val <= 0:
        return 0
    jours = (sr / SMIC_MENSUEL) * (sjm_val / (3 * SMIC_JOURNALIER)) - 27
    return max(0, math.floor(jours))


def franchise_salaires_par_mois(total: int) -> int:
    """Days withheld per month: total spread over at most 8 months, rounded up."""
    return math.ceil(total / FRANCHISE_SAL_MOIS_MAX) if total > 0 else 0


def rappel_annuel_du(derniere_annee, annee: int) -> bool:
    """Yearly January reminder (CSG rate, SMIC, rates) due when not yet acknowledged this year.

    A missing value means a fresh install or upgrade: the caller records the
    current year without nagging.
    """
    try:
        return int(derniere_annee) < annee
    except (TypeError, ValueError):
        return False


def message_rappel_annuel(annee: int, taux_csg: str) -> str:
    libelle = LIBELLES_CSG.get(taux_csg, LIBELLES_CSG["plein"])
    return (
        f"Nouvelle année {annee} : deux vérifications pour garder des estimations justes.\n\n"
        f"1. Taux de CSG sur votre allocation (actuellement : {libelle}).\n"
        "   France Travail le revoit chaque 1er janvier d'après votre revenu fiscal. "
        "Vérifiez-le sur votre dernier avis de paiement ou courrier France Travail.\n\n"
        f"2. Les taux intégrés à l'app (SMIC, taux auto-entrepreneur, AJ minimale) "
        f"datent de {VALEURS_AU}. Installez la dernière mise à jour d'IntermitDoc "
        "si une version plus récente existe.\n\n"
        "Ouvrir les Paramètres maintenant ?"
    )
