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
        # ── Barre du haut : dossier + période ──────────────────────────────
        frame_top = tk.LabelFrame(self, text="Source & Période", padx=8, pady=6)
        frame_top.pack(fill=tk.X, padx=10, pady=(8, 4))

        # Dossier
        row1 = tk.Frame(frame_top)
        row1.pack(fill=tk.X, pady=2)
        tk.Label(row1, text="Dossier :", width=10, anchor="w").pack(side=tk.LEFT)
        self.var_dossier = tk.StringVar()
        tk.Entry(row1, textvariable=self.var_dossier, width=55).pack(
            side=tk.LEFT, padx=4, fill=tk.X, expand=True)
        tk.Button(row1, text="Parcourir...",
                  command=self._choisir_dossier).pack(side=tk.LEFT, padx=2)
        tk.Button(row1, text="Actualiser",
                  command=self._actualiser,
                  bg="#1976D2", fg="white").pack(side=tk.LEFT, padx=2)

        # Date anniversaire (ligne 2)
        row2 = tk.Frame(frame_top)
        row2.pack(fill=tk.X, pady=2)
        tk.Label(row2, text="Date anniv. :", width=10, anchor="w").pack(side=tk.LEFT)
        cfg_init = self._cfg_getter()
        self.var_date_ann_suivi = tk.StringVar(value=cfg_init.get("date_anniversaire", ""))
        entry_ann = tk.Entry(row2, textvariable=self.var_date_ann_suivi, width=8)
        entry_ann.pack(side=tk.LEFT, padx=4)
        tk.Label(row2, text="(JJ/MM)", fg="#888", font=("", 8)).pack(side=tk.LEFT)
        tk.Button(row2, text="Appliquer date",
                  command=self._appliquer_date_ann,
                  bg="#4CAF50", fg="white", padx=6).pack(side=tk.LEFT, padx=8)
        tk.Label(row2, text="→ la période commence le lendemain de cette date",
                 fg="#888", font=("", 8)).pack(side=tk.LEFT)

        # Période manuelle (ligne 3)
        row3 = tk.Frame(frame_top)
        row3.pack(fill=tk.X, pady=2)
        tk.Label(row3, text="Période :", width=10, anchor="w").pack(side=tk.LEFT)
        today     = _date_today.today()
        an_pass   = today.replace(year=today.year - 1)
        self.var_date_debut = tk.StringVar(value=str(an_pass))
        self.var_date_fin   = tk.StringVar(value=str(today))
        tk.Label(row3, text="du").pack(side=tk.LEFT)
        tk.Entry(row3, textvariable=self.var_date_debut, width=12).pack(side=tk.LEFT, padx=4)
        tk.Label(row3, text="au").pack(side=tk.LEFT)
        tk.Entry(row3, textvariable=self.var_date_fin, width=12).pack(side=tk.LEFT, padx=4)
        tk.Button(row3, text="Appliquer",
                  command=self._recalculer,
                  bg="#F57C00", fg="white").pack(side=tk.LEFT, padx=6)
        tk.Label(row3, text="(format YYYY-MM-DD)", fg="#888", font=("", 8)).pack(side=tk.LEFT)

        # ── Bandeau annexe ────────────────────────────────────────────────
        self._lbl_annexe = tk.Label(self, text="", font=("", 9, "bold"),
                                     fg="white", pady=3, anchor="center")
        self._lbl_annexe.pack(fill=tk.X, padx=10, pady=(0, 2))
        self._maj_lbl_annexe()

        # ── Bandeau date anniversaire ──────────────────────────────────────
        self._lbl_anniversaire = tk.Label(self, text="", font=("", 9),
                                           fg="white", pady=3, anchor="center",
                                           cursor="hand2")
        self._lbl_anniversaire.pack(fill=tk.X, padx=10, pady=(0, 4))
        self._maj_lbl_anniversaire()

        # ── Zone tableau de bord (2 cartes côte à côte) ───────────────────
        frame_dash = tk.Frame(self)
        frame_dash.pack(fill=tk.X, padx=10, pady=4)

        # Carte gauche : progression + prévisionnel
        self._carte_507 = tk.LabelFrame(frame_dash, text="Progression & Prévisionnel",
                                         padx=10, pady=8, width=310)
        self._carte_507.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        self._carte_507.pack_propagate(False)

        self._canvas_barre = tk.Canvas(self._carte_507, height=118,
                                        bg="white", highlightthickness=0)
        self._canvas_barre.pack(fill=tk.X, pady=(4, 2))

        self.lbl_statut = tk.Label(self._carte_507, text="—",
                                    font=("", 10, "bold"), wraplength=280)
        self.lbl_statut.pack(pady=1)

        self.lbl_progression = tk.Label(self._carte_507, text="",
                                         font=("", 9), fg="#555", wraplength=280)
        self.lbl_progression.pack(pady=0)

        self.lbl_employeurs = tk.Label(self._carte_507, text="",
                                        font=("", 9), fg="#555", wraplength=280)
        self.lbl_employeurs.pack(pady=1)

        self.lbl_alerte_salaire = tk.Label(self._carte_507, text="",
                                            font=("", 9, "bold"), fg="#C62828",
                                            wraplength=280, justify="left")
        self.lbl_alerte_salaire.pack(pady=(2, 0))

        # Bouton + Prévisionnel
        tk.Button(self._carte_507, text="+ Ajouter un contrat prévisionnel",
                  command=self._ajouter_previsionnel,
                  bg="#7B1FA2", fg="white", pady=3).pack(pady=(4, 2))

        # Carte droite : KPI tiles (2-column grid)
        self._carte_chiffres = tk.LabelFrame(frame_dash, text="  Indicateurs  ",
                                              padx=8, pady=6, width=300)
        self._carte_chiffres.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(5, 0))
        self._carte_chiffres.pack_propagate(False)

        self._labels_chiffres = {}

        # KPI definition: key, label, color, col, row
        kpi_defs = [
            ("heures",    "Heures travaillées", TH.PRIMARY_DARK,  0, 0),
            ("manquantes","Heures manquantes",  TH.DANGER,         1, 0),
            ("salaire",   "Salaire brut",       TH.SUCCESS,        0, 1),
            ("sjr",       "SJR estimé",         TH.PURPLE,         1, 1),
            ("aj",        "Allocation /jour (brut estimé)", TH.WARNING, 0, 2),
            ("mois",      "Allocation mois sur 30 j (estimée)", TH.SUCCESS, 1, 2),
        ]

        for key, titre, color, col, tile_row in kpi_defs:
            tile = tk.Frame(self._carte_chiffres,
                            relief=tk.GROOVE, bd=1,
                            padx=8, pady=6)
            tile.grid(row=tile_row, column=col,
                      padx=4, pady=4, sticky="nsew")
            self._carte_chiffres.grid_columnconfigure(col, weight=1)

            lbl_val = tk.Label(tile, text="—",
                               font=TH.FONT_KPI_VALUE, fg=color, anchor="center")
            lbl_val.pack(fill=tk.X)

            tk.Label(tile, text=titre,
                     font=TH.FONT_KPI_LABEL,
                     fg=TH.TEXT_MUTED, anchor="center").pack(fill=tk.X)

            self._labels_chiffres[key] = lbl_val

        # ── Barre du bas : bouton export ───────────────────────────────────
        frame_bas = tk.Frame(self, pady=6)
        frame_bas.pack(fill=tk.X, padx=10)

        tk.Button(frame_bas, text="Exporter PDF bilan",
                  command=self._exporter_pdf,
                  bg="#1976D2", fg="white",
                  font=("", 9, "bold"), padx=12, pady=5).pack(side=tk.LEFT, padx=4)

        tk.Button(frame_bas, text="Calculer ARE & Congés Spectacle",
                  command=self._ouvrir_calcul_are,
                  bg="#E65100", fg="white",
                  font=("", 9, "bold"), padx=12, pady=5).pack(side=tk.LEFT, padx=4)

        tk.Button(frame_bas, text="Droit d'option",
                  command=self._ouvrir_droit_option,
                  bg="#00695C", fg="white",
                  font=("", 9, "bold"), padx=12, pady=5).pack(side=tk.LEFT, padx=4)

        self.lbl_bas = tk.Label(frame_bas, text="",
                                 font=("", 9), fg="#555")
        self.lbl_bas.pack(side=tk.LEFT, padx=10)

        tk.Label(frame_bas,
                 text="⚠  SJR et allocation sont des estimations — seul France Travail calcule vos droits exacts.",
                 font=("", 8), fg="#B71C1C", wraplength=460, justify=tk.LEFT).pack(
            side=tk.RIGHT, padx=4)

    # ---- Logique ------------------------------------------------------------

    def _maj_lbl_annexe(self):
        """Met à jour le bandeau d'annexe selon la config."""
        cfg = self._cfg_getter()
        annexe = cfg.get("annexe", "")
        infos = {
            "8":    ("Annexe 8 — Technicien du spectacle", "#1565C0"),
            "10":   ("Annexe 10 — Artiste du spectacle",   "#6A1B9A"),
            "8+10": ("Annexes 8 & 10 — Technicien + Artiste", "#2E7D32"),
        }
        if annexe in infos:
            texte, couleur = infos[annexe]
            self._lbl_annexe.config(text=texte, bg=couleur)
        else:
            self._lbl_annexe.config(
                text="Annexe non définie — allez dans Outils → Paramètres",
                bg="#B71C1C")

    def _maj_lbl_anniversaire(self, heures: float = -1):
        """Calcule et affiche le compte à rebours avant la date anniversaire.
        La couleur reflète l'état des heures : rouge <507h, bleu ≥507h, vert ≥720h.
        heures=-1 signifie 'inconnu' (init avant le premier calcul).
        """
        from datetime import date as _d
        cfg = self._cfg_getter()
        date_ann_str = cfg.get("date_anniversaire", "").strip()  # format JJ/MM
        if not date_ann_str:
            self._lbl_anniversaire.config(
                text="Date anniversaire non définie — configurez-la dans Paramètres",
                bg="#757575")
            return

        # Couleur selon état des heures
        if heures < 0:
            heures = getattr(self, "_stats", {}).get("total_heures", -1)
        if heures >= 720:
            couleur_h = "#2E7D32"   # vert
        elif heures >= 507:
            couleur_h = "#1565C0"   # bleu
        else:
            couleur_h = "#B71C1C"   # rouge

        try:
            jour, mois = int(date_ann_str[:2]), int(date_ann_str[3:5])
            today = _d.today()
            ann = _d(today.year, mois, jour)
            if ann <= today:   # <= car le lendemain de la date anniv démarre la période
                ann = _d(today.year + 1, mois, jour)
            jours_restants = (ann - today).days

            if jours_restants == 0:
                txt = "⚠  Date anniversaire AUJOURD'HUI — Contactez France Travail maintenant !"
            elif jours_restants <= 7:
                txt = f"⚠  Date anniversaire dans {jours_restants} jour(s) — {ann.strftime('%d/%m/%Y')} — Urgence !"
            elif jours_restants <= 30:
                txt = f"⚠  Date anniversaire dans {jours_restants} jours — {ann.strftime('%d/%m/%Y')} — Vérifiez vos droits"
            elif jours_restants <= 60:
                txt = f"Date anniversaire dans {jours_restants} jours — {ann.strftime('%d/%m/%Y')}"
            else:
                txt = f"Date anniversaire : {ann.strftime('%d/%m/%Y')}  ({jours_restants} jours)"

            self._lbl_anniversaire.config(text=txt, bg=couleur_h)
        except Exception:
            self._lbl_anniversaire.config(
                text="Date anniversaire invalide (format attendu : JJ/MM)",
                bg="#757575")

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

    def _afficher_barre(self):
        """
        Dessine 3 barres superposées réel+prévisionnel :
        - Heures (échelle 720h, seuil 507h)
        - Salaire (échelle 14 400€)
        Prévisionnel en fond semi-opaque, réel en plein par-dessus.
        """
        c = self._canvas_barre
        c.update_idletasks()
        W = c.winfo_width() or 280
        c.delete("all")

        s      = self._stats
        sp     = self._stats_prev   # stats réel + prévisionnel cumulé

        heures  = s.get("total_heures",  0)
        salaire = s.get("total_salaire", 0)
        droits  = s.get("droits_ouverts", False)
        h_prev  = sp.get("total_heures",  heures)
        s_prev  = sp.get("total_salaire", salaire)

        BW = W - 8   # largeur utile de la barre

        def _barre_duo(y0, y1, pct_reel, pct_prev,
                       couleur_reel, couleur_prev,
                       pct_seuil, label, label_seuil, label_max, val_txt):
            """Barre avec fond prévisionnel + remplissage réel par-dessus."""
            # Fond gris
            c.create_rectangle(4, y0, W-4, y1, fill="#E0E0E0", outline="")
            # Barre prévisionnel (couleur claire)
            fw_p = max(0, int(BW * min(1.0, pct_prev)))
            if fw_p:
                c.create_rectangle(4, y0, 4+fw_p, y1, fill=couleur_prev, outline="")
            # Barre réel (couleur pleine)
            fw_r = max(0, int(BW * min(1.0, pct_reel)))
            if fw_r:
                c.create_rectangle(4, y0, 4+fw_r, y1, fill=couleur_reel, outline="")
            # Marqueur seuil (rouge pointillé)
            if pct_seuil > 0:
                x_s = 4 + int(BW * pct_seuil)
                c.create_line(x_s, y0-2, x_s, y1+2, fill="#D32F2F", width=1, dash=(3, 2))
                c.create_text(x_s, y1+3, text=label_seuil, anchor="n",
                              font=("", 6), fill="#D32F2F")
            # Marqueur max (orange)
            c.create_line(W-4, y0-2, W-4, y1+2, fill="#E65100", width=2)
            c.create_text(W-4, y1+3, text=label_max, anchor="n",
                          font=("", 6), fill="#E65100")
            # Label gauche
            c.create_text(6, y0-5, text=label, anchor="sw",
                          font=("", 7, "bold"), fill="#444")
            # Valeur au centre
            txt_col = "white" if fw_r > BW//2 else ("#333" if fw_p < BW//2 else "#333")
            c.create_text(W//2, (y0+y1)//2, text=val_txt,
                          font=("", 8, "bold"), fill=txt_col)

        # ── Barre 1 : Heures (échelle 720h) ───────────────────────────────
        _barre_duo(
            y0=10, y1=32,
            pct_reel=s.get("pct_720", 0),
            pct_prev=min(1.0, h_prev / 720),
            couleur_reel="#1565C0" if not droits else "#2E7D32",
            couleur_prev="#90CAF9" if not droits else "#A5D6A7",
            pct_seuil=507/720,
            label="Heures  (réel / prévi)",
            label_seuil="507h",
            label_max="720h",
            val_txt=f"Réel {heures:.0f}h  |  Prévi {h_prev:.0f}h",
        )

        # ── Barre 2 : Salaire (échelle 14 400€) ───────────────────────────
        _barre_duo(
            y0=50, y1=72,
            pct_reel=s.get("pct_salaire", 0),
            pct_prev=min(1.0, s_prev / SEUIL_SALAIRE_RENTABLE),
            couleur_reel="#4A148C",
            couleur_prev="#CE93D8",
            pct_seuil=0,
            label="Salaire brut  (réel / prévi)",
            label_seuil="",
            label_max="14 400€",
            val_txt=f"Réel {salaire:.0f}€  |  Prévi {s_prev:.0f}€",
        )

        # ── Légende ───────────────────────────────────────────────────────
        c.create_rectangle(4, 88, 16, 98, fill="#1565C0", outline="")
        c.create_text(20, 93, text="Réel", anchor="w", font=("", 7), fill="#333")
        c.create_rectangle(60, 88, 72, 98, fill="#90CAF9", outline="")
        c.create_text(76, 93, text="Prévisionnel", anchor="w", font=("", 7), fill="#333")
        c.create_line(120, 93, 130, 93, fill="#D32F2F", width=1, dash=(3, 2))
        c.create_text(133, 93, text="Seuil 507h", anchor="w", font=("", 7), fill="#D32F2F")
        c.create_line(195, 88, 195, 98, fill="#E65100", width=2)
        c.create_text(199, 93, text="Cible max", anchor="w", font=("", 7), fill="#E65100")

        # Statut + indicateur de progression détaillé
        if droits:
            surplus = heures - 507
            self.lbl_statut.config(text="✓ Droits ouverts (≥ 507h)", fg="#2E7D32")
            if heures >= 720:
                prog_txt = f"+{heures-507:.0f}h au-delà du seuil · Cible 720h atteinte ✓"
                prog_col = "#2E7D32"
            else:
                manq_720 = 720 - heures
                prog_txt = f"+{surplus:.0f}h au-delà de 507h · Il manque {manq_720:.0f}h pour 720h"
                prog_col = "#1565C0"
        else:
            manq = s.get("manquantes", 0)
            self.lbl_statut.config(
                text=f"✗ Il manque {manq:.0f}h pour ouvrir les droits (min 507h)",
                fg="#C62828")
            if 338 <= heures < 507:
                prog_txt = "Clause de rattrapage possible si ≥ 5 ans d'ancienneté"
                prog_col = "#E65100"
            else:
                prog_txt = f"{heures:.0f}h / 507h — {507-heures:.0f}h restantes"
                prog_col = "#C62828"
        self.lbl_progression.config(text=prog_txt, fg=prog_col)
        self._maj_lbl_anniversaire(heures=heures)

        emps = s.get("employeurs", [])
        self.lbl_employeurs.config(
            text=(f"{len(emps)} employeur(s) : {', '.join(emps)}" if emps
                  else "Aucun employeur trouvé sur la période")
        )

        # Alerte seuil de rentabilité (14 400 € brut réel + prévisionnel)
        if s_prev > SEUIL_SALAIRE_RENTABLE:
            depassement = s_prev - SEUIL_SALAIRE_RENTABLE
            self.lbl_alerte_salaire.config(
                text=f"⚠ Vous dépassez 14 400 € brut sur la période "
                     f"(+{depassement:.0f} €, réel + prévisionnel) : au-delà de ce "
                     "montant, il est conseillé de ne plus déclarer en intermittent.")
        else:
            self.lbl_alerte_salaire.config(text="")

    def _afficher_chiffres(self):
        s  = self._stats
        sp = self._stats_prev or s
        h_reel = s.get("total_heures", 0)
        h_prev = sp.get("total_heures", h_reel)
        sal_reel = s.get("total_salaire", 0)
        sal_prev = sp.get("total_salaire", sal_reel)
        manquantes = s.get("manquantes", 0)
        manq_prev  = sp.get("manquantes", manquantes)
        # Full month without any worked day: daily allowance x 30
        mois_reel = s.get("aj_nette_estime", 0) * 30
        mois_prev = sp.get("aj_nette_estime", s.get("aj_nette_estime", 0)) * 30
        mois_brut_reel = s.get("aj_estime", 0) * 30
        mois_brut_prev = sp.get("aj_estime", s.get("aj_estime", 0)) * 30

        def _avec_prev(reel_txt: str, reel_val, prev_val, prev_txt: str) -> str:
            """Append forecast value (⏳) when it differs from actual."""
            if abs(float(prev_val) - float(reel_val)) < 0.01:
                return reel_txt
            return f"{reel_txt}  ⏳ {prev_txt}"

        mises_a_jour = {
            "heures":     _avec_prev(f"{h_reel:.1f} h", h_reel, h_prev,
                                     f"{h_prev:.1f} h"),
            "manquantes": _avec_prev(
                f"{manquantes:.0f} h" if manquantes > 0 else "0 h  ✓",
                manquantes, manq_prev,
                f"{manq_prev:.0f} h" if manq_prev > 0 else "0 h ✓"),
            "salaire":    _avec_prev(f"{sal_reel:.0f} €", sal_reel, sal_prev,
                                     f"{sal_prev:.0f} €"),
            "sjr":        _avec_prev(f"{s.get('sjr', 0):.2f} €/j",
                                     s.get("sjr", 0), sp.get("sjr", s.get("sjr", 0)),
                                     f"{sp.get('sjr', 0):.2f}"),
            "aj":         _avec_prev(f"~{s.get('aj_estime', 0):.2f} €/j brut",
                                     s.get("aj_estime", 0),
                                     sp.get("aj_estime", s.get("aj_estime", 0)),
                                     f"~{sp.get('aj_estime', 0):.2f}"),
            "mois":       _avec_prev(f"brut ~{mois_brut_reel:.0f} € / net ~{mois_reel:.0f} €",
                                     mois_reel, mois_prev,
                                     f"brut {mois_brut_prev:.0f} / net {mois_prev:.0f} €"),
        }
        for key, val in mises_a_jour.items():
            lbl = self._labels_chiffres.get(key)
            if lbl:
                lbl.config(text=val)
                if key == "manquantes":
                    lbl.config(fg=TH.DANGER if manquantes > 0 else TH.SUCCESS)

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
            text=f"{len(docs)} doc(s) réel(s) + {len(prevs_periode)} prévisionnel(s) "
                 f"sur la période  |  {len(self._docs_tous)} au total"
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
        hdr = tk.Frame(self, bg="#E65100")
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="Estimation ARE & Congés Spectacle",
                 bg="#E65100", fg="white",
                 font=("", 13, "bold"), pady=10).pack(side=tk.LEFT, padx=14)
        annexe = self._cfg.get("annexe", "?")
        tk.Label(hdr, text=f"Annexe {annexe} — valeurs {are.VALEURS_AU}",
                 bg="#E65100", fg="#FFE0CC",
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
                 font=("", 8), fg="#B71C1C", justify=tk.CENTER).pack()
        tk.Button(frame_bas, text="Fermer", command=self.destroy,
                  padx=14, pady=4).pack(pady=4)

    def _section(self, titre: str, couleur: str) -> tk.Frame:
        """Crée une section titrée dans le frame scrollable."""
        lbl_titre = tk.Label(self._frame_inner, text=titre,
                              font=("", 10, "bold"), fg="white",
                              bg=couleur, anchor="w", padx=8, pady=4)
        lbl_titre.pack(fill=tk.X, pady=(12, 0))
        frame = tk.Frame(self._frame_inner, relief=tk.GROOVE, bd=1,
                          padx=10, pady=8)
        frame.pack(fill=tk.X)
        return frame

    def _ligne(self, parent, label: str, valeur: str,
               couleur_val="#1565C0", gras_val=False, note: str = ""):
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
        tk.Frame(parent, height=1, bg="#DDDDDD").pack(fill=tk.X, pady=4)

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
        f1 = self._section("1 — Éligibilité", "#37474F")
        self._ligne(f1, "Heures travaillées sur la période",
                    f"{total_h:.0f} h",
                    couleur_val="#2E7D32" if total_h >= 507 else "#C62828", gras_val=True)
        self._ligne(f1, "Seuil minimum requis", "507 heures")
        if 338 <= total_h < 507:
            self._ligne(f1, "⚠ Clause de rattrapage possible",
                        "338-506h + 5 ans d'ancienneté → +6 mois",
                        couleur_val="#E65100")
        self._ligne(f1, "Statut",
                    "✓ Droits ouverts" if droits else "✗ Droits non ouverts — 507h non atteintes",
                    couleur_val="#2E7D32" if droits else "#C62828", gras_val=True)
        labels_annexe = {"8": "Annexe 8 (Technicien)", "10": "Annexe 10 (Artiste)",
                         "8+10": "Annexes 8 & 10"}
        self._ligne(f1, "Annexe", labels_annexe.get(annexe, "non définie"),
                    couleur_val="#1565C0")
        tk.Label(f1,
                 text="Date anniversaire = 365 jours après la fin de votre dernier contrat (FCT).",
                 font=("", 8), fg="#666").pack(anchor="w", pady=(4, 0))

        # ── Section 2 : SJR ─────────────────────────────────────────────
        f2 = self._section("2 — Salaire Journalier de Référence (SJR)", "#1565C0")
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
            couleur_ann = "#E65100" if ann == "8" else "#6A1B9A"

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
                        couleur_val="#2E7D32")
            self._separateur(f3)
            self._ligne(f3, "Mensuel brut estimé (sur 30 j)",
                        f"{mensuel_brut:.0f} €/mois")
            self._ligne(f3, "Mensuel net estimé (sur 30 j)",
                        f"{mensuel_net:.0f} €/mois", gras_val=True,
                        couleur_val="#2E7D32")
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
        f4 = self._section("4 — Durée d'indemnisation & Franchises", "#6A1B9A")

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
                    couleur_val="#6A1B9A")
        self._ligne(f4, "Jours indemnisables (sans travailler)",
                    f"{jours_indemnises} jours (~{jours_indemnises//30} mois)")
        self._separateur(f4)
        self._ligne(f4, "Total ARE brut sur 12 mois",
                    f"{total_are_brut:.0f} €", gras_val=True,
                    note="si vous ne travaillez pas du tout")
        self._ligne(f4, "Total ARE net sur 12 mois",
                    f"{total_are_net:.0f} €", gras_val=True,
                    couleur_val="#2E7D32")

        # ── Section 5 : Congés Spectacle ────────────────────────────────
        f5 = self._section("5 — Congés Spectacle (Audiens / CCS)", "#2E7D32")

        conges_estim = total_sal * self.CONGES_PCT

        self._ligne(f5, "Total salaire brut de la période", f"{total_sal:.2f} €")
        self._ligne(f5, "Estimation (≈ 10% du brut, ordre de grandeur)",
                    f"≈ {conges_estim:.2f} €", gras_val=True,
                    couleur_val="#2E7D32")
        tk.Label(f5,
                 text=("Le montant exact dépend des déclarations de chaque employeur à la CCS.\n"
                       "Vérifiez votre solde réel sur : espacepersonnel.audiens.org"),
                 font=("", 8), fg="#555", justify=tk.LEFT, wraplength=580
                 ).pack(anchor="w", pady=(4, 0))

        # ── Section 6 : Récapitulatif ────────────────────────────────────
        f6 = self._section("6 — Récapitulatif", "#1A237E")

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
                     fg="#1A237E").pack(side=tk.LEFT)

        # Barre visuelle AJR brute vs nette
        tk.Frame(f6, height=1, bg="#DDDDDD").pack(fill=tk.X, pady=6)
        tk.Label(f6, text="AJR journalière estimée :",
                 font=("", 9, "bold")).pack(anchor="w")

        canvas_recap = tk.Canvas(f6, height=50, highlightthickness=0, bg="white")
        canvas_recap.pack(fill=tk.X, pady=4)
        canvas_recap.update_idletasks()
        W = canvas_recap.winfo_width() or 560

        max_val  = max(aj_brute, 1)
        w_brut   = int((W - 8) * min(1.0, aj_brute / self.PLAFOND_AJ))
        w_net    = int((W - 8) * min(1.0, aj_nette  / self.PLAFOND_AJ))

        canvas_recap.create_rectangle(4, 6, 4+w_brut, 24,
                                       fill="#90CAF9", outline="")
        canvas_recap.create_text(4+w_brut+4, 15,
                                  text=f"{aj_brute:.2f}€/j brut",
                                  anchor="w", font=("", 8), fill="#555")
        canvas_recap.create_rectangle(4, 28, 4+w_net, 46,
                                       fill="#2E7D32", outline="")
        canvas_recap.create_text(4+w_net+4, 37,
                                  text=f"{aj_nette:.2f}€/j net",
                                  anchor="w", font=("", 8, "bold"),
                                  fill="#2E7D32")


