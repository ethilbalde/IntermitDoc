# -*- coding: utf-8 -*-
"""Tab 4b — Bilan par période."""
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext

import theme as TH
from ui import commun
from ui.commun import (
    _installer_tri,
    _scanner_tous_docs,
    SEUIL_SALAIRE_RENTABLE,
    _employeurs_correspondent,
    _deduplication_previsionnels,
    _prevs_mois_courant_et_precedent,
    _DialogueRapportDedup,
    _calculer_periodes_anniversaire,
    _periode_de_doc_globale,
)
from ui.onglet_historique import OngletHistorique

# ---------------------------------------------------------------------------
# Onglet Récapitulatif annuel
# ---------------------------------------------------------------------------
class OngletRecap(tk.Frame):
    """
    Récapitulatif annuel de tous les documents classifiés.
    Affiche toutes les informations localement : année par année,
    total heures, salaire, employeurs, statut droits.
    """

    COL = [
        ("jour_debut","Jour début",   115),
        ("jour_fin",  "Jour fin",      70),
        ("mois",      "Mois",         80),
        ("annee",     "Année",        55),
        ("type",      "Type",         55),
        ("employeur", "Employeur",    160),
        ("heures",    "Heures",        60),
        ("salaire",   "Salaire brut",  90),
    ]

    def __init__(self, parent, cfg_getter):
        super().__init__(parent)
        self._cfg_getter = cfg_getter
        self._docs: list = []
        self._iid_docs: dict = {}
        self._construire()

    def _construire(self):
        page = tk.Frame(self, bg=TH.SURFACE)
        page.pack(fill=tk.BOTH, expand=True, padx=32, pady=(22, 16))

        entete, _sous, actions = TH.entete_page(
            page, "Bilan par période",
            "Tous vos documents et contrats prévus, période par période.")
        entete.pack(fill=tk.X)
        TH.Bouton(actions, "Actualiser", self.actualiser, variante="fort").pack(side=tk.RIGHT)
        TH.Bouton(actions, "Supprimer la sélection", self._supprimer_selection).pack(
            side=tk.RIGHT, padx=(0, 10))

        # ── Filtres ──────────────────────────────────────────────────────────
        bar2 = tk.Frame(page, bg=TH.SURFACE)
        bar2.pack(fill=tk.X, pady=(16, 8))

        def _filtre(texte):
            TH.libelle(bar2, texte, "secondaire").pack(side=tk.LEFT, padx=(0, 6))

        _filtre("Période")
        self.var_annee = tk.StringVar(value="Toutes")
        self._combo_annee = ttk.Combobox(bar2, textvariable=self.var_annee,
                                          width=26, state="readonly")
        self._combo_annee.pack(side=tk.LEFT, padx=(0, 16))
        self._combo_annee.bind("<<ComboboxSelected>>", lambda e: self._filtrer())

        _filtre("Année civile")
        self.var_annee_cal = tk.StringVar(value="Toutes")
        self._combo_annee_cal = ttk.Combobox(bar2, textvariable=self.var_annee_cal,
                                              width=8, state="readonly")
        self._combo_annee_cal.pack(side=tk.LEFT, padx=(0, 16))
        self._combo_annee_cal.bind("<<ComboboxSelected>>", lambda e: self._filtrer())

        _filtre("Mois")
        self.var_mois = tk.StringVar(value="Tous")
        self._combo_mois = ttk.Combobox(
            bar2, textvariable=self.var_mois, width=12, state="readonly",
            values=["Tous"] + [f"{num} {nom}" for num, nom in OngletHistorique.MOIS_LABELS])
        self._combo_mois.pack(side=tk.LEFT, padx=(0, 16))
        self._combo_mois.bind("<<ComboboxSelected>>", lambda e: self._filtrer())

        _filtre("Type")
        self.var_type = tk.StringVar(value="Tous")
        self._combo_type = ttk.Combobox(
            bar2, textvariable=self.var_type, width=8, state="readonly",
            values=["Tous", "AEM", "BP", "CS", "CT", "STC"])
        self._combo_type.pack(side=tk.LEFT)
        self._combo_type.bind("<<ComboboxSelected>>", lambda e: self._filtrer())

        # ── Cartes de synthèse (une par période) ───────────────────────────
        self._frame_cartes = tk.Frame(page, bg=TH.SURFACE)
        self._frame_cartes.pack(fill=tk.X, pady=(0, 10))

        # ── Tableau détail + encart d'alertes ────────────────────────────────
        corps = tk.Frame(page, bg=TH.SURFACE)
        corps.pack(fill=tk.BOTH, expand=True)
        corps.grid_columnconfigure(0, weight=3, uniform="corps")
        corps.grid_columnconfigure(1, weight=1, uniform="corps")
        corps.grid_rowconfigure(0, weight=1)

        carte_tree = TH.Carte(corps, padding=14)
        carte_tree.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        frame_tree = carte_tree.inner
        TH.libelle(frame_tree, "Détail des contrats", "gras").pack(anchor="w", pady=(0, 8))
        zone_tree = tk.Frame(frame_tree, bg=TH.CARD)
        zone_tree.pack(fill=tk.BOTH, expand=True)

        carte_alertes = TH.Carte(corps, padding=14)
        carte_alertes.grid(row=0, column=1, sticky="nsew")
        frame_alertes = carte_alertes.inner
        TH.libelle(frame_alertes, "BP sans AEM correspondant", "gras").pack(
            anchor="w", pady=(0, 8))
        self._txt_alertes = tk.Text(
            frame_alertes, wrap=tk.WORD, font=TH.FONT_SMALL, state=tk.DISABLED,
            relief=tk.FLAT, bd=0, highlightthickness=0, bg=TH.CARD, fg=TH.TEXT_PRIMARY,
            height=12, width=28)
        self._txt_alertes.pack(fill=tk.BOTH, expand=True)
        self._txt_alertes.tag_configure("titre", font=TH.FONT_LABEL, foreground=TH.DANGER)
        self._txt_alertes.tag_configure("ligne", font=TH.FONT_SMALL)

        sv = ttk.Scrollbar(zone_tree, orient=tk.VERTICAL)
        sh = ttk.Scrollbar(zone_tree, orient=tk.HORIZONTAL)
        self.tree = ttk.Treeview(
            zone_tree,
            columns=[c[0] for c in self.COL],
            show="headings",
            yscrollcommand=sv.set,
            xscrollcommand=sh.set,
            height=8,
        )
        sv.config(command=self.tree.yview)
        sh.config(command=self.tree.xview)
        for col_id, col_titre, col_larg in self.COL:
            self.tree.column(col_id, width=col_larg, minwidth=40,
                             stretch=(col_id == "employeur"))
            self.tree.heading(col_id, text=col_titre)
        self.tree.tag_configure("aem",        background=TH.ROW_AEM)
        self.tree.tag_configure("bp",         background=TH.ROW_BP)
        self.tree.tag_configure("cs",         background=TH.ROW_CS)
        self.tree.tag_configure("ct",         background=TH.ROW_CT)
        self.tree.tag_configure("stc",        background=TH.ROW_STC)
        self.tree.tag_configure("total",      background=TH.ROW_TOTAL,
                                font=(TH.FONT_FAMILY, 10, "bold"))
        self.tree.tag_configure("separateur", background=TH.ROW_SEP,
                                font=(TH.FONT_FAMILY, 10, "bold"),
                                foreground=TH.PRIMARY_DARK)
        self.tree.tag_configure("previsionnel", background=TH.ROW_PREV,
                                foreground=TH.PURPLE,
                                font=(TH.FONT_FAMILY, 10, "italic"))
        self.tree.grid(row=0, column=0, sticky="nsew")
        sv.grid(row=0, column=1, sticky="ns")
        sh.grid(row=1, column=0, sticky="ew")
        zone_tree.grid_rowconfigure(0, weight=1)
        zone_tree.grid_columnconfigure(0, weight=1)

        self._tri = _installer_tri(self.tree, [c[0] for c in self.COL])

        self._lbl_pied = TH.libelle(page, "", "petit", anchor="w")
        self._lbl_pied.pack(anchor="w", pady=(8, 0))

    # ── Données ──────────────────────────────────────────────────────────────

    def rafraichir_depuis_dossier(self, dossier: str):
        self._docs = _scanner_tous_docs(dossier)
        self.actualiser()

    def actualiser(self):
        from previsionnel import charger_previsionnels
        cfg = self._cfg_getter()
        dossier = cfg.get("dossier_base", "")
        if dossier:
            self._docs = _scanner_tous_docs(dossier)

            # Déduplication prévisionnels vs AEM réels
            if not commun._dedup_en_cours:
                commun._dedup_en_cours = True
                self.after(60000, self._reset_dedup)
                rapport = _deduplication_previsionnels(self._docs)
                en_attente_visibles = _prevs_mois_courant_et_precedent(rapport["en_attente"])
                if rapport["supprimes"] or rapport["conflits"] or en_attente_visibles:
                    _DialogueRapportDedup(self, rapport["supprimes"],
                                          rapport["conflits"], en_attente_visibles)

        # Fusionner prévisionnels restants dans self._docs pour l'affichage
        prevs = charger_previsionnels()
        prevs_docs = []
        for p in prevs:
            d = dict(p)
            d.setdefault("type", "AEM")
            # Construire date_debut / date_fin complètes si absentes
            a = d.get("annee", "")
            m = d.get("mois", "")
            dd = d.get("date_debut", "")
            df = d.get("date_fin", dd)
            if a and m and dd and len(dd) == 2:
                d["date_debut"] = f"{a}-{m}-{dd}"
                d["date_fin"]   = f"{a}-{m}-{df}" if df and len(df) == 2 else d["date_debut"]
            d["_previsionnel"] = True
            prevs_docs.append(d)

        self._docs = self._docs + prevs_docs
        self._maj_combo()
        self._filtrer()

    # ── Logique périodes anniversaire ────────────────────────────────────────

    def _periodes_anniversaire(self) -> list:
        return _calculer_periodes_anniversaire(self._docs, self._cfg_getter())

    def _periode_de_doc(self, doc: dict, periodes: list):
        return _periode_de_doc_globale(doc, periodes)

    def _maj_combo(self):
        periodes = self._periodes_anniversaire()
        labels = [p[0] for p in periodes]
        self._combo_annee["values"] = ["Toutes"] + labels
        if self.var_annee.get() not in ["Toutes"] + labels:
            self.var_annee.set("Toutes")

        annees_cal = sorted(
            {d.get("annee", "") for d in self._docs if d.get("annee")}, reverse=True)
        self._combo_annee_cal["values"] = ["Toutes"] + annees_cal
        if self.var_annee_cal.get() not in ["Toutes"] + annees_cal:
            self.var_annee_cal.set("Toutes")

    def _filtrer(self):
        sel = self.var_annee.get()
        periodes = self._periodes_anniversaire()

        if sel == "Toutes":
            docs = self._docs
        else:
            docs = [d for d in self._docs
                    if self._periode_de_doc(d, periodes) == sel]

        sel_annee_cal = self.var_annee_cal.get()
        if sel_annee_cal != "Toutes":
            docs = [d for d in docs if d.get("annee", "") == sel_annee_cal]

        sel_mois = self.var_mois.get()
        if sel_mois != "Tous":
            mois_num = sel_mois.split(" ")[0]
            docs = [d for d in docs if d.get("mois", "") == mois_num]

        sel_type = self.var_type.get()
        if sel_type != "Tous":
            docs = [d for d in docs if d.get("type", "") == sel_type]

        self._maj_cartes(docs, sel, periodes)
        self._maj_tableau(docs, periodes)
        self._maj_alertes(docs)

    def _maj_alertes(self, docs):
        """Liste les BP (période filtrée) sans AEM correspondant (même
        année/mois/employeur, tolérant aux troncatures héritées)."""
        employeurs_aem = {
            (d.get("annee", ""), d.get("mois", ""),
             (d.get("employeur") or "").strip().lower())
            for d in docs if d.get("type") == "AEM" and not d.get("_previsionnel")
        }

        def _a_un_aem(bp):
            a, m = bp.get("annee", ""), bp.get("mois", "")
            emp  = (bp.get("employeur") or "").strip().lower()
            return any(
                a == ea and m == em and _employeurs_correspondent(emp, ee)
                for ea, em, ee in employeurs_aem
            )

        sans_aem = [
            d for d in docs
            if d.get("type") == "BP" and not d.get("_previsionnel")
            and not _a_un_aem(d)
        ]

        self._txt_alertes.config(state=tk.NORMAL)
        self._txt_alertes.delete("1.0", tk.END)
        if not sans_aem:
            self._txt_alertes.insert(tk.END, "Aucun BP sans AEM sur la "
                                     "période affichée.\n", "ligne")
        else:
            self._txt_alertes.insert(
                tk.END, f"{len(sans_aem)} BP sans AEM correspondant :\n\n", "titre")
            sans_aem.sort(key=lambda d: d.get("date_debut", ""), reverse=True)
            for d in sans_aem:
                dd, df = d.get("date_debut", ""), d.get("date_fin", "")
                date_txt = f"{dd} → {df}" if df and df != dd else dd
                self._txt_alertes.insert(
                    tk.END,
                    f"• {date_txt} - {d.get('employeur','?')}\n", "ligne")
        self._txt_alertes.config(state=tk.DISABLED)

    def _maj_cartes(self, docs, sel, periodes):
        for w in self._frame_cartes.winfo_children():
            w.destroy()

        if not periodes:
            TH.libelle(self._frame_cartes,
                       "Aucun document trouvé : lancez une analyse ou vérifiez le dossier de base.",
                       "petit").pack(anchor="w")
            return

        from collections import defaultdict
        par_periode = defaultdict(list)
        for d in docs:
            lbl = self._periode_de_doc(d, periodes) or "?"
            par_periode[lbl].append(d)

        # Most recent period first
        for label, debut, fin in periodes:
            lst = par_periode.get(label, [])
            total_h = sum(self._num(d.get("heures")) for d in lst)
            total_s = sum(self._num(d.get("salaire")) for d in lst)
            droits  = total_h >= 507
            emps    = sorted({d.get("employeur", "") for d in lst if d.get("employeur")})
            en_cours = "(en cours)" in label

            couleur = TH.SUCCESS if droits else TH.DANGER
            card = TH.Carte(self._frame_cartes, padding=14, largeur=250)
            card.pack(side=tk.LEFT, padx=(0, 12), anchor="n")
            c = card.inner

            titre = f"{debut.strftime('%d/%m/%Y')} → {fin.strftime('%d/%m/%Y')}"
            TH.libelle(c, titre, "gras", anchor="w", bg=TH.CARD).pack(anchor="w")
            if en_cours:
                TH.libelle(c, "Période en cours", "petit", anchor="w", bg=TH.CARD,
                           fg=TH.WARNING).pack(anchor="w")
            statut_txt = "✓ Droits ouverts" if droits else "Droits non ouverts"
            TH.libelle(c, statut_txt, "gras", anchor="w", bg=TH.CARD,
                       fg=couleur).pack(anchor="w", pady=(4, 6))

            grille = tk.Frame(c, bg=TH.CARD)
            grille.pack(anchor="w")
            for i, (lbl, val) in enumerate([
                ("Heures",     f"{total_h:.1f} h"),
                ("Salaire",    f"{total_s:.2f} €"),
                ("Contrats",   f"{len(lst)}"),
                ("Employeurs", f"{len(emps)}"),
            ]):
                TH.libelle(grille, lbl, "petit", anchor="w", bg=TH.CARD).grid(
                    row=i, column=0, sticky="w")
                TH.libelle(grille, val, "gras", anchor="w", bg=TH.CARD).grid(
                    row=i, column=1, sticky="w", padx=(10, 0))

            if emps:
                TH.libelle(c, ", ".join(emps[:3]) + ("…" if len(emps) > 3 else ""),
                           "petit", anchor="w", bg=TH.CARD, wraplength=210,
                           justify=tk.LEFT).pack(anchor="w", pady=(4, 0))

            if total_s > SEUIL_SALAIRE_RENTABLE:
                TH.libelle(c, f"+{total_s - SEUIL_SALAIRE_RENTABLE:.0f} € au-delà de "
                           "14 400 € : plus rentable de déclarer en intermittent",
                           "petit", anchor="w", bg=TH.CARD, fg=TH.DANGER,
                           wraplength=210, justify=tk.LEFT).pack(anchor="w", pady=(4, 0))

    def _maj_tableau(self, docs, periodes):
        for item in self.tree.get_children():
            self.tree.delete(item)
        self._iid_docs = {}

        total_h = total_s = 0.0
        periode_courante = None

        docs_tries = sorted(docs, key=lambda d: (
            d.get("date_debut", "") or d.get("annee", ""),
            d.get("mois", ""),
        ), reverse=True)

        for d in docs_tries:
            per = self._periode_de_doc(d, periodes) or d.get("annee", "?")
            if per != periode_courante:
                if periode_courante is not None:
                    self.tree.insert("", tk.END, values=(
                        f"TOTAL période", "", "", "", "", "",
                        f"{total_h:.1f} h", f"{total_s:.2f} €"),
                        tags=("total",))
                    total_h = total_s = 0.0
                periode_courante = per
                # Ligne de séparateur de période
                self.tree.insert("", tk.END, values=(
                    "─── " + (per.replace("  (en cours)", " ◀ en cours") if per else ""),
                    "", "", "", "", "", "", ""),
                    tags=("separateur",))

            h = self._num(d.get("heures"))
            s = self._num(d.get("salaire"))
            total_h += h
            total_s += s
            tag = "previsionnel" if d.get("_previsionnel") else d.get("type", "").lower()
            dd, df = d.get("date_debut", ""), d.get("date_fin", "")
            jour_debut = dd[8:10] if len(dd) == 10 else dd
            jour_fin   = df[8:10] if len(df) == 10 else df
            iid = self.tree.insert("", tk.END, values=(
                jour_debut,
                jour_fin,
                OngletHistorique.MOIS_NOMS.get(d.get("mois", ""), d.get("mois", "")),
                d.get("annee", ""),
                d.get("type", "") + (" ⏳" if d.get("_previsionnel") else ""),
                d.get("employeur", ""),
                f"{h:.1f} h" if h else "—",
                f"{s:.2f} €" if s else "—",
            ), tags=(tag,))
            self._iid_docs[iid] = d

        if periode_courante:
            self.tree.insert("", tk.END, values=(
                f"TOTAL période", "", "", "", "", "",
                f"{total_h:.1f} h", f"{total_s:.2f} €"),
                tags=("total",))

        nb = len(docs)
        self._lbl_pied.config(text=f"{nb} contrat(s) affiché(s)")

    def _supprimer_selection(self):
        from previsionnel import supprimer_previsionnel
        sel = self.tree.selection()
        docs_sel = [self._iid_docs[i] for i in sel if i in self._iid_docs]
        a_supprimer = [d for d in docs_sel if d.get("_previsionnel") and d.get("id")]
        if not a_supprimer:
            messagebox.showinfo(
                "Rien à supprimer",
                "Sélectionnez un ou plusieurs contrats prévisionnels (⏳) — "
                "les documents classifiés ne peuvent pas être supprimés ici.",
                parent=self)
            return
        n = len(a_supprimer)
        question = ("Supprimer ce contrat prévisionnel ?" if n == 1 else
                    f"Supprimer ces {n} contrats prévisionnels ?")
        if not messagebox.askyesno("Supprimer", question, parent=self):
            return
        for d in a_supprimer:
            supprimer_previsionnel(d["id"])
        self.actualiser()

    @staticmethod
    def _num(v) -> float:
        try:
            return float(str(v).replace(",", ".").replace(" ", ""))
        except (ValueError, TypeError):
            return 0.0

    def _reset_dedup(self):
        commun._dedup_en_cours = False
