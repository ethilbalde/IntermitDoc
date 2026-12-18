# -*- coding: utf-8 -*-
"""Tab 2 — Mes droits: ARE tracking, ARE calculation, 12-month window, PDF report."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import date as _date_today
from pathlib import Path

import are
import theme as TH

from ui import commun
from ui.commun import (
    _scanner_tous_docs,
    SEUIL_SALAIRE_RENTABLE,
    _deduplication_previsionnels,
    _prevs_mois_courant_et_precedent,
    _DialogueRapportDedup,
    DialogueRapport,
)

def _accent(nom: str) -> str:
    """Text accent colour from the current theme palette (readable in light and dark)."""
    return {
        "vert": TH.SUCCESS, "rouge": TH.DANGER, "orange": TH.WARNING,
        "violet": TH.PURPLE_MED, "bleu": TH.PRIMARY_DARK, "sarcelle": TH.SUCCESS,
    }[nom]


def _prevs_en_docs(prevs: list) -> list:
    """Prévisionnels store the day only: rebuild full ISO dates from annee + mois."""
    docs = []
    for p in prevs:
        d = {**p, "type": p.get("type", "AEM")}
        a, mo, dd_raw = d.get("annee", ""), d.get("mois", ""), d.get("date_debut", "")
        df_raw = d.get("date_fin", dd_raw)
        if a and mo and dd_raw and len(dd_raw) == 2:
            d["date_debut"] = f"{a}-{mo}-{dd_raw}"
            d["date_fin"] = f"{a}-{mo}-{df_raw}" if df_raw and len(df_raw) == 2 else d["date_debut"]
        if "salaire" not in d:
            d["salaire"] = d.get("salaire_brut", "")
        docs.append(d)
    return docs


def _calculer_stats(docs: list, date_debut_str: str, date_fin_str: str,
                    annexe: str = "8", taux_csg: str = "plein") -> dict:
    """
    Filtre les docs sur la période et calcule heures, salaires, SJR, employeurs.
    Seuls les AEM comptent pour les heures ; AEM + BP pour les salaires.
    `annexe` : "8", "10" ou "8+10" — pilote la formule d'allocation journalière.
    """
    try:
        d_debut = _date_today.fromisoformat(date_debut_str)
        d_fin   = _date_today.fromisoformat(date_fin_str)
    except ValueError:
        return {}

    docs_periode = [
        d for d in docs
        if d.get("date_debut", "") >= date_debut_str
        and d.get("date_fin",   "") <= date_fin_str
    ]

    total_heures  = 0.0
    total_salaire = 0.0
    employeurs    = set()
    docs_aem = []
    docs_bp  = []

    for d in docs_periode:
        emp = d.get("employeur", "")
        if emp:
            employeurs.add(emp)
        if d["type"] == "AEM":
            docs_aem.append(d)
            try:
                total_heures  += float(d["heures"])
            except (ValueError, TypeError):
                pass
            try:
                total_salaire += float(d["salaire"])
            except (ValueError, TypeError):
                pass
        elif d["type"] == "BP":
            docs_bp.append(d)
            try:
                total_salaire += float(d["salaire"])
            except (ValueError, TypeError):
                pass

    # SJR = salaire brut total / jours calendaires de la période
    nb_jours = max(1, (d_fin - d_debut).days + 1)
    sjr = total_salaire / nb_jours if total_salaire else 0.0

    # Estimation allocation journalière : formule officielle intermittents
    # A+B+C — alignée sur DialogueCalculARE et tauxintermittent.net.
    # Pour "8+10" on calcule les deux annexes et on retient la plus favorable
    # (le détail par annexe reste visible dans le dialogue Calculer ARE).
    if total_heures or total_salaire:
        annexes = ["8", "10"] if annexe == "8+10" else \
                  [annexe if annexe in ("8", "10") else "8"]
        meilleure = max(annexes,
                        key=lambda a: are.aj_brute(total_heures, total_salaire, a)[0])
        aj_estime = are.aj_brute(total_heures, total_salaire, meilleure)[0]
        aj_nette_estime = are.aj_nette(
            aj_estime, are.sjm(total_salaire, total_heures, meilleure), taux_csg)[0]
    else:
        aj_estime = 0.0
        aj_nette_estime = 0.0

    return {
        "docs_periode":    docs_periode,
        "nb_docs":         len(docs_periode),
        "total_heures":    total_heures,
        "total_salaire":   total_salaire,
        "manquantes":      max(0.0, 507 - total_heures),
        "pct_507":         min(1.0, total_heures / 507),
        "pct_720":         min(1.0, total_heures / 720),
        "pct_salaire":     min(1.0, total_salaire / SEUIL_SALAIRE_RENTABLE),
        "employeurs":      sorted(employeurs),
        "nb_employeurs":   len(employeurs),
        "sjr":             sjr,
        "aj_estime":       aj_estime,
        "aj_nette_estime": aj_nette_estime,
        "nb_jours":        nb_jours,
        "droits_ouverts":  total_heures >= 507,
    }


def _generer_pdf_bilan(chemin_dest: str, stats: dict,
                        date_debut_str: str, date_fin_str: str) -> None:
    """Génère un PDF bilan avec PyMuPDF (déjà disponible dans l'exe)."""
    import fitz

    BLEU  = (0.098, 0.376, 0.753)
    BLANC = (1, 1, 1)
    NOIR  = (0, 0, 0)
    GRIS  = (0.95, 0.95, 0.95)
    VERT  = (0.082, 0.537, 0.231)
    ROUGE = (0.8, 0.1, 0.1)

    doc  = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4

    # — En-tête —
    page.draw_rect(fitz.Rect(0, 0, 595, 70), color=BLEU, fill=BLEU)
    page.insert_text((30, 44), "BILAN INTERMITTENT DU SPECTACLE", fontsize=17,
                     color=BLANC, fontname="helv")
    page.insert_text((30, 62), f"IntermitDoc — généré le {_date_today.today().strftime('%d/%m/%Y')}",
                     fontsize=9, color=(0.8, 0.9, 1.0), fontname="helv")

    y = 90

    def ligne(texte, taille=10, couleur=NOIR, gras=False, indent=30):
        nonlocal y
        fn = "helvB" if gras else "helv"
        page.insert_text((indent, y), texte, fontsize=taille, color=couleur, fontname=fn)
        y += taille + 5

    def separateur(couleur=BLEU):
        nonlocal y
        page.draw_line((30, y), (565, y), color=couleur, width=0.5)
        y += 8

    # — Période —
    ligne(f"Période de référence : {date_debut_str}  →  {date_fin_str}",
          taille=10, couleur=BLEU, gras=True)
    y += 4
    separateur()

    # — Progression heures (507h seuil / 720h max) —
    ligne("PROGRESSION HEURES  (seuil : 507h — cible : 720h)", taille=11, gras=True)
    y += 2

    barre_x, barre_w, barre_h = 30, 535, 20
    # Fond
    page.draw_rect(fitz.Rect(barre_x, y, barre_x+barre_w, y+barre_h),
                   color=(0.85, 0.85, 0.85), fill=(0.85, 0.85, 0.85))
    # Remplissage (échelle = 720h)
    pct_720 = stats.get("pct_720", 0)
    fill_w_h = int(barre_w * pct_720)
    fill_col_h = VERT if stats.get("droits_ouverts") else BLEU
    if fill_w_h > 0:
        page.draw_rect(fitz.Rect(barre_x, y, barre_x+fill_w_h, y+barre_h),
                       color=fill_col_h, fill=fill_col_h)
    # Marqueur 507h (rouge pointillé)
    x_507 = barre_x + int(barre_w * 507/720)
    page.draw_line((x_507, y-3), (x_507, y+barre_h+3), color=ROUGE, width=1.5)
    page.insert_text((x_507-8, y+barre_h+9), "507h", fontsize=7, color=ROUGE, fontname="helv")
    # Marqueur 720h (orange)
    page.insert_text((barre_x+barre_w-14, y+barre_h+9), "720h", fontsize=7,
                     color=(0.9, 0.4, 0), fontname="helv")
    # Valeur
    h_txt = f"{stats.get('total_heures', 0):.0f}h  ({pct_720*100:.0f}% des 720h)"
    page.insert_text((barre_x+barre_w//2-50, y+14), h_txt,
                     fontsize=9, color=BLANC, fontname="helvB")
    y += barre_h + 18

    # — Progression salaire (cible 14 400 €) —
    ligne("PROGRESSION SALAIRE BRUT  (cible : 14 400 €)", taille=11, gras=True)
    y += 2

    VIOLET = (0.48, 0.10, 0.55)
    page.draw_rect(fitz.Rect(barre_x, y, barre_x+barre_w, y+barre_h),
                   color=(0.85, 0.85, 0.85), fill=(0.85, 0.85, 0.85))
    pct_sal = stats.get("pct_salaire", 0)
    fill_w_s = int(barre_w * pct_sal)
    if fill_w_s > 0:
        page.draw_rect(fitz.Rect(barre_x, y, barre_x+fill_w_s, y+barre_h),
                       color=VIOLET, fill=VIOLET)
    page.insert_text((barre_x+barre_w-22, y+barre_h+9), "14 400€", fontsize=7,
                     color=(0.9, 0.4, 0), fontname="helv")
    s_txt = f"{stats.get('total_salaire', 0):.0f} €  ({pct_sal*100:.0f}% des 14 400 €)"
    page.insert_text((barre_x+barre_w//2-55, y+14), s_txt,
                     fontsize=9, color=BLANC, fontname="helvB")
    y += barre_h + 18

    statut = "DROITS OUVERTS" if stats.get("droits_ouverts") else \
             f"{stats.get('manquantes', 0):.0f}h manquantes pour ouvrir les droits"
    statut_col = VERT if stats.get("droits_ouverts") else ROUGE
    ligne(statut, taille=11, couleur=statut_col, gras=True)
    y += 4
    separateur()

    # — Chiffres clés —
    ligne("CHIFFRES CLÉS", taille=11, gras=True)
    y += 2
    chiffres = [
        ("Heures travaillées",     f"{stats.get('total_heures', 0):.1f} h"),
        ("Salaire brut total",     f"{stats.get('total_salaire', 0):.2f} EUR"),
        ("Nombre de contrats AEM", str(len([d for d in stats.get('docs_periode', []) if d['type']=='AEM']))),
        ("Employeurs différents",  str(stats.get('nb_employeurs', 0))),
        ("Jours calendaires",      str(stats.get('nb_jours', 0))),
        ("SJR estimé",             f"{stats.get('sjr', 0):.2f} EUR/jour"),
        ("Allocation brute estimée", f"~{stats.get('aj_estime', 0):.2f} EUR/jour"),
    ]
    for label, val in chiffres:
        page.draw_rect(fitz.Rect(30, y-10, 565, y+4), color=GRIS, fill=GRIS)
        page.insert_text((34, y),  label, fontsize=9.5, color=NOIR, fontname="helv")
        page.insert_text((380, y), val,   fontsize=9.5, color=BLEU, fontname="helvB")
        y += 18

    y += 4
    separateur()

    # — Employeurs —
    ligne("EMPLOYEURS SUR LA PÉRIODE", taille=11, gras=True)
    y += 2
    for emp in stats.get("employeurs", []):
        ligne(f"• {emp}", taille=9.5, indent=40)

    y += 4
    separateur()

    # — Tableau des contrats —
    ligne("DÉTAIL DES CONTRATS", taille=11, gras=True)
    y += 4

    col_x = [30, 100, 170, 290, 400, 470]
    entetes = ["Type", "Début", "Fin", "Employeur", "Heures", "Salaire"]
    page.draw_rect(fitz.Rect(30, y-10, 565, y+4), color=BLEU, fill=BLEU)
    for cx, ent in zip(col_x, entetes):
        page.insert_text((cx, y), ent, fontsize=8.5, color=BLANC, fontname="helvB")
    y += 14

    for i, d in enumerate(stats.get("docs_periode", [])):
        if y > 800:  # sécurité : nouvelle page si débordement
            page = doc.new_page(width=595, height=842)
            y = 40
        bg = GRIS if i % 2 == 0 else BLANC
        page.draw_rect(fitz.Rect(30, y-9, 565, y+5), color=bg, fill=bg)
        vals = [d["type"], d["date_debut"], d["date_fin"],
                d["employeur"][:20], f"{d['heures']}h" if d['heures'] else "-",
                f"{d['salaire']} EUR" if d['salaire'] else "-"]
        for cx, v in zip(col_x, vals):
            page.insert_text((cx, y), str(v), fontsize=8, color=NOIR, fontname="helv")
        y += 14

    # — Note légale —
    y += 10
    separateur((0.7, 0.7, 0.7))
    ligne("Note : les calculs SJR et allocation sont des estimations. "
          "Seul France Travail peut déterminer vos droits exacts.",
          taille=7.5, couleur=(0.5, 0.5, 0.5))

    doc.save(chemin_dest)
    doc.close()


# ---------------------------------------------------------------------------
# Onglet Mes droits
# ---------------------------------------------------------------------------
class OngletSuivi(tk.Frame):
    """Tableau de bord du suivi des droits intermittent."""

    def __init__(self, parent, cfg_getter, **kwargs):
        super().__init__(parent, **kwargs)
        self._cfg_getter  = cfg_getter
        self._docs_tous   = []
        self._prevs       = []
        self._stats       = {}
        self._stats_prev  = {}   # stats incluant le prévisionnel
        self._construire()

    # ---- Construction -------------------------------------------------------

    def _construire(self):
        cfg_init = self._cfg_getter()
        today = _date_today.today()
        # Inputs live in the "Date anniversaire…" dialog; the variables stay here
        self.var_dossier = tk.StringVar()
        self.var_date_ann_suivi = tk.StringVar(value=cfg_init.get("date_anniversaire", ""))
        self.var_date_debut = tk.StringVar(value=str(today.replace(year=today.year - 1)))
        self.var_date_fin = tk.StringVar(value=str(today))

        page = tk.Frame(self, bg=TH.SURFACE)
        page.pack(fill=tk.BOTH, expand=True, padx=32, pady=(22, 16))

        # ── En-tête : titre + période + actions ───────────────────────────
        entete = tk.Frame(page, bg=TH.SURFACE)
        entete.pack(fill=tk.X)
        gauche = tk.Frame(entete, bg=TH.SURFACE)
        gauche.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(gauche, text="Mes droits", font=TH.FONT_TITLE, bg=TH.SURFACE,
                 fg=TH.TEXT_PRIMARY, anchor="w").pack(anchor="w")
        self._lbl_periode = tk.Label(gauche, text="", font=TH.FONT_BASE, bg=TH.SURFACE,
                                     fg=TH.TEXT_SECONDARY, anchor="w", justify=tk.LEFT)
        self._lbl_periode.pack(anchor="w")
        # Kept for fenetre_principale._maj_titre(): urgency / annexe warnings
        self._lbl_anniversaire = tk.Label(gauche, text="", font=TH.FONT_LABEL,
                                          bg=TH.SURFACE, anchor="w")
        self._lbl_annexe = tk.Label(gauche, text="", font=TH.FONT_LABEL,
                                    bg=TH.SURFACE, fg=TH.DANGER, anchor="w")

        droite = tk.Frame(entete, bg=TH.SURFACE)
        droite.pack(side=tk.RIGHT, anchor="n", pady=(8, 0))
        TH.Bouton(droite, "Actualiser", self._actualiser, variante="fort").pack(side=tk.RIGHT)
        TH.Bouton(droite, "Date anniversaire…", self._ouvrir_periode).pack(
            side=tk.RIGHT, padx=(0, 10))

        # ── Carte principale : heures ─────────────────────────────────────
        hero = TH.Carte(page, padding=22)
        hero.pack(fill=tk.X, pady=(18, 14))
        h = hero.inner
        ligne_titre = tk.Frame(h, bg=TH.CARD)
        ligne_titre.pack(fill=tk.X)
        tk.Label(ligne_titre, text="Heures sur la période", font=TH.FONT_SECTION,
                 bg=TH.CARD, fg=TH.TEXT_PRIMARY).pack(side=tk.LEFT)
        self.lbl_statut = tk.Label(ligne_titre, text="", font=TH.FONT_LABEL, padx=10, pady=3)
        self.lbl_statut.pack(side=tk.RIGHT)

        ligne_total = tk.Frame(h, bg=TH.CARD)
        ligne_total.pack(fill=tk.X, pady=(4, 0))
        self._lbl_heures = tk.Label(ligne_total, text="— h", font=TH.FONT_DISPLAY,
                                    bg=TH.CARD, fg=TH.TEXT_PRIMARY)
        self._lbl_heures.pack(side=tk.LEFT)
        tk.Label(ligne_total, text="  sur 507 h nécessaires", font=TH.FONT_HEADING_LIGHT,
                 bg=TH.CARD, fg=TH.TEXT_SECONDARY).pack(side=tk.LEFT, anchor="s", pady=(0, 9))

        self._canvas_barre = tk.Canvas(h, height=56, bg=TH.CARD, highlightthickness=0)
        self._canvas_barre.pack(fill=tk.X, pady=(8, 0))
        self._canvas_barre.bind("<Configure>", lambda _e: self._stats and self._afficher_barre())

        self.lbl_progression = tk.Label(h, text="", font=TH.FONT_BASE, bg=TH.CARD,
                                        anchor="w", justify=tk.LEFT)
        self.lbl_progression.pack(fill=tk.X)
        self.lbl_employeurs = tk.Label(h, text="", font=TH.FONT_SMALL, bg=TH.CARD,
                                       fg=TH.TEXT_MUTED, anchor="w", justify=tk.LEFT)
        self.lbl_employeurs.pack(fill=tk.X, pady=(2, 0))
        h.bind("<Configure>", self._ajuster_retour_ligne)

        # ── 4 chiffres clés ───────────────────────────────────────────────
        rangee = tk.Frame(page, bg=TH.SURFACE)
        rangee.pack(fill=tk.X)
        self._labels_chiffres = {}
        self._labels_prev = {}
        kpi_defs = [
            ("salaire", "Salaire brut"),
            ("sjr",     "Salaire journalier de réf."),
            ("aj",      "Allocation par jour"),
            ("mois",    "Allocation sur 30 jours"),
        ]
        for col, (key, titre) in enumerate(kpi_defs):
            carte = TH.Carte(rangee, padding=18)
            carte.grid(row=0, column=col, sticky="new", padx=(0 if col == 0 else 14, 0))
            rangee.grid_columnconfigure(col, weight=1, uniform="kpi")
            c = carte.inner
            tk.Label(c, text=titre, font=TH.FONT_SMALL, bg=TH.CARD,
                     fg=TH.TEXT_SECONDARY, anchor="w").pack(anchor="w")
            lbl_val = tk.Label(c, text="—", font=TH.FONT_KPI_VALUE, bg=TH.CARD,
                               fg=TH.TEXT_PRIMARY, anchor="w")
            lbl_val.pack(anchor="w", pady=(4, 2))
            lbl_prev = tk.Label(c, text="", font=TH.FONT_SMALL, bg=TH.CARD,
                                fg=TH.TEXT_MUTED, anchor="w")
            lbl_prev.pack(anchor="w")
            self._labels_chiffres[key] = lbl_val
            self._labels_prev[key] = lbl_prev

        # ── Salaire brut vs seuil 14 400 € ────────────────────────────────
        carte_sal = TH.Carte(page, padding=18)
        carte_sal.pack(fill=tk.X, pady=(14, 0))
        s = carte_sal.inner
        ligne_sal = tk.Frame(s, bg=TH.CARD)
        ligne_sal.pack(fill=tk.X)
        tk.Label(ligne_sal, text="Salaire brut sur la période", font=TH.FONT_LABEL,
                 bg=TH.CARD, fg=TH.TEXT_PRIMARY).pack(side=tk.LEFT)
        self._lbl_salaire_seuil = tk.Label(ligne_sal, text="", font=TH.FONT_BASE,
                                           bg=TH.CARD, fg=TH.TEXT_SECONDARY)
        self._lbl_salaire_seuil.pack(side=tk.RIGHT)
        self._canvas_salaire = tk.Canvas(s, height=18, bg=TH.CARD, highlightthickness=0)
        self._canvas_salaire.pack(fill=tk.X, pady=(8, 0))
        self._canvas_salaire.bind("<Configure>",
                                  lambda _e: self._stats and self._afficher_barre())
        self.lbl_alerte_salaire = tk.Label(s, text="", font=TH.FONT_LABEL, bg=TH.CARD,
                                           anchor="w", justify=tk.LEFT)
        self.lbl_alerte_salaire.pack(fill=tk.X)

        # ── Aller plus loin ───────────────────────────────────────────────
        tk.Label(page, text="Aller plus loin", font=TH.FONT_SECTION, bg=TH.SURFACE,
                 fg=TH.TEXT_PRIMARY).pack(anchor="w", pady=(20, 8))
        actions = tk.Frame(page, bg=TH.SURFACE)
        actions.pack(anchor="w")
        for texte, commande in (
                ("Calculer l'ARE et les congés spectacle", self._ouvrir_calcul_are),
                ("Droit d'option", self._ouvrir_droit_option),
                ("Exporter le bilan en PDF", self._exporter_pdf)):
            TH.Bouton(actions, texte, commande).pack(side=tk.LEFT, padx=(0, 10))

        pied = tk.Frame(page, bg=TH.SURFACE)
        pied.pack(fill=tk.X, pady=(14, 0))
        tk.Label(pied, text="Montants estimés. Seul France Travail calcule vos droits exacts.",
                 font=TH.FONT_SMALL, bg=TH.SURFACE, fg=TH.TEXT_MUTED).pack(side=tk.LEFT)
        self.lbl_bas = tk.Label(pied, text="", font=TH.FONT_SMALL, bg=TH.SURFACE,
                                fg=TH.TEXT_MUTED)
        self.lbl_bas.pack(side=tk.RIGHT)

        self._maj_lbl_annexe()
        self._maj_lbl_anniversaire()

    def _ouvrir_periode(self):
        DialoguePeriode(self)

    # ---- Logique ------------------------------------------------------------

    def _maj_lbl_annexe(self):
        """Show a warning line only when the annexe is not configured."""
        annexe = self._cfg_getter().get("annexe", "")
        if annexe in ("8", "10", "8+10"):
            self._lbl_annexe.config(text="")
            self._lbl_annexe.pack_forget()
            return
        self._lbl_annexe.config(text="Annexe non définie : allez dans Outils → Paramètres")
        self._lbl_annexe.pack(anchor="w", pady=(2, 0))

    def _maj_lbl_anniversaire(self, heures: float = -1):
        """Period line + countdown to the anniversary date (urgent below 30 days)."""
        from datetime import date as _d
        periode = self._texte_periode()
        date_ann_str = self._cfg_getter().get("date_anniversaire", "").strip()
        urgence, couleur = "", TH.TEXT_SECONDARY
        if not date_ann_str:
            suite = "Date anniversaire non définie (bouton « Date anniversaire… »)."
        else:
            try:
                jour, mois = int(date_ann_str[:2]), int(date_ann_str[3:5])
                today = _d.today()
                ann = _d(today.year, mois, jour)
                if ann <= today:   # the period starts the day after the anniversary
                    ann = _d(today.year + 1, mois, jour)
                jours = (ann - today).days
                suite = f"Date anniversaire le {ann.strftime('%d/%m/%Y')}, dans {jours} jours."
                if jours == 0:
                    urgence, couleur = "Date anniversaire aujourd'hui : contactez France Travail.", TH.DANGER
                elif jours <= 7:
                    urgence, couleur = f"Date anniversaire dans {jours} jour(s) : urgent.", TH.DANGER
                elif jours <= 30:
                    urgence, couleur = f"Date anniversaire dans {jours} jours : vérifiez vos droits.", TH.WARNING
            except (ValueError, IndexError):
                suite = "Date anniversaire invalide (format attendu : JJ/MM)."
        self._lbl_periode.config(text=f"{periode} {suite}".strip())
        self._lbl_anniversaire.config(text=urgence, fg=couleur)
        if urgence:
            self._lbl_anniversaire.pack(anchor="w", pady=(2, 0))
        else:
            self._lbl_anniversaire.pack_forget()

    def _texte_periode(self) -> str:
        from datetime import date as _d
        mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
                "août", "septembre", "octobre", "novembre", "décembre"]
        try:
            d1 = _d.fromisoformat(self.var_date_debut.get().strip())
            d2 = _d.fromisoformat(self.var_date_fin.get().strip())
        except ValueError:
            return ""

        def fr(d):
            return f"{d.day} {mois[d.month - 1]} {d.year}"
        return f"Période du {fr(d1)} au {fr(d2)}."

    def _appliquer_date_ann(self):
        """Sauvegarde la date anniversaire depuis le champ Suivi et recalcule."""
        from config import charger_config, sauvegarder_config
        val = self.var_date_ann_suivi.get().strip()
        # Valider format JJ/MM
        import re as _re
        if val and not _re.match(r"^\d{2}/\d{2}$", val):
            messagebox.showwarning("Format invalide",
                "La date anniversaire doit être au format JJ/MM (ex: 15/06).",
                parent=self)
            return
        cfg = self._cfg_getter()
        cfg["date_anniversaire"] = val
        sauvegarder_config(cfg)
        self._maj_lbl_anniversaire()
        # Recalculer la période depuis la date anniversaire
        if val:
            self._appliquer_periode_anniversaire(val)

    def _appliquer_periode_anniversaire(self, date_ann_str: str):
        """Calcule et applique la période actuelle basée sur la date anniversaire."""
        from datetime import date, timedelta
        try:
            jour, mois = int(date_ann_str[:2]), int(date_ann_str[3:5])
            today = date.today()
            # Date anniversaire précédente = début de période (lendemain)
            anniv_prec = date(today.year, mois, jour)
            if anniv_prec >= today:
                anniv_prec = date(today.year - 1, mois, jour)
            debut = anniv_prec + timedelta(days=1)
            # Date anniversaire courante = fin de période
            fin = date(anniv_prec.year + 1, mois, jour)
            self.var_date_debut.set(str(debut))
            self.var_date_fin.set(str(fin))
            self._recalculer()
        except (ValueError, IndexError):
            pass

    def _choisir_dossier(self):
        d = filedialog.askdirectory(title="Choisir le dossier de documents classifiés")
        if d:
            self.var_dossier.set(d)
            self._actualiser()

    def _actualiser(self):
        """Recharge tous les docs du dossier, déduplique les prévisionnels et recalcule."""
        from previsionnel import charger_previsionnels
        dossier = self.var_dossier.get().strip()
        cfg = self._cfg_getter()
        if not dossier:
            dossier = cfg.get("dossier_base", "")
            if dossier:
                self.var_dossier.set(dossier)
        if not dossier or not Path(dossier).is_dir():
            messagebox.showwarning("Dossier invalide",
                                   "Sélectionnez un dossier contenant vos documents classifiés.")
            return
        self._docs_tous = _scanner_tous_docs(dossier)

        # Déduplication prévisionnels vs AEM réels
        if not commun._dedup_en_cours:
            commun._dedup_en_cours = True
            self.after(60000, self._reset_dedup)
            rapport = _deduplication_previsionnels(self._docs_tous)
            en_attente_visibles = _prevs_mois_courant_et_precedent(rapport["en_attente"])
            if rapport["supprimes"] or rapport["conflits"] or en_attente_visibles:
                _DialogueRapportDedup(self, rapport["supprimes"],
                                      rapport["conflits"], en_attente_visibles)

        # Recharger après suppressions éventuelles
        self._prevs = charger_previsionnels()

        # Si date anniversaire configurée, calculer automatiquement la période
        date_ann = cfg.get("date_anniversaire", "").strip()
        if date_ann:
            self._appliquer_periode_anniversaire(date_ann)
        else:
            self._recalculer()

    def _reset_dedup(self):
        commun._dedup_en_cours = False

    def _recalculer(self):
        """Recalcule les stats réel + prévisionnel et met à jour l'UI."""
        d1 = self.var_date_debut.get().strip()
        d2 = self.var_date_fin.get().strip()
        annexe = self._cfg_getter().get("annexe", "8")
        taux_csg = self._cfg_getter().get("taux_csg", "plein")
        self._stats = _calculer_stats(self._docs_tous, d1, d2, annexe=annexe,
                                      taux_csg=taux_csg)
        # Stats combinées réel + prévisionnel (pour les jauges)
        # Reconstruct full ISO dates from annee+mois+day before filtering
        docs_prev_comme_docs = _prevs_en_docs(self._prevs)
        self._stats_prev = _calculer_stats(
            self._docs_tous + docs_prev_comme_docs, d1, d2, annexe=annexe,
            taux_csg=taux_csg
        )
        self._afficher_barre()
        self._afficher_chiffres()
        self._maj_resume_periode()

    def _ajouter_previsionnel(self):
        """Ouvre le dialogue de saisie d'un contrat prévisionnel."""
        from previsionnel import ajouter_previsionnel, charger_previsionnels
        dlg = DialoguePrevisionnel(self)
        self.wait_window(dlg)
        if dlg.contrat:
            ajouter_previsionnel(dlg.contrat)
            self._prevs = charger_previsionnels()
            self._recalculer()
            self._log_externe(
                f"[Prévi] Ajouté : {dlg.contrat.get('employeur','')} "
                f"{dlg.contrat.get('date_debut','')} "
                f"{dlg.contrat.get('heures','')}h"
            )

    def _log_externe(self, msg: str):
        """Log vers la console principale si disponible."""
        try:
            master = self.winfo_toplevel()
            if hasattr(master, "_log"):
                master._log(msg)
        except Exception:
            pass

    def _ajuster_retour_ligne(self, event):
        largeur = max(200, event.width - 10)
        for lbl in (self.lbl_progression, self.lbl_employeurs, self.lbl_alerte_salaire):
            lbl.config(wraplength=largeur)

    @staticmethod
    def _barre_arrondie(c: tk.Canvas, x0: float, x1: float, y: float, epaisseur: int,
                        couleur: str) -> None:
        if x1 - x0 < 1:
            return
        demi = epaisseur / 2
        if x1 - x0 <= epaisseur:
            c.create_oval(x0, y - demi, x0 + epaisseur, y + demi, fill=couleur, outline="")
            return
        c.create_line(x0 + demi, y, x1 - demi, y, fill=couleur, width=epaisseur,
                      capstyle=tk.ROUND)

    def redessiner_jauges(self):
        """Redraw the canvas gauges with the current theme palette (after a theme switch)."""
        if self._stats:
            self._afficher_barre()

    def _afficher_barre(self):
        """Hours gauge (507 h threshold, 720 h target) and gross pay vs 14 400 EUR.
        Actual in solid colour, forecast contracts in purple behind it."""
        s  = self._stats
        sp = self._stats_prev
        heures  = s.get("total_heures",  0)
        salaire = s.get("total_salaire", 0)
        droits  = s.get("droits_ouverts", False)
        h_prev  = sp.get("total_heures",  heures)
        s_prev  = sp.get("total_salaire", salaire)

        # Hours
        c = self._canvas_barre
        c.update_idletasks()
        W = max(240, c.winfo_width())
        c.delete("all")
        c.config(bg=TH.CARD)
        x0, x1, y = 4, W - 4, 16
        utile = x1 - x0

        def x_de(h):
            return x0 + utile * min(1.0, h / 720)
        self._barre_arrondie(c, x0, x1, y, 12, TH.TRACK)
        if h_prev > heures:
            self._barre_arrondie(c, x0, x_de(h_prev), y, 12, TH.PURPLE_MED)
        self._barre_arrondie(c, x0, x_de(heures), y, 12, TH.SUCCESS if droits else TH.PRIMARY)
        x507 = x_de(507)
        c.create_line(x507, 2, x507, 30, fill=TH.TEXT_PRIMARY, width=2)
        c.create_oval(x507 - 4, 0, x507 + 4, 8, fill=TH.TEXT_PRIMARY, outline="")
        c.create_text(x507, 44, text="507 h", font=TH.FONT_LABEL, fill=TH.TEXT_PRIMARY)
        c.create_text(x1, 44, text="720 h", anchor="e", font=TH.FONT_SMALL, fill=TH.TEXT_MUTED)
        c.create_text(x0, 44, text="0", anchor="w", font=TH.FONT_SMALL, fill=TH.TEXT_MUTED)

        self._lbl_heures.config(text=f"{heures:.0f} h")
        if droits:
            self.lbl_statut.config(text="✓ Droits ouverts", bg=TH.SUCCESS_LIGHT, fg=TH.SUCCESS)
        else:
            manq = s.get("manquantes", 0)
            self.lbl_statut.config(text=f"Il manque {manq:.0f} h", bg=TH.DANGER_LIGHT,
                                   fg=TH.DANGER)

        phrases = []
        if h_prev > heures:
            phrases.append(f"+ {h_prev - heures:.0f} h de contrats prévus, soit {h_prev:.0f} h.")
        if droits and heures >= 720:
            phrases.append("Objectif de 720 h atteint.")
        elif droits:
            phrases.append(f"Il manque {720 - heures:.0f} h pour atteindre 720 h.")
        elif 338 <= heures < 507:
            phrases.append("Clause de rattrapage possible si vous avez au moins 5 ans d'ancienneté.")
        else:
            phrases.append(f"{507 - heures:.0f} h restantes pour ouvrir les droits.")
        self.lbl_progression.config(
            text=" ".join(phrases),
            fg=TH.PURPLE_MED if h_prev > heures else TH.TEXT_SECONDARY)
        self._maj_lbl_anniversaire(heures=heures)

        emps = s.get("employeurs", [])
        self.lbl_employeurs.config(
            text=(f"{len(emps)} employeur(s) : {', '.join(emps)}" if emps
                  else "Aucun employeur trouvé sur la période"))

        # Gross pay vs 14 400 EUR
        c = self._canvas_salaire
        c.update_idletasks()
        W = max(240, c.winfo_width())
        c.delete("all")
        c.config(bg=TH.CARD)
        x0, x1, y = 4, W - 4, 9
        utile = x1 - x0
        seuil = SEUIL_SALAIRE_RENTABLE

        def xs(v):
            return x0 + utile * min(1.0, v / seuil)
        self._barre_arrondie(c, x0, x1, y, 10, TH.TRACK)
        if s_prev > salaire:
            self._barre_arrondie(c, x0, xs(s_prev), y, 10, TH.PURPLE_MED)
        self._barre_arrondie(c, x0, xs(salaire), y, 10, TH.PRIMARY)
        self._lbl_salaire_seuil.config(
            text=f"{self._euros(salaire)} sur le seuil de {self._euros(seuil)}")

        if s_prev > seuil:
            self.lbl_alerte_salaire.config(
                text=f"Vous dépassez 14 400 € brut sur la période "
                     f"(+{s_prev - seuil:.0f} €, réel + prévisionnel) : au-delà de ce "
                     "montant, il est conseillé de ne plus déclarer en intermittent.",
                fg=TH.DANGER)
            self.lbl_alerte_salaire.pack(fill=tk.X, pady=(8, 0))
        else:
            self.lbl_alerte_salaire.config(text="")
            self.lbl_alerte_salaire.pack_forget()

    @staticmethod
    def _euros(v: float) -> str:
        return f"{v:,.0f} €".replace(",", " ")

    def _afficher_chiffres(self):
        s  = self._stats
        sp = self._stats_prev or s
        euros = self._euros
        sal_reel = s.get("total_salaire", 0)
        sal_prev = sp.get("total_salaire", sal_reel)
        sjr, sjr_prev = s.get("sjr", 0), sp.get("sjr", s.get("sjr", 0))
        aj, aj_prev = s.get("aj_estime", 0), sp.get("aj_estime", s.get("aj_estime", 0))
        # Full month without any worked day: daily allowance x 30
        mois_brut = aj * 30
        mois_net = s.get("aj_nette_estime", 0) * 30

        def avec_prevus(reel, prev, texte):
            return f"{texte} avec les prévus" if abs(float(prev) - float(reel)) >= 0.01 else ""

        tuiles = {
            "salaire": (euros(sal_reel), avec_prevus(sal_reel, sal_prev, euros(sal_prev))),
            "sjr":     (f"{sjr:.2f} €".replace(".", ","),
                        avec_prevus(sjr, sjr_prev, f"{sjr_prev:.2f} €".replace(".", ","))),
            "aj":      (f"{aj:.2f} €".replace(".", ","),
                        avec_prevus(aj, aj_prev, f"{aj_prev:.2f} €".replace(".", ","))),
            "mois":    (euros(mois_brut), ""),
        }
        for key, (txt, sous) in tuiles.items():
            self._labels_chiffres[key].config(text=txt)
            if key == "aj" and not sous:
                sous = "brut, estimation"
            if key == "mois":
                sous = f"{euros(mois_net)} net, estimation"
            self._labels_prev[key].config(
                text=sous, fg=TH.PURPLE_MED if "prévus" in sous else TH.TEXT_MUTED)

    def _maj_resume_periode(self):
        """Résumé texte (nb documents réels/prévisionnels) sur la période —
        remplace l'ancien tableau détaillé, retiré pour alléger l'affichage."""
        docs = self._stats.get("docs_periode", [])

        d1 = self.var_date_debut.get().strip()
        d2 = self.var_date_fin.get().strip()
        prevs_periode = []
        for p in self._prevs:
            a, mo = p.get("annee", ""), p.get("mois", "")
            dd_raw = p.get("date_debut", "")
            df_raw = p.get("date_fin", dd_raw)
            dd = f"{a}-{mo}-{dd_raw}" if (a and mo and dd_raw and len(dd_raw) == 2) else dd_raw
            df = f"{a}-{mo}-{df_raw}" if (a and mo and df_raw and len(df_raw) == 2) else dd
            if dd >= d1 and df <= d2:
                prevs_periode.append(p)

        self.lbl_bas.config(
            text=f"{len(docs)} document(s) et {len(prevs_periode)} contrat(s) prévu(s) "
                 f"sur la période, {len(self._docs_tous)} documents au total."
        )

    def _ouvrir_calcul_are(self):
        if not self._stats or not self._stats.get("nb_docs"):
            messagebox.showwarning("Aucune donnée",
                                   "Actualisez d'abord le suivi avant de calculer.")
            return
        cfg = self._cfg_getter()
        dlg = DialogueCalculARE(self, self._stats, cfg)
        dlg.focus_set()

    def _ouvrir_droit_option(self):
        if not self._docs_tous:
            messagebox.showwarning("Aucune donnée",
                                   "Actualisez d'abord le suivi avant de calculer.")
            return
        dlg = DialogueDroitOption(self, self._docs_tous, self._prevs, self._cfg_getter())
        dlg.focus_set()

    def _exporter_pdf(self):
        if not self._stats:
            messagebox.showwarning("Aucune donnée",
                                   "Actualisez d'abord le suivi avant d'exporter.")
            return
        chemin = filedialog.asksaveasfilename(
            title="Enregistrer le bilan PDF",
            defaultextension=".pdf",
            filetypes=[("PDF", "*.pdf")],
            initialfile=f"bilan_intermittent_{_date_today.today().strftime('%Y%m%d')}.pdf",
        )
        if not chemin:
            return
        try:
            _generer_pdf_bilan(
                chemin, self._stats,
                self.var_date_debut.get().strip(),
                self.var_date_fin.get().strip(),
            )
            messagebox.showinfo("Export réussi", f"PDF généré :\n{chemin}")
            import os
            os.startfile(chemin)
        except Exception as e:
            DialogueRapport.afficher(self, "Erreur export PDF", str(e))

    def rafraichir_depuis_dossier(self, dossier: str):
        """Appelable depuis l'extérieur après une classification."""
        self.var_dossier.set(dossier)
        self._docs_tous = _scanner_tous_docs(dossier)
        self._recalculer()


# ---------------------------------------------------------------------------
# Dialogue source & période (ex-bandeau du haut de Mes droits)
# ---------------------------------------------------------------------------
class DialoguePeriode(tk.Toplevel):
    """Folder, anniversary date and manual period — same variables as the tab."""

    def __init__(self, onglet: "OngletSuivi"):
        super().__init__(onglet)
        self._onglet = onglet
        self.title("Date anniversaire")
        self.configure(bg=TH.SURFACE)
        self.resizable(False, False)
        self.transient(onglet.winfo_toplevel())
        self._construire()
        self.grab_set()

    def _ligne(self, parent, libelle: str) -> tk.Frame:
        ligne = tk.Frame(parent, bg=TH.SURFACE)
        ligne.pack(fill=tk.X, pady=6)
        tk.Label(ligne, text=libelle, width=16, anchor="w", bg=TH.SURFACE,
                 fg=TH.TEXT_PRIMARY, font=TH.FONT_LABEL).pack(side=tk.LEFT)
        return ligne

    def _aide(self, parent, texte: str) -> None:
        tk.Label(parent, text=texte, bg=TH.SURFACE, fg=TH.TEXT_MUTED,
                 font=TH.FONT_SMALL).pack(side=tk.LEFT, padx=(8, 0))

    def _construire(self):
        o = self._onglet
        corps = tk.Frame(self, bg=TH.SURFACE)
        corps.pack(fill=tk.BOTH, expand=True, padx=24, pady=20)
        tk.Label(corps, text="Source et période", font=TH.FONT_SECTION, bg=TH.SURFACE,
                 fg=TH.TEXT_PRIMARY).pack(anchor="w", pady=(0, 10))

        l1 = self._ligne(corps, "Dossier")
        ttk.Entry(l1, textvariable=o.var_dossier, width=46).pack(side=tk.LEFT, padx=(0, 8))
        TH.Bouton(l1, "Parcourir…", self._parcourir).pack(side=tk.LEFT)

        l2 = self._ligne(corps, "Date anniversaire")
        ttk.Entry(l2, textvariable=o.var_date_ann_suivi, width=8).pack(side=tk.LEFT, padx=(0, 8))
        TH.Bouton(l2, "Appliquer", self._appliquer_date).pack(side=tk.LEFT)
        self._aide(l2, "JJ/MM. La période commence le lendemain.")

        l3 = self._ligne(corps, "Période manuelle")
        tk.Label(l3, text="du", bg=TH.SURFACE, fg=TH.TEXT_SECONDARY).pack(side=tk.LEFT)
        ttk.Entry(l3, textvariable=o.var_date_debut, width=11).pack(side=tk.LEFT, padx=6)
        tk.Label(l3, text="au", bg=TH.SURFACE, fg=TH.TEXT_SECONDARY).pack(side=tk.LEFT)
        ttk.Entry(l3, textvariable=o.var_date_fin, width=11).pack(side=tk.LEFT, padx=6)
        TH.Bouton(l3, "Appliquer", self._appliquer_periode).pack(side=tk.LEFT, padx=(4, 0))
        self._aide(l3, "AAAA-MM-JJ")

        bas = tk.Frame(corps, bg=TH.SURFACE)
        bas.pack(fill=tk.X, pady=(16, 0))
        TH.Bouton(bas, "Fermer", self.destroy, variante="fort").pack(side=tk.RIGHT)

    def _parcourir(self):
        d = filedialog.askdirectory(title="Choisir le dossier de documents classifiés",
                                    parent=self)
        if d:
            self._onglet.var_dossier.set(d)
            self._onglet._actualiser()

    def _appliquer_date(self):
        self._onglet._appliquer_date_ann()

    def _appliquer_periode(self):
        self._onglet._recalculer()


# ---------------------------------------------------------------------------
# Dialogue saisie contrat prévisionnel
# ---------------------------------------------------------------------------
class DialoguePrevisionnel(tk.Toplevel):
    """Formulaire de saisie d'un contrat prévisionnel."""

    TYPES = ["AEM", "BP", "CS", "CT", "STC"]

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Ajouter un contrat prévisionnel")
        self.resizable(False, False)
        self.contrat = None
        self._construire()
        self.grab_set()
        self.focus_set()

    def _construire(self):
        pad = {"padx": 10, "pady": 4}

        tk.Label(self, text="Nouveau contrat prévisionnel",
                 font=("", 11, "bold"), fg="#7B1FA2").pack(pady=(14, 6))

        frame = tk.Frame(self, padx=16)
        frame.pack(fill=tk.X)

        champs = [
            ("Type de doc",    "var_type",       None),
            ("Employeur",      "var_employeur",  None),
            ("Date début",     "var_debut",      "YYYY-MM-DD"),
            ("Date fin",       "var_fin",        "YYYY-MM-DD"),
            ("Heures prévues", "var_heures",     "ex: 120"),
            ("Salaire prévu",  "var_salaire",    "ex: 2500"),
            ("Notes",          "var_notes",      "optionnel"),
        ]

        for i, (label, attr, placeholder) in enumerate(champs):
            tk.Label(frame, text=f"{label} :", width=16,
                     anchor="e").grid(row=i, column=0, pady=3, sticky="e")
            if label == "Type de doc":
                var = tk.StringVar(value="AEM")
                setattr(self, attr, var)
                ttk.Combobox(frame, textvariable=var, values=self.TYPES,
                             width=18, state="readonly").grid(row=i, column=1, pady=3, sticky="w", padx=6)
            else:
                var = tk.StringVar()
                setattr(self, attr, var)
                e = tk.Entry(frame, textvariable=var, width=22)
                e.grid(row=i, column=1, pady=3, sticky="w", padx=6)
                if placeholder:
                    e.insert(0, placeholder)
                    e.config(fg="#AAA")
                    e.bind("<FocusIn>",
                           lambda ev, en=e, ph=placeholder: self._clear_placeholder(ev, en, ph))
                    e.bind("<FocusOut>",
                           lambda ev, en=e, ph=placeholder, v=var: self._restore_placeholder(ev, en, ph, v))

        frame_btn = tk.Frame(self, pady=14)
        frame_btn.pack()
        tk.Button(frame_btn, text="Annuler",
                  command=self.destroy,
                  padx=10, pady=5).pack(side=tk.LEFT, padx=6)
        tk.Button(frame_btn, text="Enregistrer",
                  command=self._valider,
                  bg="#7B1FA2", fg="white",
                  padx=10, pady=5).pack(side=tk.LEFT, padx=6)

    def _clear_placeholder(self, event, entry, placeholder):
        if entry.get() == placeholder:
            entry.delete(0, tk.END)
            entry.config(fg="black")

    def _restore_placeholder(self, event, entry, placeholder, var):
        if not entry.get():
            entry.insert(0, placeholder)
            entry.config(fg="#AAA")

    def _valider(self):
        def _val(attr, placeholder=""):
            v = getattr(self, attr).get().strip()
            return "" if v == placeholder else v

        employeur = _val("var_employeur")
        date_debut = _val("var_debut", "YYYY-MM-DD")
        if not employeur or not date_debut:
            messagebox.showwarning("Champ manquant",
                                   "Employeur et date de début sont obligatoires.",
                                   parent=self)
            return

        date_fin = _val("var_fin", "YYYY-MM-DD") or date_debut
        self.contrat = {
            "type":       self.var_type.get(),
            "employeur":  employeur,
            "date_debut": date_debut,
            "date_fin":   date_fin,
            "heures":     _val("var_heures", "ex: 120"),
            "salaire":    _val("var_salaire", "ex: 2500"),
            "notes":      _val("var_notes", "optionnel"),
        }
        self.destroy()


# ---------------------------------------------------------------------------
# Dialogue Calcul ARE + Congés Spectacle
# ---------------------------------------------------------------------------
class DialogueCalculARE(tk.Toplevel):
    """
    Estimation ARE et Congés Spectacle — formule officielle France Travail (valeurs décembre 2026).
    Source : Guide pratique intermittents du spectacle (France Travail).
    """

    AJ_MIN        = are.AJ_MIN
    PLAFOND_AJ    = are.PLAFOND_AJ
    CARENCE       = are.CARENCE
    ANNEXE_PARAMS = are.ANNEXE_PARAMS
    DUREE_JOURS   = 365   # Rights run until the date anniversaire (12 months)
    CONGES_PCT    = 0.10  # Rough estimate, not an official rate

    def __init__(self, parent, stats: dict, cfg: dict):
        super().__init__(parent)
        self.title("Estimation ARE & Congés Spectacle")
        self.geometry("680x720")
        self.minsize(600, 640)
        self.resizable(True, True)
        self._stats = stats
        self._cfg   = cfg
        self._construire()
        self._calculer()
        # Centrer
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        x = (self.winfo_screenwidth()  - w) // 2
        y = (self.winfo_screenheight() - h) // 2
        self.geometry(f"+{x}+{y}")

    # ── Construction ─────────────────────────────────────────────────────────

    def _construire(self):
        # En-tête
        hdr = tk.Frame(self, bg=TH.WARNING)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="Estimation ARE & Congés Spectacle",
                 bg=TH.WARNING, fg=TH.ON_SEMANTIC,
                 font=("", 13, "bold"), pady=10).pack(side=tk.LEFT, padx=14)
        annexe = self._cfg.get("annexe", "?")
        tk.Label(hdr, text=f"Annexe {annexe} — valeurs {are.VALEURS_AU}",
                 bg=TH.WARNING, fg=TH.ON_SEMANTIC,
                 font=("", 9)).pack(side=tk.RIGHT, padx=14)

        # Zone principale scrollable
        frame_scroll = tk.Frame(self)
        frame_scroll.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

        scroll = tk.Scrollbar(frame_scroll)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self._canvas = tk.Canvas(frame_scroll, yscrollcommand=scroll.set,
                                  highlightthickness=0)
        self._canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.config(command=self._canvas.yview)

        self._frame_inner = tk.Frame(self._canvas)
        self._canvas_window = self._canvas.create_window(
            (0, 0), window=self._frame_inner, anchor="nw")

        self._frame_inner.bind("<Configure>",
            lambda e: self._canvas.configure(
                scrollregion=self._canvas.bbox("all")))
        self._canvas.bind("<Configure>",
            lambda e: self._canvas.itemconfig(
                self._canvas_window, width=e.width))
        self._canvas.bind_all("<MouseWheel>",
            lambda e: self._canvas.yview_scroll(int(-1*(e.delta/120)), "units"))

        # Pied
        frame_bas = tk.Frame(self, relief=tk.RIDGE, bd=1, pady=6)
        frame_bas.pack(fill=tk.X, padx=0)
        tk.Label(frame_bas,
                 text="⚠  Ces estimations sont indicatives. Seul France Travail peut calculer vos droits exacts.\n"
                      f"Valeurs {are.VALEURS_AU} — peuvent évoluer. Vérifiez sur www.francetravail.fr",
                 font=("", 8), fg=TH.DANGER, justify=tk.CENTER).pack()
        TH.Bouton(frame_bas, "Fermer", self.destroy).pack(pady=4)

    def _section(self, titre: str, couleur: str) -> tk.Frame:
        """Crée une section titrée dans le frame scrollable."""
        lbl_titre = tk.Label(self._frame_inner, text=titre,
                              font=("", 10, "bold"), fg=TH.ON_SEMANTIC,
                              bg=couleur, anchor="w", padx=8, pady=4)
        lbl_titre.pack(fill=tk.X, pady=(12, 0))
        frame = tk.Frame(self._frame_inner, relief=tk.GROOVE, bd=1,
                          padx=10, pady=8)
        frame.pack(fill=tk.X)
        return frame

    def _ligne(self, parent, label: str, valeur: str,
               couleur_val=TH.PRIMARY_DARK, gras_val=False, note: str = ""):
        """Ajoute une ligne label / valeur dans une section."""
        row = tk.Frame(parent)
        row.pack(fill=tk.X, pady=2)
        tk.Label(row, text=label, width=32, anchor="w",
                 font=("", 9)).pack(side=tk.LEFT)
        tk.Label(row, text=valeur, anchor="w",
                 font=("", 9, "bold") if gras_val else ("", 9),
                 fg=couleur_val).pack(side=tk.LEFT)
        if note:
            tk.Label(row, text=f"  ({note})", font=("", 8),
                     fg="#888").pack(side=tk.LEFT)

    def _separateur(self, parent):
        tk.Frame(parent, height=1, bg=TH.BORDER).pack(fill=tk.X, pady=4)

    # ── Helpers calcul ───────────────────────────────────────────────────────

    @staticmethod
    def _calc_aj_brute(nht: float, sr: float, annexe: str,
                       params: tuple = None, aj_min: float = None,
                       plafond: float = None) -> tuple:
        """Legacy signature kept for _calculer_stats; values come from are.py."""
        return are.aj_brute(nht, sr, annexe)

    # ── Calcul ───────────────────────────────────────────────────────────────

    def _calculer(self):
        s         = self._stats
        total_h   = s.get("total_heures",  0.0)
        total_sal = s.get("total_salaire", 0.0)
        sjr       = s.get("sjr",           0.0)
        droits    = s.get("droits_ouverts", False)
        nb_jours  = s.get("nb_jours",      365)
        annexe    = self._cfg.get("annexe", "")

        # Déterminer quelle(s) annexe(s) calculer
        annexes_a_calculer = []
        if annexe in ("8", "10"):
            annexes_a_calculer = [annexe]
        elif annexe == "8+10":
            annexes_a_calculer = ["8", "10"]
        else:
            annexes_a_calculer = ["8"]  # défaut

        # ── Section 1 : Éligibilité ──────────────────────────────────────
        f1 = self._section("1 — Éligibilité", TH.TEXT_SECONDARY)
        self._ligne(f1, "Heures travaillées sur la période",
                    f"{total_h:.0f} h",
                    couleur_val=TH.SUCCESS if total_h >= 507 else TH.DANGER, gras_val=True)
        self._ligne(f1, "Seuil minimum requis", "507 heures")
        if 338 <= total_h < 507:
            self._ligne(f1, "⚠ Clause de rattrapage possible",
                        "338-506h + 5 ans d'ancienneté → +6 mois",
                        couleur_val=TH.WARNING)
        self._ligne(f1, "Statut",
                    "✓ Droits ouverts" if droits else "✗ Droits non ouverts — 507h non atteintes",
                    couleur_val=TH.SUCCESS if droits else TH.DANGER, gras_val=True)
        labels_annexe = {"8": "Annexe 8 (Technicien)", "10": "Annexe 10 (Artiste)",
                         "8+10": "Annexes 8 & 10"}
        self._ligne(f1, "Annexe", labels_annexe.get(annexe, "non définie"),
                    couleur_val=TH.PRIMARY_DARK)
        tk.Label(f1,
                 text="Date anniversaire = 365 jours après la fin de votre dernier contrat (FCT).",
                 font=("", 8), fg="#666").pack(anchor="w", pady=(4, 0))

        # ── Section 2 : SJR ─────────────────────────────────────────────
        f2 = self._section("2 — Salaire Journalier de Référence (SJR)", TH.PRIMARY_DARK)
        self._ligne(f2, "Total salaire brut de la période", f"{total_sal:.2f} €")
        self._ligne(f2, "Jours calendaires de la période",  f"{nb_jours} jours")
        self._ligne(f2, "SJR = salaire ÷ jours calendaires",
                    f"{sjr:.2f} €/jour", gras_val=True)
        tk.Label(f2,
                 text="Indicatif. Les franchises utilisent le SJM (salaire ÷ jours travaillés), voir plus bas.",
                 font=("", 8), fg="#555").pack(anchor="w")

        # ── Sections AJR par annexe ──────────────────────────────────────
        # Mémoriser pour le récap
        resultats_annexe = {}
        for ann in annexes_a_calculer:
            params = self.ANNEXE_PARAMS[ann]
            plancher = params[7]
            label_ann = {"8": "Annexe 8 — Technicien", "10": "Annexe 10 — Artiste"}[ann]
            couleur_ann = TH.WARNING if ann == "8" else TH.PURPLE_MED

            f3 = self._section(f"3 — AJR {label_ann}", couleur_ann)

            aj_brute, pa, pb, pc = are.aj_brute(total_h, total_sal, ann)
            sjm_ann = are.sjm(total_sal, total_h, ann)
            taux_csg = self._cfg.get("taux_csg", "plein")
            aj_nette, retraite, csg, crds = are.aj_nette(aj_brute, sjm_ann, taux_csg)
            mensuel_brut = aj_brute * 30
            mensuel_net  = aj_nette * 30

            a1, seuil_sr, a2, b1, seuil_nht, b2, coeff_c, _ = params
            self._ligne(f3, f"AJ minimale (base de calcul)", f"{self.AJ_MIN:.2f} €")
            self._separateur(f3)
            self._ligne(f3,
                f"Partie A  [{a1*100:.0f}% × min(SR,{seuil_sr}€) + {a2*100:.0f}% × excédent] / 5000",
                f"{pa:.4f} €/jour", couleur_val="#555")
            self._ligne(f3,
                f"Partie B  [{b1*100:.0f}% × min(NHT,{seuil_nht}h) + {b2*100:.0f}% × excédent] / 507",
                f"{pb:.4f} €/jour", couleur_val="#555")
            self._ligne(f3,
                f"Partie C  {self.AJ_MIN:.2f} × {coeff_c:.2f}",
                f"{pc:.4f} €/jour", couleur_val="#555")
            self._separateur(f3)

            aj_mode = ""
            if aj_brute >= self.PLAFOND_AJ:
                aj_mode = f"plafonnée à {self.PLAFOND_AJ}€"
            elif aj_brute <= plancher:
                aj_mode = f"plancher {plancher}€ appliqué"
            self._ligne(f3, "AJR brute (A+B+C, entre plancher et plafond)",
                        f"{aj_brute:.2f} €/jour", gras_val=True,
                        couleur_val=couleur_ann, note=aj_mode)
            self._separateur(f3)

            # Déductions AJ nette
            div = are.DIVISEUR_JOURS[ann]
            self._ligne(f3, f"SJM = salaire ÷ (heures ÷ {div})",
                        f"{sjm_ann:.2f} €/jour", couleur_val="#555")
            if aj_brute <= self.AJ_MIN:
                self._ligne(f3, f"Déductions (AJ ≤ {self.AJ_MIN:.2f}€)", "aucune",
                            couleur_val="#555")
            elif aj_brute <= are.SEUIL_CSG:
                self._ligne(f3, "Retraite complémentaire (0,93% du SJM)",
                            f"- {retraite:.2f} €/jour", couleur_val="#888")
                self._ligne(f3, f"CSG/CRDS (AJ ≤ {are.SEUIL_CSG:.0f}€)",
                            "non applicable", couleur_val="#888")
            else:
                libelle_csg = are.LIBELLES_CSG.get(taux_csg, are.LIBELLES_CSG["plein"])
                self._ligne(f3, f"CSG + CRDS 0,5% (× 98,25%)",
                            f"- {csg+crds:.2f} €/jour", couleur_val="#888",
                            note=f"CSG : {libelle_csg}, à régler dans Paramètres")
            self._ligne(f3, "AJR nette estimée",
                        f"{aj_nette:.2f} €/jour", gras_val=True,
                        couleur_val=TH.SUCCESS)
            self._separateur(f3)
            self._ligne(f3, "Mensuel brut estimé (sur 30 j)",
                        f"{mensuel_brut:.0f} €/mois")
            self._ligne(f3, "Mensuel net estimé (sur 30 j)",
                        f"{mensuel_net:.0f} €/mois", gras_val=True,
                        couleur_val=TH.SUCCESS)
            resultats_annexe[ann] = {
                "aj_brute": aj_brute, "aj_nette": aj_nette,
                "mensuel_brut": mensuel_brut, "mensuel_net": mensuel_net,
                "plancher": plancher,
            }

        # Pour le récap, prendre la première annexe calculée
        res = resultats_annexe[annexes_a_calculer[0]]
        aj_brute  = res["aj_brute"]
        aj_nette  = res["aj_nette"]
        mensuel_brut = res["mensuel_brut"]
        mensuel_net  = res["mensuel_net"]

        # ── Section 4 : Durée & Franchise ───────────────────────────────
        f4 = self._section("4 — Durée d'indemnisation & Franchises", TH.PURPLE_MED)

        ann0 = annexes_a_calculer[0]
        nb_jours_contrats = are.jours_travailles(total_h, ann0)
        franchise_cp = are.franchise_cp(total_h, ann0)
        franchise_sal = are.franchise_salaires(total_sal, total_h, ann0)
        franchise_sal_mois = are.franchise_salaires_par_mois(franchise_sal)

        total_attente = self.CARENCE + franchise_cp + franchise_sal
        jours_indemnises = max(0, self.DUREE_JOURS - total_attente)
        total_are_brut = aj_brute * jours_indemnises
        total_are_net  = aj_nette * jours_indemnises

        self._ligne(f4, "Durée des droits",
                    "jusqu'à la date anniversaire (12 mois)")
        self._separateur(f4)
        self._ligne(f4, "Délai d'attente",
                    f"{self.CARENCE} jours")
        self._ligne(f4, "Franchise congés payés  (j_trav × 2,5 / 24, max 30j)",
                    f"{franchise_cp} jours",
                    note=f"≈ {nb_jours_contrats:.0f} jours travaillés (heures ÷ {are.DIVISEUR_JOURS[ann0]})")
        self._ligne(f4, "Franchise salaires  (SR/SMIC × SJM/(3×SMIC j) − 27)",
                    f"{franchise_sal} jours",
                    note=(f"≈ {franchise_sal_mois} j/mois sur 8 mois max"
                          if franchise_sal else "salaires sous le seuil"))
        self._separateur(f4)
        self._ligne(f4, "Total jours non indemnisés",
                    f"{total_attente} jours", gras_val=True,
                    couleur_val=TH.PURPLE_MED)
        self._ligne(f4, "Jours indemnisables (sans travailler)",
                    f"{jours_indemnises} jours (~{jours_indemnises//30} mois)")
        self._separateur(f4)
        self._ligne(f4, "Total ARE brut sur 12 mois",
                    f"{total_are_brut:.0f} €", gras_val=True,
                    note="si vous ne travaillez pas du tout")
        self._ligne(f4, "Total ARE net sur 12 mois",
                    f"{total_are_net:.0f} €", gras_val=True,
                    couleur_val=TH.SUCCESS)

        # ── Section 5 : Congés Spectacle ────────────────────────────────
        f5 = self._section("5 — Congés Spectacle (Audiens / CCS)", TH.SUCCESS)

        conges_estim = total_sal * self.CONGES_PCT

        self._ligne(f5, "Total salaire brut de la période", f"{total_sal:.2f} €")
        self._ligne(f5, "Estimation (≈ 10% du brut, ordre de grandeur)",
                    f"≈ {conges_estim:.2f} €", gras_val=True,
                    couleur_val=TH.SUCCESS)
        tk.Label(f5,
                 text=("Le montant exact dépend des déclarations de chaque employeur à la CCS.\n"
                       "Vérifiez votre solde réel sur : espacepersonnel.audiens.org"),
                 font=("", 8), fg="#555", justify=tk.LEFT, wraplength=580
                 ).pack(anchor="w", pady=(4, 0))

        # ── Section 6 : Récapitulatif ────────────────────────────────────
        f6 = self._section("6 — Récapitulatif", TH.PRIMARY_DARK)

        recap = [
            ("AJR brute",          f"{aj_brute:.2f} €/jour"),
            ("AJR nette",          f"{aj_nette:.2f} €/jour"),
            ("Mensuel brut ARE (30 j)", f"{mensuel_brut:.0f} €/mois"),
            ("Mensuel net ARE (30 j)", f"{mensuel_net:.0f} €/mois"),
            ("Total ARE brut",     f"{total_are_brut:.0f} € sur 12 mois"),
            ("Total ARE net",      f"{total_are_net:.0f} € sur 12 mois"),
            ("Congés Spectacle",   f"≈ {conges_estim:.2f} €"),
            ("Jours non indemnisés", f"{total_attente} jours"),
        ]
        for label, val in recap:
            row = tk.Frame(f6, pady=2)
            row.pack(fill=tk.X)
            tk.Label(row, text=label, width=28, anchor="w",
                     font=("", 10)).pack(side=tk.LEFT)
            tk.Label(row, text=val, font=("", 11, "bold"),
                     fg=TH.PRIMARY_DARK).pack(side=tk.LEFT)

        # Barre visuelle AJR brute vs nette
        tk.Frame(f6, height=1, bg=TH.BORDER).pack(fill=tk.X, pady=6)
        tk.Label(f6, text="AJR journalière estimée :",
                 font=("", 9, "bold")).pack(anchor="w")

        canvas_recap = tk.Canvas(f6, height=50, highlightthickness=0, bg=TH.CARD)
        canvas_recap.pack(fill=tk.X, pady=4)
        canvas_recap.update_idletasks()
        W = canvas_recap.winfo_width() or 560

        max_val  = max(aj_brute, 1)
        w_brut   = int((W - 8) * min(1.0, aj_brute / self.PLAFOND_AJ))
        w_net    = int((W - 8) * min(1.0, aj_nette  / self.PLAFOND_AJ))

        canvas_recap.create_rectangle(4, 6, 4+w_brut, 24,
                                       fill=TH.PRIMARY, outline="")
        canvas_recap.create_text(4+w_brut+4, 15,
                                  text=f"{aj_brute:.2f}€/j brut",
                                  anchor="w", font=("", 8), fill="#555")
        canvas_recap.create_rectangle(4, 28, 4+w_net, 46,
                                       fill=TH.SUCCESS, outline="")
        canvas_recap.create_text(4+w_net+4, 37,
                                  text=f"{aj_nette:.2f}€/j net",
                                  anchor="w", font=("", 8, "bold"),
                                  fill=TH.SUCCESS)


# ---------------------------------------------------------------------------
# Droit d'option : régime général (saisi) vs nouveau droit intermittent (12 mois)
# ---------------------------------------------------------------------------

class DialogueDroitOption(tk.Toplevel):
    """Compare the remaining general unemployment rights (typed in) with the
    intermittent right estimated on the 12-month sliding window."""

    @property
    def COULEUR(self):
        return TH.SUCCESS
    SOURCES = (
        ("France Travail : le droit d'option",
         "https://www.francetravail.fr/spectacle/spectacle--intermittents/spectacle-droit-d-option.html"),
        ("Unédic : annexe 10, art. 26 §2",
         "https://www.unedic.org/la-reglementation/conventions-d-assurance-chomage/"
         "annexe-10-au-reglement-annexe-a-la-convention-du-15-novembre-2024"),
        ("Artcena : fenêtre de 12 mois",
         "https://www.artcena.fr/artcena-juridique/droit-du-travail/assurance-chomage/"
         "principales-regles-dindemnisation-au-titre-des-annexes-viii-et-x-de-la-convention-dassurance-chomage"),
    )

    HYPOTHESES = (
        "Règle : 507 h sur les 12 mois avant la fin du dernier contrat, et soit une AJ "
        "du régime général ≤ 20 €, soit un nouveau montant global au moins 30 % "
        "au-dessus du reliquat.\n\n"
        "Hypothèses (non définies par France Travail) :\n"
        "• reliquat = AJ × jours restants ;\n"
        "• nouveau droit = AJ × 365 jours ;\n"
        "• les heures déjà utilisées pour ouvrir le droit au régime général ne comptent "
        "pas : l'app ne peut pas les repérer, retirez-les de tête ;\n"
        "• heures et salaires des AEM uniquement ; un contrat commencé avant la "
        "fenêtre n'est pas compté.\n\n"
        "Démarche : espace France Travail › Calcul de vos allocations › Demande de "
        "droit d'option. 21 jours pour répondre, choix irrévocable."
    )

    def __init__(self, parent, docs: list, prevs: list, cfg: dict):
        super().__init__(parent)
        self.title("Droit d'option — estimation")
        self.geometry("980x820")
        self.minsize(780, 620)
        self._cfg = cfg
        self._reels = [d for d in docs if d.get("type") == "AEM"]
        self._prevs = [d for d in _prevs_en_docs(prevs) if d.get("type", "AEM") == "AEM"]
        self.var_simuler = tk.BooleanVar(value=False)
        # Empty by default: only what the user typed and saved locally
        self.var_aj_rg = tk.StringVar(value=str(cfg.get("rg_aj", "")))
        self.var_jours_rg = tk.StringVar(value=str(cfg.get("rg_jours", "")))
        self._construire()
        self._calculer()

    # ── Construction ─────────────────────────────────────────────────────────

    def _construire(self):
        hdr = tk.Frame(self, bg=self.COULEUR)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="Droit d'option", bg=self.COULEUR, fg=TH.ON_SEMANTIC,
                 font=("", 13, "bold"), pady=10).pack(side=tk.LEFT, padx=14)
        tk.Label(hdr, text=f"Annexe {self._cfg.get('annexe', '8')} — valeurs {are.VALEURS_AU}",
                 bg=self.COULEUR, fg=TH.ON_SEMANTIC, font=("", 9)).pack(side=tk.RIGHT, padx=14)

        saisie = tk.LabelFrame(self, text="Mon chômage régime général (à saisir)",
                               font=("", 10, "bold"), fg=_accent("sarcelle"), padx=10, pady=6)
        saisie.pack(fill=tk.X, padx=12, pady=(8, 0))
        tk.Label(saisie, text="AJ brute (€/jour) :").grid(row=0, column=0, sticky="w")
        tk.Entry(saisie, textvariable=self.var_aj_rg, width=10).grid(row=0, column=1, sticky="w", padx=4)
        tk.Label(saisie, text="Jours restants :").grid(row=0, column=2, sticky="w", padx=(16, 0))
        tk.Entry(saisie, textvariable=self.var_jours_rg, width=10).grid(row=0, column=3, sticky="w", padx=4)
        TH.Bouton(saisie, "Calculer", self._enregistrer_et_calculer,
                  variante="principal").grid(row=0, column=4, padx=(16, 0))
        tk.Label(saisie, text="Recopiez-les depuis votre espace France Travail. "
                              "Ils restent sur ce PC.",
                 font=("", 8), fg=TH.TEXT_MUTED).grid(row=1, column=0, columnspan=5, sticky="w")

        barre = tk.Frame(self, pady=4)
        barre.pack(fill=tk.X, padx=12)
        tk.Checkbutton(barre, text="Simuler avec mes contrats prévisionnels",
                       variable=self.var_simuler,
                       command=self._calculer).pack(side=tk.LEFT)

        self._frame_blocs = tk.Frame(self)
        self._frame_blocs.pack(fill=tk.X, padx=12)
        self._frame_blocs.grid_columnconfigure(0, weight=1)
        self._frame_blocs.grid_columnconfigure(1, weight=1)

        frame_liste = tk.Frame(self)
        frame_liste.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)
        colonnes = ("debut", "fin", "employeur", "heures", "brut", "sortie", "statut")
        titres = ("Début", "Fin", "Employeur", "Heures", "Brut €", "Sort le", "Statut")
        largeurs = (85, 85, 220, 60, 80, 85, 160)
        self._tree = ttk.Treeview(frame_liste, columns=colonnes, show="headings", height=8)
        for col, titre, larg in zip(colonnes, titres, largeurs):
            self._tree.heading(col, text=titre)
            self._tree.column(col, width=larg, anchor="w" if col == "employeur" else "center")
        scroll = ttk.Scrollbar(frame_liste, orient=tk.VERTICAL, command=self._tree.yview)
        self._tree.configure(yscrollcommand=scroll.set)
        self._tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self._tree.tag_configure("sorti", foreground=TH.TEXT_MUTED)
        self._tree.tag_configure("prochain", foreground=_accent("orange"))
        self._tree.tag_configure("previsionnel", foreground=_accent("violet"))

        pied = tk.Frame(self, relief=tk.RIDGE, bd=1, pady=6)
        pied.pack(fill=tk.X)
        tk.Label(pied, text="⚠  CE SONT DES ESTIMATIONS : seul France Travail décide.",
                 font=("", 9, "bold"), fg=_accent("rouge")).pack()
        liens = tk.Frame(pied)
        liens.pack()
        infos = tk.Label(liens, text="ℹ Hypothèses et démarche", font=("", 8, "underline"),
                         fg=_accent("bleu"), cursor="hand2")
        infos.pack(side=tk.LEFT, padx=6)
        infos.bind("<Button-1>", lambda _e: messagebox.showinfo(
            "Droit d'option : hypothèses et démarche", self.HYPOTHESES, parent=self))
        tk.Label(liens, text="  Sources :", font=("", 8, "bold")).pack(side=tk.LEFT)
        for texte, url in self.SOURCES:
            lien = tk.Label(liens, text=texte, font=("", 8, "underline"), fg=_accent("bleu"),
                            cursor="hand2")
            lien.pack(side=tk.LEFT, padx=6)
            lien.bind("<Button-1>", lambda _e, u=url: self._ouvrir_lien(u))
        TH.Bouton(pied, "Fermer", self.destroy).pack(pady=4)

    @staticmethod
    def _ouvrir_lien(url: str):
        import webbrowser
        webbrowser.open(url)

    def _bloc(self, colonne: int, titre: str) -> tk.Frame:
        cadre = tk.LabelFrame(self._frame_blocs, text=titre, font=("", 10, "bold"),
                              fg=_accent("sarcelle"), padx=10, pady=6)
        cadre.grid(row=0, column=colonne, sticky="nsew", padx=4, pady=4)
        return cadre

    @staticmethod
    def _euros(v: float) -> str:
        return f"{v:,.0f} €".replace(",", " ")

    # ── Saisie ──────────────────────────────────────────────────────────────

    @staticmethod
    def _nombre(texte: str):
        try:
            return float(texte.replace(",", ".").replace("€", "").strip())
        except ValueError:
            return None

    def _enregistrer_et_calculer(self):
        from config import sauvegarder_config
        aj, jours = self._nombre(self.var_aj_rg.get()), self._nombre(self.var_jours_rg.get())
        if (self.var_aj_rg.get().strip() and aj is None) or \
                (self.var_jours_rg.get().strip() and jours is None):
            messagebox.showwarning("Saisie invalide",
                                   "Entrez des nombres (ex : 42,50 et 180).", parent=self)
            return
        self._cfg["rg_aj"] = self.var_aj_rg.get().strip()
        self._cfg["rg_jours"] = self.var_jours_rg.get().strip()
        try:
            sauvegarder_config(self._cfg)
        except OSError:
            pass
        self._calculer()

    # ── Calcul ──────────────────────────────────────────────────────────────

    def _calculer(self):
        for w in self._frame_blocs.winfo_children():
            w.destroy()
        aujourd_hui = _date_today.today()
        annexe_cfg = self._cfg.get("annexe", "8")
        taux_csg = self._cfg.get("taux_csg", "plein")
        contrats = self._reels + (self._prevs if self.var_simuler.get() else [])
        fenetre = are.fenetre_reference(contrats)
        brute = 0.0
        if fenetre["heures"] > 0:
            brute = are.meilleure_aj(fenetre["heures"], fenetre["salaire"], annexe_cfg, taux_csg)[0]
        self._bloc_intermittent(fenetre, annexe_cfg, taux_csg, aujourd_hui)
        self._bloc_option(fenetre, brute, annexe_cfg)
        self._remplir_liste(fenetre, aujourd_hui)

    VERT = property(lambda self: TH.SUCCESS)
    ROUGE = property(lambda self: TH.DANGER)
    ORANGE = property(lambda self: TH.WARNING)
    GRIS = property(lambda self: TH.TEXT_MUTED)

    def _canvas(self, cadre, largeur: int, hauteur: int) -> tk.Canvas:
        c = tk.Canvas(cadre, width=largeur, height=hauteur, highlightthickness=0,
                      bg=cadre.cget("bg"))
        c.pack(anchor="w", pady=(4, 0))
        return c

    def _jauge_heures(self, cadre, heures: float):
        """Progress bar towards 507 h."""
        larg, h = 400, 18
        c = self._canvas(cadre, larg, h + 16)
        pct = min(1.0, heures / are.SEUIL_HEURES)
        couleur = self.VERT if pct >= 1 else self.ORANGE
        c.create_rectangle(0, 0, larg, h, fill=TH.TRACK, outline="")
        c.create_rectangle(0, 0, int(larg * pct), h, fill=couleur, outline="")
        c.create_text(larg / 2, h / 2, font=("", 9, "bold"),
                      fill=TH.ON_SEMANTIC if pct >= 0.55 else TH.TEXT_PRIMARY,
                      text=f"{heures:.0f} h / {are.SEUIL_HEURES} h")
        manque = are.SEUIL_HEURES - heures
        c.create_text(0, h + 8, anchor="w", font=("", 8, "bold"),
                      fill=_accent("vert" if manque <= 0 else "orange"),
                      text="✓ 507 h atteintes" if manque <= 0 else f"Il manque {manque:.0f} h")

    def _bloc_intermittent(self, fenetre, annexe_cfg, taux_csg, aujourd_hui):
        cadre = self._bloc(0, "① Nouveau droit intermittent")
        if not fenetre["fin"]:
            tk.Label(cadre, text="Aucun AEM à analyser.", fg=_accent("rouge")).pack()
            return
        heures = fenetre["heures"]
        tk.Label(cadre, text=f"Fenêtre : {fenetre['debut']:%d/%m/%Y} → {fenetre['fin']:%d/%m/%Y}",
                 font=("", 9)).pack(anchor="w")
        self._jauge_heures(cadre, heures)
        if heures > 0:
            brute, nette, _ = are.meilleure_aj(heures, fenetre["salaire"], annexe_cfg, taux_csg)
            tuiles = tk.Frame(cadre)
            tuiles.pack(fill=tk.X, pady=(6, 0))
            for col, (valeur, libelle) in enumerate((
                    (f"{brute:.2f} €", "AJ brute / jour"),
                    (f"{nette:.2f} €", "AJ nette / jour"),
                    (self._euros(brute * are.OPTION_JOURS_INTERMITTENT), "sur 12 mois (brut)"))):
                tuile = tk.Frame(tuiles, relief=tk.GROOVE, bd=1, padx=4, pady=3)
                tuile.grid(row=0, column=col, sticky="nsew", padx=2)
                tuiles.grid_columnconfigure(col, weight=1)
                tk.Label(tuile, text=valeur, font=("", 11, "bold"), fg=_accent("sarcelle")).pack()
                tk.Label(tuile, text=libelle, font=("", 8), fg=TH.TEXT_MUTED).pack()
        sortie, h_sortie = are.prochaine_sortie(fenetre["retenus"], aujourd_hui)
        if sortie:
            tk.Label(cadre, text=f"⏱  {h_sortie:.0f} h sortent de la fenêtre le {sortie:%d/%m/%Y}",
                     font=("", 9, "bold"), fg=_accent("orange")).pack(anchor="w", pady=(6, 0))
        if self.var_simuler.get():
            tk.Label(cadre, text="⏳ Prévisionnels inclus", font=("", 8),
                     fg=_accent("violet")).pack(anchor="w", pady=(2, 0))

    def _bloc_option(self, fenetre: dict, aj_inter: float, annexe_cfg: str):
        cadre = self._bloc(1, "② Droit d'option")
        aj_rg = self._nombre(self.var_aj_rg.get()) or 0.0
        jours_rg = self._nombre(self.var_jours_rg.get()) or 0.0
        if aj_rg <= 0:
            tk.Label(cadre, text="Saisissez l'AJ et les jours restants de votre\n"
                                 "chômage régime général, puis « Calculer ».",
                     fg=TH.TEXT_MUTED, justify=tk.LEFT).pack(anchor="w")
            return
        r = are.droit_option(fenetre["heures"], aj_rg, jours_rg, aj_inter)
        couleur = self.VERT if r["possible"] else self.ROUGE
        tk.Label(cadre, text=("✓  OPTION POSSIBLE" if r["possible"] else "✗  PAS ENCORE POSSIBLE"),
                 bg=couleur, fg=TH.ON_SEMANTIC, font=("", 12, "bold"), pady=6).pack(fill=tk.X)
        self._regle(cadre, r)
        self._schema(cadre, r)
        if not r["possible"]:
            self._pistes(cadre, r, aj_rg, jours_rg, fenetre, annexe_cfg)
        tk.Label(cadre, text="Estimation", font=("", 8, "italic"),
                 fg=TH.TEXT_MUTED).pack(anchor="e")

    def _regle(self, cadre, r: dict):
        """Rule as a diagram: [507 h] AND ([AJ <= 20 EUR] OR [+30 %])."""
        c = self._canvas(cadre, 400, 44)

        def pastille(x, ok, texte):
            couleur = self.VERT if ok else self.ROUGE
            c.create_rectangle(x, 4, x + 108, 40, fill=couleur, outline="")
            c.create_text(x + 54, 22, text=("✓ " if ok else "✗ ") + texte,
                          fill=TH.ON_SEMANTIC, font=("", 9, "bold"))

        pastille(0, r["heures_ok"], "507 h")
        c.create_text(126, 22, text="ET", font=("", 9, "bold"), fill=TH.TEXT_PRIMARY)
        pastille(144, r["aj_ok"], f"AJ RG ≤ {are.OPTION_AJ_MAX:.0f} €")
        c.create_text(270, 22, text="OU", font=("", 9, "bold"), fill=TH.TEXT_PRIMARY)
        pastille(290, r["montant_ok"], "+30 %")

    def _pistes(self, cadre, r: dict, aj_rg: float, jours_rg: float,
                fenetre: dict, annexe_cfg: str):
        """Ways to open the option, as cards (estimates)."""
        cartes = []
        if not r["heures_ok"]:
            cartes.append(("🕐", f"+{are.SEUIL_HEURES - fenetre['heures']:.0f} h",
                           "à travailler (obligatoire)"))
        if not r["montant_ok"]:
            jours = are.jours_general_a_consommer(aj_rg, jours_rg, r["global_intermittent"])
            if jours >= jours_rg:
                cartes.append(("📅", "tout", "le reliquat à consommer"))
            else:
                cartes.append(("📅", f"{jours} j", f"de régime général\nà consommer (reste {jours_rg - jours:.0f})"))
            if fenetre["heures"] > 0:
                brut = are.brut_manquant_option(fenetre["heures"], fenetre["salaire"],
                                                annexe_cfg, r["seuil_montant"])
                cartes.append(("💶", "plafond" if brut is None else f"+{self._euros(brut)}",
                               "de brut intermittent\n(à heures égales)"))
        if not cartes:
            return
        tk.Label(cadre, text="Pour y arriver :", font=("", 9, "bold")).pack(anchor="w", pady=(6, 0))
        ligne = tk.Frame(cadre)
        ligne.pack(fill=tk.X)
        for col, (icone, valeur, libelle) in enumerate(cartes):
            if col:
                tk.Label(ligne, text="et" if cartes[col - 1][0] == "🕐" else "ou",
                         font=("", 8, "bold")).grid(row=0, column=2 * col - 1, padx=2)
            carte = tk.Frame(ligne, relief=tk.GROOVE, bd=1, padx=4, pady=3)
            carte.grid(row=0, column=2 * col, sticky="nsew")
            ligne.grid_columnconfigure(2 * col, weight=1)
            tk.Label(carte, text=f"{icone} {valeur}", font=("", 11, "bold"),
                     fg=_accent("orange")).pack()
            tk.Label(carte, text=libelle, font=("", 8), fg=TH.TEXT_MUTED,
                     justify=tk.CENTER).pack()

    def _schema(self, cadre, r: dict):
        """Three bars: remaining general rights, +30 % threshold, new intermittent right."""
        barres = [
            ("Reliquat régime général", r["global_general"], self.GRIS),
            ("Seuil à dépasser (+30 %)", r["seuil_montant"], self.ROUGE),
            ("Droit intermittent", r["global_intermittent"],
             self.VERT if r["montant_ok"] else self.ORANGE),
        ]
        maxi = max(v for _, v, _ in barres) or 1
        larg, h = 420, 16
        x_texte, x_montant = 150, larg - 4
        x0, utile = x_texte + 6, larg - x_texte - 6 - 72
        hauteur = len(barres) * (h + 6) + 4
        c = self._canvas(cadre, larg, hauteur)
        for i, (libelle, valeur, couleur) in enumerate(barres):
            y = 2 + i * (h + 6)
            c.create_text(x_texte, y + h / 2, text=libelle, anchor="e", font=("", 8),
                          fill=TH.TEXT_PRIMARY)
            c.create_rectangle(x0, y, x0 + max(2, int(utile * valeur / maxi)), y + h,
                               fill=couleur, outline="")
            c.create_text(x_montant, y + h / 2, text=self._euros(valeur), anchor="e",
                          font=("", 9, "bold"), fill=TH.TEXT_PRIMARY)
        x_seuil = x0 + int(utile * r["seuil_montant"] / maxi)
        c.create_line(x_seuil, 0, x_seuil, hauteur, fill=self.ROUGE, dash=(3, 2), width=2)

    def _remplir_liste(self, fenetre: dict, aujourd_hui):
        self._tree.delete(*self._tree.get_children())
        retenus = {id(c) for c in fenetre.get("retenus", [])}
        prochaine, _ = are.prochaine_sortie(fenetre.get("retenus", []), aujourd_hui)
        prevs_ids = {id(p) for p in self._prevs}
        lignes = sorted(self._reels + self._prevs, key=lambda c: c.get("date_debut", ""),
                        reverse=True)
        for c in lignes:
            sortie = are.date_sortie_fenetre(c.get("date_debut"))
            if id(c) in prevs_ids:
                statut, tag = ("⏳ Prévisionnel (compté)" if id(c) in retenus
                               else "⏳ Prévisionnel"), "previsionnel"
            elif id(c) in retenus:
                statut, tag = "✓ Compté", ""
                if sortie and sortie == prochaine:
                    statut, tag = "⚠ Sort bientôt", "prochain"
            else:
                statut, tag = "✗ Hors fenêtre", "sorti"
            self._tree.insert("", tk.END, tags=(tag,) if tag else (), values=(
                c.get("date_debut", ""), c.get("date_fin", ""), c.get("employeur", ""),
                c.get("heures", ""), c.get("salaire", ""),
                f"{sortie:%d/%m/%Y}" if sortie else "", statut))