# ---------------------------------------------------------------------------
# Droit d'option : régime général (saisi) vs nouveau droit intermittent (12 mois)
# ---------------------------------------------------------------------------

class DialogueDroitOption(tk.Toplevel):
    """Compare the remaining general unemployment rights (typed in) with the
    intermittent right estimated on the 12-month sliding window."""

    COULEUR = "#00695C"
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

    def __init__(self, parent, docs: list, prevs: list, cfg: dict):
        super().__init__(parent)
        self.title("Droit d'option — estimation")
        self.geometry("980x900")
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
        tk.Label(hdr, text="Droit d'option", bg=self.COULEUR, fg="white",
                 font=("", 13, "bold"), pady=10).pack(side=tk.LEFT, padx=14)
        tk.Label(hdr, text=f"Annexe {self._cfg.get('annexe', '8')} — valeurs {are.VALEURS_AU}",
                 bg=self.COULEUR, fg="#B2DFDB", font=("", 9)).pack(side=tk.RIGHT, padx=14)

        saisie = tk.LabelFrame(self, text="Mon chômage régime général (à saisir)",
                               font=("", 10, "bold"), fg=self.COULEUR, padx=10, pady=6)
        saisie.pack(fill=tk.X, padx=12, pady=(8, 0))
        tk.Label(saisie, text="AJ brute (€/jour) :").grid(row=0, column=0, sticky="w")
        tk.Entry(saisie, textvariable=self.var_aj_rg, width=10).grid(row=0, column=1, sticky="w", padx=4)
        tk.Label(saisie, text="Jours restants :").grid(row=0, column=2, sticky="w", padx=(16, 0))
        tk.Entry(saisie, textvariable=self.var_jours_rg, width=10).grid(row=0, column=3, sticky="w", padx=4)
        tk.Button(saisie, text="Calculer", command=self._enregistrer_et_calculer,
                  bg=self.COULEUR, fg="white", padx=10).grid(row=0, column=4, padx=(16, 0))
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
        self._tree = ttk.Treeview(frame_liste, columns=colonnes, show="headings", height=9)
        for col, titre, larg in zip(colonnes, titres, largeurs):
            self._tree.heading(col, text=titre)
            self._tree.column(col, width=larg, anchor="w" if col == "employeur" else "center")
        scroll = ttk.Scrollbar(frame_liste, orient=tk.VERTICAL, command=self._tree.yview)
        self._tree.configure(yscrollcommand=scroll.set)
        self._tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self._tree.tag_configure("sorti", foreground="#9E9E9E")
        self._tree.tag_configure("prochain", foreground="#E65100")
        self._tree.tag_configure("previsionnel", foreground="#7B1FA2")

        pied = tk.Frame(self, relief=tk.RIDGE, bd=1, pady=6)
        pied.pack(fill=tk.X)
        tk.Label(pied,
                 text="⚠  CE SONT DES ESTIMATIONS : seul France Travail décide. Règle : 507 h sur les 12 mois avant "
                      "la fin du dernier contrat, et soit AJ du régime général ≤ 20 €, soit nouveau "
                      "montant global ≥ 30 % au-dessus du reliquat.\nHypothèses non définies par France "
                      "Travail : reliquat = AJ × jours restants ; nouveau droit = AJ × 365 j. Les heures "
                      "déjà utilisées pour ouvrir le droit au régime général ne comptent pas : l'app ne "
                      "peut pas les repérer, retirez-les mentalement.\nHeures et salaires des AEM "
                      "uniquement ; un contrat commencé avant la fenêtre n'est pas compté.\nDémarche : "
                      "espace France Travail › Calcul de vos allocations › Demande de droit d'option, "
                      "21 jours pour répondre, choix irrévocable.",
                 font=("", 8), fg="#B71C1C", justify=tk.CENTER, wraplength=880).pack()
        liens = tk.Frame(pied)
        liens.pack()
        tk.Label(liens, text="ℹ Sources :", font=("", 8, "bold")).pack(side=tk.LEFT)
        for texte, url in self.SOURCES:
            lien = tk.Label(liens, text=texte, font=("", 8, "underline"), fg="#1565C0",
                            cursor="hand2")
            lien.pack(side=tk.LEFT, padx=6)
            lien.bind("<Button-1>", lambda _e, u=url: self._ouvrir_lien(u))
        tk.Button(pied, text="Fermer", command=self.destroy, padx=14, pady=4).pack(pady=4)

    @staticmethod
    def _ouvrir_lien(url: str):
        import webbrowser
        webbrowser.open(url)

    def _bloc(self, colonne: int, titre: str) -> tk.Frame:
        cadre = tk.LabelFrame(self._frame_blocs, text=titre, font=("", 10, "bold"),
                              fg=self.COULEUR, padx=10, pady=6)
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

    VERT, ROUGE, ORANGE, GRIS = "#2E7D32", "#C62828", "#E65100", "#90A4AE"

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
        c.create_rectangle(0, 0, larg, h, fill="#ECEFF1", outline="")
        c.create_rectangle(0, 0, int(larg * pct), h, fill=couleur, outline="")
        c.create_text(larg / 2, h / 2, font=("", 9, "bold"), fill="#212121",
                      text=f"{heures:.0f} h / {are.SEUIL_HEURES} h")
        manque = are.SEUIL_HEURES - heures
        c.create_text(0, h + 8, anchor="w", font=("", 8), fill=couleur,
                      text="✓ 507 h atteintes" if manque <= 0 else f"Il manque {manque:.0f} h")

    def _bloc_intermittent(self, fenetre, annexe_cfg, taux_csg, aujourd_hui):
        cadre = self._bloc(0, "① Nouveau droit intermittent")
        if not fenetre["fin"]:
            tk.Label(cadre, text="Aucun AEM à analyser.", fg=self.ROUGE).pack()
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
                tk.Label(tuile, text=valeur, font=("", 11, "bold"), fg=self.COULEUR).pack()
                tk.Label(tuile, text=libelle, font=("", 8), fg=TH.TEXT_MUTED).pack()
        sortie, h_sortie = are.prochaine_sortie(fenetre["retenus"], aujourd_hui)
        if sortie:
            tk.Label(cadre, text=f"⏱  {h_sortie:.0f} h sortent de la fenêtre le {sortie:%d/%m/%Y}",
                     font=("", 9, "bold"), fg=self.ORANGE).pack(anchor="w", pady=(6, 0))
        if self.var_simuler.get():
            tk.Label(cadre, text="⏳ Prévisionnels inclus", font=("", 8),
                     fg="#7B1FA2").pack(anchor="w", pady=(2, 0))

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
                 bg=couleur, fg="white", font=("", 12, "bold"), pady=6).pack(fill=tk.X)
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
                          fill="white", font=("", 9, "bold"))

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
                     fg=self.ORANGE).pack()
            tk.Label(carte, text=libelle, font=("", 8), fg=TH.TEXT_MUTED,
                     justify=tk.CENTER).pack()

    def _schema(self, cadre, r: dict):
        """Three bars: remaining general rights, +30 % threshold, new intermittent right."""
        barres = [
            ("Reliquat rég. général", r["global_general"], self.GRIS),
            ("Seuil (+30 %)", r["seuil_montant"], self.ROUGE),
            ("Droit intermittent", r["global_intermittent"],
             self.VERT if r["montant_ok"] else self.ORANGE),
        ]
        maxi = max(v for _, v, _ in barres) or 1
        larg, x0, h = 400, 130, 16
        utile = larg - x0 - 70
        c = self._canvas(cadre, larg, len(barres) * (h + 6) + 6)
        for i, (libelle, valeur, couleur) in enumerate(barres):
            y = 3 + i * (h + 6)
            longueur = int(utile * valeur / maxi)
            c.create_text(x0 - 6, y + h / 2, text=libelle, anchor="e", font=("", 8),
                          fill=TH.TEXT_PRIMARY)
            c.create_rectangle(x0, y, x0 + max(2, longueur), y + h, fill=couleur, outline="")
            c.create_text(x0 + longueur + 4, y + h / 2, text=self._euros(valeur),
                          anchor="w", font=("", 8), fill=TH.TEXT_PRIMARY)
        x_seuil = x0 + int(utile * r["seuil_montant"] / maxi)
        c.create_line(x_seuil, 0, x_seuil, len(barres) * (h + 6) + 6, fill=self.ROUGE, dash=(3, 2))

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
