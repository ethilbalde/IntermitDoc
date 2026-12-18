# -*- coding: utf-8 -*-
"""
ARE estimation for intermittents (annexes 8 and 10) — pure functions, no tkinter.

Values checked on 2026-12-16 (SMIC and AE rates re-checked on 2026-12-17) against the France Travail intermittents guide
(September 2026) and service-public / info.gouv pages. They are estimates:
only France Travail computes the real rights.
"""
import math
from datetime import date, timedelta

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

# Droit d'option (régime général -> annexes 8/10), convention 15/11/2024 annexe 10 art. 26 §2:
# allowed with 507 h if the remaining general AJ <= 20 EUR, or if the new global
# amount is at least 30 % above the global amount of the remaining general rights.
OPTION_AJ_MAX = 20.0
OPTION_MAJORATION = 0.30
# Assumption: an intermittent right lasts 12 months (until the date anniversaire)
OPTION_JOURS_INTERMITTENT = 365

MOIS_FENETRE = 12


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


# ---------------------------------------------------------------------------
# 12-month sliding window (période de référence) and remaining rights
# ---------------------------------------------------------------------------

def ajouter_mois(d: date, mois: int) -> date:
    """Add (or subtract) whole months; 29-31 fall back to the month's last day."""
    total = d.year * 12 + (d.month - 1) + mois
    annee, m = divmod(total, 12)
    m += 1
    for jour in (d.day, 30, 29, 28):
        try:
            return date(annee, m, jour)
        except ValueError:
            continue
    raise ValueError(d)


def _to_date(valeur):
    if isinstance(valeur, date):
        return valeur
    try:
        return date.fromisoformat(str(valeur)[:10])
    except ValueError:
        return None


def _float(valeur) -> float:
    try:
        return float(valeur)
    except (TypeError, ValueError):
        return 0.0


def date_sortie_fenetre(date_debut) -> date | None:
    """Date from which a contract no longer counts: start + 12 months.

    The window is the 12 months before the last contract end, so a contract
    drops out as soon as a later contract ends 12 months or more after it started.
    """
    d = _to_date(date_debut)
    return ajouter_mois(d, MOIS_FENETRE) if d else None


def fenetre_reference(contrats: list, date_limite=None) -> dict:
    """Split contracts into those inside / outside the 12-month window.

    `contrats`: dicts with ISO `date_debut`, `date_fin`, `heures`, `salaire`.
    `date_limite`: only contracts ending on or before it are considered
    (e.g. the date anniversaire). The window ends on the last contract end.
    A contract starting before the window is excluded (same rule as Suivi).
    """
    limite = _to_date(date_limite) if date_limite else None
    candidats = []
    for c in contrats:
        debut, fin = _to_date(c.get("date_debut")), _to_date(c.get("date_fin"))
        if not debut or not fin:
            continue
        if limite and fin > limite:
            continue
        candidats.append((debut, fin, c))
    if not candidats:
        return {"fin": None, "debut": None, "retenus": [], "exclus": [],
                "heures": 0.0, "salaire": 0.0}

    fin_fenetre = max(fin for _, fin, _ in candidats)
    debut_fenetre = ajouter_mois(fin_fenetre, -MOIS_FENETRE) + timedelta(days=1)
    retenus = [c for debut, _, c in candidats if debut >= debut_fenetre]
    exclus = [c for debut, _, c in candidats if debut < debut_fenetre]
    return {
        "fin": fin_fenetre,
        "debut": debut_fenetre,
        "retenus": retenus,
        "exclus": exclus,
        "heures": sum(_float(c.get("heures")) for c in retenus),
        "salaire": sum(_float(c.get("salaire")) for c in retenus),
    }


def prochaine_sortie(contrats: list, apres) -> tuple:
    """(date, hours) of the next contracts leaving the window after `apres`."""
    apres = _to_date(apres)
    sorties = {}
    for c in contrats:
        s = date_sortie_fenetre(c.get("date_debut"))
        if s and apres and s > apres:
            sorties[s] = sorties.get(s, 0.0) + _float(c.get("heures"))
    if not sorties:
        return None, 0.0
    d = min(sorties)
    return d, sorties[d]


def droit_option(heures: float, aj_general: float, jours_general: float,
                 aj_intermittent: float,
                 jours_intermittent: int = OPTION_JOURS_INTERMITTENT) -> dict:
    """Estimate whether the droit d'option is open (pure, no I/O)."""
    global_general = max(0.0, aj_general) * max(0.0, jours_general)
    global_inter = max(0.0, aj_intermittent) * jours_intermittent
    heures_ok = heures >= SEUIL_HEURES
    aj_ok = 0 < aj_general <= OPTION_AJ_MAX
    seuil = global_general * (1 + OPTION_MAJORATION)
    montant_ok = global_general > 0 and global_inter >= seuil
    return {
        "possible": heures_ok and (aj_ok or montant_ok),
        "heures_ok": heures_ok,
        "aj_ok": aj_ok,
        "montant_ok": montant_ok,
        "global_general": global_general,
        "global_intermittent": global_inter,
        "seuil_montant": seuil,
    }


def jours_general_a_consommer(aj_general: float, jours_general: float,
                               global_intermittent: float) -> int:
    """General-regime days to use up so the new right reaches +30 % of what is left."""
    if aj_general <= 0 or jours_general <= 0:
        return 0
    jours_max = global_intermittent / ((1 + OPTION_MAJORATION) * aj_general)
    return max(0, math.ceil(jours_general - jours_max - 1e-9))


def brut_manquant_option(nht: float, sr: float, annexe_cfg: str, seuil_global: float,
                         jours_intermittent: int = OPTION_JOURS_INTERMITTENT):
    """Extra gross salary (same hours) for the intermittent global amount to reach
    `seuil_global`. None if out of reach (AJ ceiling)."""
    aj_cible = seuil_global / jours_intermittent
    if meilleure_aj(nht, sr, annexe_cfg)[0] >= aj_cible:
        return 0.0
    if aj_cible > PLAFOND_AJ:
        return None
    bas, haut = 0.0, 1.0
    while meilleure_aj(nht, sr + haut, annexe_cfg)[0] < aj_cible:
        haut *= 2
        if haut > 10_000_000:
            return None
    for _ in range(60):
        milieu = (bas + haut) / 2
        if meilleure_aj(nht, sr + milieu, annexe_cfg)[0] >= aj_cible:
            haut = milieu
        else:
            bas = milieu
    return math.ceil(haut)


def meilleure_aj(nht: float, sr: float, annexe_cfg: str, taux_csg: str = "plein") -> tuple:
    """(aj_brute, aj_nette, annexe) — for '8+10', keep the most favourable annexe."""
    annexes = ["8", "10"] if annexe_cfg == "8+10" else \
              [annexe_cfg if annexe_cfg in ("8", "10") else "8"]
    annexe = max(annexes, key=lambda a: aj_brute(nht, sr, a)[0])
    brute = aj_brute(nht, sr, annexe)[0]
    nette = aj_nette(brute, sjm(sr, nht, annexe), taux_csg)[0]
    return brute, nette, annexe
