# -*- coding: utf-8 -*-
"""Tab 3 — Historique & Contrats futurs, with duplicate/future-contract/agenda dialogs."""
import re
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from datetime import date as _date_today
from pathlib import Path

from config import MOIS_DOSSIERS, charger_employeurs, logger
from classifier import (
    construire_nom_fichier,
    lire_metadata_intermitdoc,
    _injecter_metadata,
)
from previsionnel import (
    charger_previsionnels as _charger_previsions,
    ajouter_previsionnel as _ajouter_previsionnel_hist,
    supprimer_previsionnel as _supprimer_previsionnel_hist,
)
from agenda import (
    charger_config_agenda,
    sauvegarder_config_agenda,
    importer_evenements,
    telecharger_ics,
    parser_ics,
)

from ui import commun
from ui.commun import (
    _installer_tri,
    FenetreApercu,
    _deduplication_previsionnels,
    _DialogueRapportDedup,
)

# ---------------------------------------------------------------------------
# Onglet Historique — navigation année/mois + édition contrats AEM
# ---------------------------------------------------------------------------


class OngletHistorique(tk.Frame):
    """
    Navigation par année/mois dans les contrats AEM classifiés.
    Affiche la liste, l'aperçu PDF et permet l'édition des métadonnées.
    Les contrats prévisionnels sont stockés dans previsions.json.
    """

    MOIS_LABELS = [
        ("01", "Janvier"), ("02", "Février"), ("03", "Mars"),
        ("04", "Avril"),   ("05", "Mai"),      ("06", "Juin"),
        ("07", "Juillet"), ("08", "Août"),     ("09", "Septembre"),
        ("10", "Octobre"), ("11", "Novembre"), ("12", "Décembre"),
    ]
    MOIS_NUM   = [m for m, _ in MOIS_LABELS]
    MOIS_NOMS  = {m: n for m, n in MOIS_LABELS}

    COL = [
        ("date_debut","Date début",   80),
        ("date_fin",  "Date fin",     80),
        ("employeur", "Employeur",   150),
        ("heures",    "Heures",       60),
        ("salaire",   "Salaire",      80),
        ("statut",    "Statut",       90),
    ]

    def __init__(self, parent, cfg_getter):
        super().__init__(parent)
        self._cfg_getter  = cfg_getter
        self._annee_var   = tk.StringVar()
        self._mois_var    = tk.StringVar()
        self._contrats    : list = []   # [{"chemin":..., "info":..., "previsionnel": bool}]
        self._chemin_ouvert: str = ""
        self._construire()

    # ── Construction UI ─────────────────────────────────────────────────────

    def _construire(self):
        # ── Barre navigation ────────────────────────────────────────────────
        nav = tk.Frame(self, pady=6, padx=10, relief=tk.RAISED, bd=1)
        nav.pack(fill=tk.X)

        tk.Button(nav, text="◀", width=3, command=lambda: self._naviguer(-1),
                  font=("", 11, "bold")).pack(side=tk.LEFT, padx=(0, 4))

        tk.Label(nav, text="Année :").pack(side=tk.LEFT)
        self._cb_annee = ttk.Combobox(nav, textvariable=self._annee_var,
                                      width=7, state="readonly")
        self._cb_annee.pack(side=tk.LEFT, padx=(2, 10))
        self._cb_annee.bind("<<ComboboxSelected>>", lambda e: self._on_annee_change())

        tk.Label(nav, text="Mois :").pack(side=tk.LEFT)
        self._cb_mois = ttk.Combobox(nav, textvariable=self._mois_var,
                                     width=14, state="readonly")
        self._cb_mois.pack(side=tk.LEFT, padx=(2, 4))
        self._cb_mois.bind("<<ComboboxSelected>>", lambda e: self._actualiser_liste())

        tk.Button(nav, text="▶", width=3, command=lambda: self._naviguer(+1),
                  font=("", 11, "bold")).pack(side=tk.LEFT, padx=(4, 20))

        tk.Button(nav, text="🔄 Actualiser", command=self._actualiser_liste,
                  pady=2).pack(side=tk.LEFT, padx=4)

        tk.Button(nav, text="🔍 Scanner doublons du mois",
                  command=self._scanner_doublons_mois,
                  bg="#7B1FA2", fg="white",
                  pady=2, padx=6).pack(side=tk.LEFT, padx=4)

        tk.Button(nav, text="+ Contrat Futur",
                  bg="#1565C0", fg="white", font=("", 9, "bold"),
                  command=self._creer_previsionnel,
                  pady=2, padx=8).pack(side=tk.RIGHT, padx=6)

        tk.Button(nav, text="📅 Agenda...",
                  bg="#00838F", fg="white", font=("", 9, "bold"),
                  command=self._ouvrir_dialogue_agenda,
                  pady=2, padx=8).pack(side=tk.RIGHT, padx=6)

        # ── Corps principal : liste à gauche, formulaire à droite ──────────
        paned = tk.PanedWindow(self, orient=tk.HORIZONTAL, sashwidth=6,
                               sashrelief=tk.RAISED)
        paned.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        # ── Panneau gauche : liste ───────────────────────────────────────────
        frame_liste = tk.Frame(paned)
        paned.add(frame_liste, minsize=320)

        cols = [c[0] for c in self.COL]
        self.tree = ttk.Treeview(frame_liste, columns=cols, show="headings",
                                 selectmode="extended")
        for cid, label, w in self.COL:
            self.tree.heading(cid, text=label)
            self.tree.column(cid, width=w, minwidth=40, anchor="w")

        self.tree.tag_configure("previsionnel", foreground="#888888",
                                font=("", 9, "italic"))
        self.tree.tag_configure("classifie",   foreground="#1a5276")

        sb_l = tk.Scrollbar(frame_liste, orient=tk.VERTICAL,
                            command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb_l.set)
        sb_l.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.pack(fill=tk.BOTH, expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-Button-1>",  self._on_double_clic)
        self.tree.bind("<Button-3>",         self._on_clic_droit)

        self._tri = _installer_tri(self.tree, [c[0] for c in self.COL
                                               if c[0] != "statut"])

        # Menu contextuel clic droit
        self._menu_ctx = tk.Menu(self, tearoff=0)
        self._menu_ctx.add_command(
            label="📄  Ouvrir le document",
            command=self._ouvrir_pdf_fenetre)
        self._menu_ctx.add_command(
            label="📁  Ouvrir le dossier dans l'Explorateur",
            command=self._ouvrir_dossier_explorateur)
        self._menu_ctx.add_separator()
        self._menu_ctx.add_command(
            label="📋  Dupliquer vers d'autres dates...",
            command=self._dupliquer_contrat)
        self._menu_ctx.add_separator()
        self._menu_ctx.add_command(
            label="💾  Enregistrer les modifications",
            command=self._sauvegarder)
        self._menu_ctx.add_command(
            label="🗑  Supprimer le(s) prévisionnel(s) sélectionné(s)",
            command=self._supprimer_previsionnel)

        # ── Panneau droit : formulaire seul ──────────────────────────────────
        frame_detail = tk.Frame(paned)
        paned.add(frame_detail, minsize=320)

        # Formulaire d'édition
        frame_form = tk.LabelFrame(frame_detail, text="  Détails du contrat  ",
                                   padx=8, pady=6)
        frame_form.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        champs = [
            ("type",      "Type",         ["AEM", "BP", "CS", "CT", "STC"]),
            ("annee",     "Année",        None),
            ("mois",      "Mois",         list(self.MOIS_NUM)),
            ("employeur", "Employeur",    sorted(charger_employeurs())),
            ("date_debut","Date début",   None),
            ("date_fin",  "Date fin",     None),
            ("heures",    "Heures",       None),
            ("salaire",   "Salaire brut", None),
        ]
        self._vars_form: dict[str, tk.StringVar] = {}
        self._widgets_form: dict[str, tk.Widget] = {}

        for row_idx, (key, label, options) in enumerate(champs):
            tk.Label(frame_form, text=label + " :", anchor="e",
                     width=13).grid(row=row_idx, column=0, sticky="e",
                                    pady=2, padx=(0, 4))
            var = tk.StringVar()
            self._vars_form[key] = var
            if options:
                w = ttk.Combobox(frame_form, textvariable=var,
                                 values=options, width=18, state="normal")
            else:
                w = tk.Entry(frame_form, textvariable=var, width=20)
            w.grid(row=row_idx, column=1, sticky="w", pady=2)
            self._widgets_form[key] = w

        # Champ note (uniquement prévisionnels)
        tk.Label(frame_form, text="Note :", anchor="e",
                 width=13).grid(row=len(champs), column=0, sticky="ne",
                                pady=2, padx=(0, 4))
        self._var_note = tk.StringVar()
        self._txt_note = tk.Entry(frame_form, textvariable=self._var_note,
                                  width=30)
        self._txt_note.grid(row=len(champs), column=1, sticky="w", pady=2)

        # Boutons bas de formulaire
        frame_btns = tk.Frame(frame_form)
        frame_btns.grid(row=len(champs) + 1, column=0, columnspan=2,
                        pady=(8, 2))

        self._btn_save = tk.Button(frame_btns, text="💾 Enregistrer",
                                   bg="#1B5E20", fg="white", font=("", 9, "bold"),
                                   command=self._sauvegarder, state=tk.DISABLED,
                                   padx=8, pady=4)
        self._btn_save.pack(side=tk.LEFT, padx=4)

        self._btn_delete = tk.Button(frame_btns, text="🗑 Supprimer prévision",
                                     bg="#B71C1C", fg="white", font=("", 9),
                                     command=self._supprimer_previsionnel,
                                     state=tk.DISABLED, padx=6, pady=4)
        self._btn_delete.pack(side=tk.LEFT, padx=4)

        self._lbl_status = tk.Label(frame_form, text="", fg="#555555",
                                    font=("", 8))
        self._lbl_status.grid(row=len(champs) + 2, column=0, columnspan=2)

        # Initialisation
        self.after(200, self._init_navigation)

    # ── Navigation ──────────────────────────────────────────────────────────

    def _init_navigation(self):
        annees = self._lister_annees()
        if not annees:
            self._cb_annee["values"] = []
            self._cb_mois["values"]  = []
            return
        self._cb_annee["values"] = annees
        annee_courante = str(_date_today.today().year)
        self._annee_var.set(annee_courante if annee_courante in annees
                            else annees[-1])
        self._on_annee_change()

    def _lister_annees(self) -> list[str]:
        cfg  = self._cfg_getter()
        base = Path(cfg.get("dossier_base", ""))
        annees = set()
        if base.exists():
            for d in base.iterdir():
                if d.is_dir() and re.fullmatch(r"\d{4}", d.name):
                    annees.add(d.name)
        # Ajouter les années des prévisionnels
        for p in _charger_previsions():
            a = p.get("annee", "")
            if a:
                annees.add(a)
        return sorted(annees)

    def _on_annee_change(self):
        annee = self._annee_var.get()
        mois_labels = [f"{m} {self.MOIS_NOMS[m]}" for m in self.MOIS_NUM]
        self._cb_mois["values"] = mois_labels
        # Aller au mois courant si l'année correspond
        mois_courant = f"{_date_today.today().month:02d}"
        label_courant = f"{mois_courant} {self.MOIS_NOMS[mois_courant]}"
        if str(_date_today.today().year) == annee:
            self._mois_var.set(label_courant)
        elif not self._mois_var.get():
            self._mois_var.set(mois_labels[0])
        else:
            # Conserver le mois sélectionné si valide
            if self._mois_var.get() not in mois_labels:
                self._mois_var.set(mois_labels[0])
        self._actualiser_liste()

    def _mois_num_courant(self) -> str:
        val = self._mois_var.get()
        if val and " " in val:
            return val.split(" ")[0]
        return val[:2] if val else "01"

    def _naviguer(self, delta: int):
        annee = self._annee_var.get()
        mois  = self._mois_num_courant()
        if not annee or not mois:
            return
        try:
            idx = self.MOIS_NUM.index(mois)
        except ValueError:
            return
        idx += delta
        if idx < 0:
            nouvelle_annee = str(int(annee) - 1)
            idx = 11
        elif idx > 11:
            nouvelle_annee = str(int(annee) + 1)
            idx = 0
        else:
            nouvelle_annee = annee

        annees = list(self._cb_annee["values"])
        if nouvelle_annee not in annees:
            annees.append(nouvelle_annee)
            annees.sort()
            self._cb_annee["values"] = annees
        self._annee_var.set(nouvelle_annee)

        nouveau_mois = self.MOIS_NUM[idx]
        self._mois_var.set(f"{nouveau_mois} {self.MOIS_NOMS[nouveau_mois]}")
        self._actualiser_liste()

    # ── Chargement liste ────────────────────────────────────────────────────

    def _actualiser_liste(self):
        self.tree.delete(*self.tree.get_children())
        self._contrats = []
        self._vider_detail()

        annee = self._annee_var.get()
        mois  = self._mois_num_courant()
        if not annee or not mois:
            return

        cfg  = self._cfg_getter()
        base = Path(cfg.get("dossier_base", ""))

        # Fichiers classifiés AEM du dossier
        nom_mois_dossier = MOIS_DOSSIERS.get(mois, "")
        if nom_mois_dossier and base.exists():
            dossier_aem = base / annee / nom_mois_dossier / "AEM"
            if dossier_aem.exists():
                for pdf in sorted(dossier_aem.glob("*.pdf")):
                    meta = lire_metadata_intermitdoc(str(pdf))
                    if meta:
                        info = {
                            "type":       meta.get("type", "AEM"),
                            "annee":      meta.get("annee", annee),
                            "mois":       meta.get("mois", mois),
                            "employeur":  meta.get("employeur", ""),
                            "heures":     meta.get("heures", ""),
                            "salaire":    meta.get("salaire", ""),
                            "date_debut": meta.get("date_debut", ""),
                            "date_fin":   meta.get("date_fin", ""),
                            "annee_debut": meta.get("annee_debut", ""),
                            "mois_debut":  meta.get("mois_debut", ""),
                        }
                    else:
                        # PDF sans métadonnées IntermitDoc — extraire du nom
                        info = self._info_depuis_nom(pdf.name, annee, mois)
                    self._contrats.append({"chemin": str(pdf), "info": info,
                                           "previsionnel": False})

        # Contrats prévisionnels
        for prev in _charger_previsions():
            if prev.get("annee") == annee and prev.get("mois") == mois:
                self._contrats.append({"chemin": "", "info": prev,
                                       "previsionnel": True,
                                       "id": prev.get("id", "")})

        for i, c in enumerate(self._contrats):
            info = c["info"]
            annee_mois = f"{info.get('annee','')}-{info.get('mois','')}"
            # Contrat chevauchant deux mois (AEM) : la date de début garde
            # son propre mois/année si différent du mois de classement.
            annee_debut = info.get("annee_debut", "") or info.get("annee", "")
            mois_debut  = info.get("mois_debut", "") or info.get("mois", "")
            annee_mois_debut = f"{annee_debut}-{mois_debut}"
            jour_debut = info.get("date_debut", "")
            jour_fin   = info.get("date_fin", "") or jour_debut
            date_debut_str = f"{annee_mois_debut}-{jour_debut}" if jour_debut else ""
            date_fin_str   = f"{annee_mois}-{jour_fin}" if jour_fin else ""
            heures  = info.get("heures", "")
            salaire = info.get("salaire", info.get("salaire_brut", ""))
            statut  = "Prévisionnel" if c["previsionnel"] else "Classifié"
            tag     = "previsionnel" if c["previsionnel"] else "classifie"
            iid = self.tree.insert("", tk.END, tags=(tag,),
                                   values=(date_debut_str,
                                           date_fin_str,
                                           info.get("employeur", ""),
                                           f"{heures}h" if heures else "",
                                           f"{salaire}€" if salaire else "",
                                           statut))
            self._contrats[i]["_iid"] = iid

        # Reconstruire le mapping iid → index
        self._iid_index = {c["_iid"]: i
                           for i, c in enumerate(self._contrats)}

    def _scanner_doublons_mois(self):
        """Cherche les prévisionnels correspondant à des contrats réels du
        mois affiché (même logique que la déduplication automatique de
        Suivi/Récap, mais restreinte à ce seul mois)."""
        annee = self._annee_var.get()
        mois  = self._mois_num_courant()
        if not annee or not mois:
            return

        # _deduplication_previsionnels attend des dates ISO complètes
        # (comme _scanner_tous_docs) ; les info de Historique ne stockent
        # que le jour brut ("22") — les reconstruire avant l'appel.
        docs_reels = []
        for c in self._contrats:
            if c.get("previsionnel"):
                continue
            info = dict(c["info"])
            a, m = info.get("annee", ""), info.get("mois", "")
            jd = info.get("date_debut", "")
            jf = info.get("date_fin", "") or jd
            if a and m and jd and len(jd) == 2:
                info["date_debut"] = f"{a}-{m}-{jd}"
                info["date_fin"]   = f"{a}-{m}-{jf}" if jf and len(jf) == 2 else info["date_debut"]
            docs_reels.append(info)
        rapport = _deduplication_previsionnels(docs_reels)
        en_attente_mois = [
            p for p in rapport["en_attente"]
            if p.get("annee") == annee and p.get("mois") == mois
        ]

        if not rapport["supprimes"] and not rapport["conflits"] and not en_attente_mois:
            messagebox.showinfo(
                "Scan doublons",
                "Aucun doublon ni prévisionnel en attente pour ce mois.",
                parent=self)
        else:
            _DialogueRapportDedup(self, rapport["supprimes"], rapport["conflits"],
                                  en_attente_mois)

        if rapport["supprimes"] or rapport["conflits"]:
            self._actualiser_liste()

    @staticmethod
    def _info_depuis_nom(nom: str, annee: str, mois: str) -> dict:
        pat = re.compile(
            r"\[AEM\]\s*(\d{4})-(\d{2})-(\d{2})(?:_(\d{2}|\d{4}-\d{2}-\d{2}))?\s+"
            r"(.+?)\s+(\d+(?:[.,]\d+)?)h\s*(\d+(?:[.,]\d+)?)(?:EUR)?",
            re.IGNORECASE,
        )
        m = pat.search(nom)
        if m:
            annee_d, mois_d, jour_d = m.group(1), m.group(2), m.group(3)
            fin_brut = m.group(4)
            if fin_brut and len(fin_brut) == 10:
                # Contrat chevauchant deux mois : date de fin deja complete
                date_fin = fin_brut
                annee_f, mois_f = date_fin[:4], date_fin[5:7]
            else:
                date_fin = fin_brut or jour_d
                annee_f, mois_f = annee_d, mois_d
            chevauche = (annee_f, mois_f) != (annee_d, mois_d)
            return {
                "type": "AEM", "annee": annee_f, "mois": mois_f,
                "date_debut": jour_d, "date_fin": date_fin,
                "annee_debut": annee_d if chevauche else "",
                "mois_debut":  mois_d if chevauche else "",
                "employeur": m.group(5).strip(),
                "heures": m.group(6).replace(",", "."),
                "salaire": m.group(7).replace(",", "."),
            }
        return {"type": "AEM", "annee": annee, "mois": mois,
                "date_debut": "", "date_fin": "", "employeur": nom,
                "heures": "", "salaire": ""}

    # ── Sélection d'un contrat ───────────────────────────────────────────────

    def _on_select(self, _event=None):
        sel = self.tree.selection()
        if not sel:
            return

        if len(sel) > 1:
            # Sélection multiple : pas d'édition détail, juste la suppression groupée.
            for var in self._vars_form.values():
                var.set("")
            self._var_note.set("")
            self._chemin_ouvert = ""
            self._btn_save.config(state=tk.DISABLED)
            contrats_sel = [self._contrats[self._iid_index[i]] for i in sel
                            if self._iid_index.get(i) is not None]
            nb_prev = sum(1 for c in contrats_sel if c.get("previsionnel"))
            self._btn_delete.config(state=tk.NORMAL if nb_prev else tk.DISABLED)
            self._lbl_status.config(
                text=f"{len(sel)} éléments sélectionnés ({nb_prev} prévisionnel(s) "
                     "supprimable(s))")
            self._menu_ctx.entryconfig(0, state=tk.DISABLED)
            self._menu_ctx.entryconfig(1, state=tk.DISABLED)
            self._menu_ctx.entryconfig(6, state=tk.NORMAL if nb_prev else tk.DISABLED)
            return

        iid = sel[0]
        idx = self._iid_index.get(iid)
        if idx is None:
            return
        contrat = self._contrats[idx]
        info    = contrat["info"]
        self._chemin_ouvert = contrat.get("chemin", "")

        # Remplir le formulaire
        self._vars_form["type"].set(info.get("type", "AEM"))
        self._vars_form["annee"].set(info.get("annee", ""))
        self._vars_form["mois"].set(info.get("mois", ""))
        self._vars_form["employeur"].set(info.get("employeur", ""))
        self._vars_form["date_debut"].set(info.get("date_debut", ""))
        self._vars_form["date_fin"].set(info.get("date_fin", ""))
        self._vars_form["heures"].set(info.get("heures", ""))
        self._vars_form["salaire"].set(
            info.get("salaire", info.get("salaire_brut", "")))
        self._var_note.set(info.get("note", ""))

        self._btn_save.config(state=tk.NORMAL)
        is_prev = contrat.get("previsionnel", False)
        self._btn_delete.config(
            state=tk.NORMAL if is_prev else tk.DISABLED)
        self._lbl_status.config(text="")
        # Mettre à jour l'état des entrées du menu contextuel
        a_fichier = bool(self._chemin_ouvert and Path(self._chemin_ouvert).exists())
        self._menu_ctx.entryconfig(0, state=tk.NORMAL if a_fichier else tk.DISABLED)
        self._menu_ctx.entryconfig(1, state=tk.NORMAL if a_fichier else tk.DISABLED)
        self._menu_ctx.entryconfig(6, state=tk.NORMAL if is_prev else tk.DISABLED)

    def _vider_detail(self):
        for var in self._vars_form.values():
            var.set("")
        self._var_note.set("")
        self._chemin_ouvert = ""
        self._btn_save.config(state=tk.DISABLED)
        self._btn_delete.config(state=tk.DISABLED)
        self._lbl_status.config(text="")

    # ── Interactions liste ───────────────────────────────────────────────────

    def _on_double_clic(self, _event=None):
        if self._chemin_ouvert and Path(self._chemin_ouvert).exists():
            FenetreApercu(self, self._chemin_ouvert, 0, titre="Contrat AEM")

    def _on_clic_droit(self, event):
        iid = self.tree.identify_row(event.y)
        if iid and iid not in self.tree.selection():
            self.tree.selection_set(iid)
            self._on_select()
        try:
            self._menu_ctx.tk_popup(event.x_root, event.y_root)
        finally:
            self._menu_ctx.grab_release()

    def _ouvrir_pdf_fenetre(self, _event=None):
        if self._chemin_ouvert and Path(self._chemin_ouvert).exists():
            FenetreApercu(self, self._chemin_ouvert, 0, titre="Contrat AEM")

    def _ouvrir_dossier_explorateur(self):
        if not self._chemin_ouvert or not Path(self._chemin_ouvert).exists():
            return
        import subprocess
        subprocess.Popen(["explorer", "/select,", self._chemin_ouvert])

    def _dupliquer_contrat(self):
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        idx = self._iid_index.get(iid)
        if idx is None:
            return
        contrat = self._contrats[idx]
        info    = contrat["info"]

        dlg = _DialogueDupliquerContrat(self, info)
        self.wait_window(dlg)
        if not dlg.dates_choisies:
            return

        for d in dlg.dates_choisies:
            nouveau = dict(info)
            nouveau.pop("id", None)
            nouveau["date_debut"]    = d.strftime("%d")
            nouveau["date_fin"]      = d.strftime("%d")
            nouveau["annee"]         = d.strftime("%Y")
            nouveau["mois"]          = d.strftime("%m")
            nouveau["previsionnel"]  = True
            _ajouter_previsionnel_hist(nouveau)

        # Naviguer vers le mois du premier contrat créé
        first = dlg.dates_choisies[0]
        a, m = first.strftime("%Y"), first.strftime("%m")
        annees = list(self._cb_annee["values"])
        if a not in annees:
            annees.append(a); annees.sort()
            self._cb_annee["values"] = annees
        self._annee_var.set(a)
        self._on_annee_change()
        self._mois_var.set(f"{m} {self.MOIS_NOMS.get(m, m)}")
        self._actualiser_liste()
        self._lbl_status.config(
            text=f"✓ {len(dlg.dates_choisies)} contrat(s) créé(s).", fg="green")

    # ── Sauvegarde ───────────────────────────────────────────────────────────

    def _sauvegarder(self):
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        idx = self._iid_index.get(iid)
        if idx is None:
            return
        contrat = self._contrats[idx]

        info_nouv = {
            "type":       self._vars_form["type"].get().strip(),
            "annee":      self._vars_form["annee"].get().strip(),
            "mois":       self._vars_form["mois"].get().strip(),
            "employeur":  self._vars_form["employeur"].get().strip(),
            "date_debut": self._vars_form["date_debut"].get().strip(),
            "date_fin":   self._vars_form["date_fin"].get().strip(),
            "heures":     self._vars_form["heures"].get().strip(),
            "salaire":    self._vars_form["salaire"].get().strip(),
            "note":       self._var_note.get().strip(),
        }

        if contrat.get("previsionnel"):
            self._sauvegarder_previsionnel(contrat, info_nouv)
        else:
            self._sauvegarder_metadata_pdf(contrat, info_nouv)

    def _sauvegarder_metadata_pdf(self, contrat: dict, info: dict):
        chemin = contrat.get("chemin", "")
        if not chemin or not Path(chemin).exists():
            self._lbl_status.config(text="⚠ Fichier introuvable.", fg="red")
            return
        try:
            chemin_path = Path(chemin)
            # Normalise salaire key: ui uses 'salaire', classifier uses 'salaire_brut'
            info_clf = {
                "type":        info.get("type", ""),
                "annee":       info.get("annee", ""),
                "mois":        info.get("mois", ""),
                "employeur":   info.get("employeur", ""),
                "date_debut":  info.get("date_debut", ""),
                "date_fin":    info.get("date_fin", ""),
                "heures":      info.get("heures", ""),
                "salaire_brut": info.get("salaire_brut") or info.get("salaire", ""),
            }
            pdf_bytes = _injecter_metadata(chemin_path.read_bytes(), info_clf)
            nouveau_nom = construire_nom_fichier(info_clf)
            chemin_dest = chemin_path.parent / nouveau_nom

            if chemin_dest != chemin_path and chemin_dest.exists():
                self._lbl_status.config(
                    text="⚠ Un fichier avec ce nom existe déjà.", fg="orange")
                return

            chemin_path.write_bytes(pdf_bytes)
            if chemin_dest != chemin_path:
                chemin_path.replace(chemin_dest)
                contrat["chemin"] = str(chemin_dest)
                self._chemin_ouvert = str(chemin_dest)

            contrat["info"] = info
            self._lbl_status.config(text="✓ Métadonnées mises à jour.", fg="green")
            logger.info(f"[Historique] metadata updated: {chemin_dest}")
            self._actualiser_liste()
        except Exception as e:
            self._lbl_status.config(text=f"Erreur : {e}", fg="red")
            logger.error(f"[Historique] save error: {e}")

    def _sauvegarder_previsionnel(self, contrat: dict, info: dict):
        prev_id = contrat.get("id", "")
        info["id"] = prev_id
        info["previsionnel"] = True
        _supprimer_previsionnel_hist(prev_id)
        _ajouter_previsionnel_hist(info)
        contrat["info"] = info
        self._lbl_status.config(text="✓ Prévisionnel mis à jour.", fg="green")
        self._actualiser_liste()

    def _supprimer_previsionnel(self):
        sel = self.tree.selection()
        if not sel:
            return
        contrats = [self._contrats[self._iid_index[i]] for i in sel
                   if self._iid_index.get(i) is not None]
        a_supprimer = [c for c in contrats if c.get("previsionnel")]
        if not a_supprimer:
            return
        n = len(a_supprimer)
        question = ("Supprimer ce contrat prévisionnel ?" if n == 1 else
                    f"Supprimer ces {n} contrats prévisionnels ?")
        if not messagebox.askyesno("Supprimer", question):
            return
        for contrat in a_supprimer:
            _supprimer_previsionnel_hist(contrat.get("id", ""))
        self._actualiser_liste()

    # ── Import agenda Google (ICS) ───────────────────────────────────────────

    def _ouvrir_dialogue_agenda(self):
        dlg = _DialogueAgenda(self)
        self.wait_window(dlg)
        if dlg.a_importe:
            self._actualiser_liste()

    # ── Création contrat futur ───────────────────────────────────────────────

    def _creer_previsionnel(self):
        dlg = _DialogueContratFutur(self)
        self.wait_window(dlg)
        if dlg.resultat:
            info = dlg.resultat
            info["previsionnel"] = True
            _ajouter_previsionnel_hist(info)  # génère l'id automatiquement
            # Naviguer vers l'année/mois du nouveau contrat
            a, m = info.get("annee", ""), info.get("mois", "")
            if a:
                annees = list(self._cb_annee["values"])
                if a not in annees:
                    annees.append(a)
                    annees.sort()
                    self._cb_annee["values"] = annees
                self._annee_var.set(a)
                self._on_annee_change()
            if m:
                self._mois_var.set(f"{m} {self.MOIS_NOMS.get(m, m)}")
            self._actualiser_liste()

    # ── Rafraîchissement externe ─────────────────────────────────────────────

    def rafraichir(self):
        """Appelé depuis d'autres onglets après une classification."""
        annees = self._lister_annees()
        vals_actuels = list(self._cb_annee["values"])
        if set(annees) != set(vals_actuels):
            self._cb_annee["values"] = annees
        self._actualiser_liste()


class _DialogueDupliquerContrat(tk.Toplevel):
    """
    Calendrier multi-sélection pour dupliquer un contrat vers plusieurs dates.
    L'utilisateur clique les dates voulues, confirme — les dates cochées sont
    retournées dans self.dates_choisies (liste de datetime.date).
    """

    def __init__(self, parent, info_source: dict):
        super().__init__(parent)
        self.title("Dupliquer le contrat — choisir les dates")
        self.resizable(True, True)
        self.grab_set()
        self.transient(parent)
        self.dates_choisies: list = []
        self._info = info_source
        self._selections: set = set()   # datetime.date sélectionnées
        self._construire()

    def _construire(self):
        from datetime import date as _date
        try:
            from tkcalendar import Calendar as _Cal
            HAS_TKCAL = True
        except ImportError:
            HAS_TKCAL = False

        info = self._info
        # Mois de départ : celui du contrat source, ou mois courant
        try:
            annee = int(info.get("annee") or _date.today().year)
            mois  = int(info.get("mois")  or _date.today().month)
        except (ValueError, TypeError):
            annee, mois = _date.today().year, _date.today().month

        # En-tête récap du contrat source
        hdr = tk.LabelFrame(self,
                             text="  Contrat à dupliquer  ",
                             padx=10, pady=6)
        hdr.pack(fill=tk.X, padx=10, pady=(10, 4))
        recap = (
            f"Employeur : {info.get('employeur','—')}   |   "
            f"Heures : {info.get('heures','—')}h   |   "
            f"Salaire : {info.get('salaire','—')} €"
        )
        tk.Label(hdr, text=recap, font=("", 9)).pack(anchor="w")

        if HAS_TKCAL:
            # ── Calendrier tkcalendar ────────────────────────────────────────
            frame_cal = tk.Frame(self)
            frame_cal.pack(padx=10, pady=4)

            self._cal = _Cal(
                frame_cal,
                selectmode="day",
                year=annee, month=mois,
                locale="fr_FR",
                showweeknumbers=False,
                firstweekday="monday",
                font=("", 9),
                headersforeground="#1565C0",
            )
            self._cal.pack()
            self._cal.bind("<<CalendarSelected>>", self._on_day_click)
            self._cal.bind("<<CalendarMonth>>",    lambda e: self._redessiner_sel())

            tk.Label(self,
                     text="Cliquez les dates pour les sélectionner / désélectionner",
                     font=("", 8), fg="#555").pack()
        else:
            # ── Fallback : saisie manuelle si tkcalendar absent ──────────────
            tk.Label(self,
                     text="tkcalendar non disponible — saisissez les dates (YYYY-MM-DD)",
                     fg="orange").pack(padx=10, pady=4)
            self._txt_dates = scrolledtext.ScrolledText(self, height=6, width=30)
            self._txt_dates.pack(padx=10, pady=4)

        # ── Liste des dates sélectionnées ────────────────────────────────────
        frame_sel = tk.LabelFrame(self, text="  Dates sélectionnées  ",
                                  padx=6, pady=4)
        frame_sel.pack(fill=tk.X, padx=10, pady=4)

        self._lbl_sel = tk.Label(frame_sel, text="Aucune date sélectionnée",
                                  fg="#888", font=("", 9))
        self._lbl_sel.pack(anchor="w")

        # ── Boutons ──────────────────────────────────────────────────────────
        frame_btns = tk.Frame(self)
        frame_btns.pack(pady=(4, 10))

        tk.Button(frame_btns, text="🗑  Tout effacer",
                  command=self._tout_effacer,
                  width=14).pack(side=tk.LEFT, padx=6)
        tk.Button(frame_btns, text="✅  Créer les contrats",
                  bg="#1B5E20", fg="white", font=("", 9, "bold"),
                  command=self._valider,
                  width=18, pady=4).pack(side=tk.LEFT, padx=6)
        tk.Button(frame_btns, text="Annuler",
                  command=self.destroy,
                  width=10).pack(side=tk.LEFT, padx=6)

        self._has_tkcal = HAS_TKCAL

    def _on_day_click(self, _event=None):
        try:
            d = self._cal.selection_get()
        except Exception:
            return
        if d is None:
            return
        if d in self._selections:
            self._selections.discard(d)
        else:
            self._selections.add(d)
        self._redessiner_sel()
        self._maj_label()

    def _redessiner_sel(self):
        """Repeint les marqueurs sur le calendrier après changement de mois."""
        try:
            self._cal.calevent_remove("all")
            for d in self._selections:
                self._cal.calevent_create(d, "✓", "sel")
            self._cal.tag_config("sel", background="#1565C0", foreground="white")
        except Exception:
            pass

    def _maj_label(self):
        if not self._selections:
            self._lbl_sel.config(text="Aucune date sélectionnée", fg="#888")
            return
        dates_triees = sorted(self._selections)
        texte = "  |  ".join(d.strftime("%d/%m/%Y") for d in dates_triees)
        nb = len(dates_triees)
        self._lbl_sel.config(
            text=f"{nb} date(s) : {texte}", fg="#1B5E20")

    def _tout_effacer(self):
        self._selections.clear()
        if self._has_tkcal:
            try:
                self._cal.calevent_remove("all")
            except Exception:
                pass
        self._maj_label()

    def _valider(self):
        from datetime import date as _date

        if self._has_tkcal:
            if not self._selections:
                messagebox.showwarning("Aucune date",
                                       "Sélectionnez au moins une date.",
                                       parent=self)
                return
            self.dates_choisies = sorted(self._selections)
        else:
            # Fallback texte
            lignes = self._txt_dates.get("1.0", tk.END).strip().splitlines()
            dates = []
            for l in lignes:
                l = l.strip()
                if not l:
                    continue
                try:
                    dates.append(_date.fromisoformat(l))
                except ValueError:
                    messagebox.showwarning("Format invalide",
                                           f"Date invalide : {l}\nFormat attendu : YYYY-MM-DD",
                                           parent=self)
                    return
            if not dates:
                messagebox.showwarning("Aucune date",
                                       "Saisissez au moins une date.",
                                       parent=self)
                return
            self.dates_choisies = sorted(dates)

        self.destroy()


class _DialogueContratFutur(tk.Toplevel):
    """Dialogue de création d'un contrat prévisionnel."""

    MOIS_OPTIONS = [
        f"{m:02d} {n}" for m, n in [
            (1,"Janvier"),(2,"Février"),(3,"Mars"),(4,"Avril"),
            (5,"Mai"),(6,"Juin"),(7,"Juillet"),(8,"Août"),
            (9,"Septembre"),(10,"Octobre"),(11,"Novembre"),(12,"Décembre"),
        ]
    ]

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Nouveau contrat futur / prévisionnel")
        self.resizable(False, False)
        self.grab_set()
        self.resultat = None
        self._construire()
        self.transient(parent)

    def _construire(self):
        from config import charger_employeurs
        pad = {"padx": 8, "pady": 4}
        employeurs_connus = charger_employeurs()

        frame = tk.Frame(self, padx=16, pady=12)
        frame.pack(fill=tk.BOTH, expand=True)

        # employeur : combobox éditable avec la liste des employeurs connus
        champs = [
            ("employeur", "Employeur *",    employeurs_connus or None),
            ("annee",     "Année *",        None),
            ("mois_str",  "Mois *",         self.MOIS_OPTIONS),
            ("date_debut","Date début",     None),
            ("date_fin",  "Date fin",       None),
            ("heures",    "Heures prévues", None),
            ("salaire",   "Salaire estimé", None),
            ("note",      "Note",           None),
        ]
        self._vars: dict[str, tk.StringVar] = {}
        for r, (key, label, opts) in enumerate(champs):
            tk.Label(frame, text=label + " :", anchor="e",
                     width=16).grid(row=r, column=0, sticky="e", **pad)
            var = tk.StringVar()
            self._vars[key] = var
            if opts:
                w = ttk.Combobox(frame, textvariable=var,
                                 values=opts, width=20, state="normal")
            else:
                w = tk.Entry(frame, textvariable=var, width=22)
            w.grid(row=r, column=1, sticky="w", **pad)

        # Valeurs par défaut
        today = _date_today.today()
        self._vars["annee"].set(str(today.year))
        self._vars["mois_str"].set(
            f"{today.month:02d} {self.MOIS_OPTIONS[today.month - 1].split(' ', 1)[1]}")

        # Boutons
        btn_frame = tk.Frame(frame)
        btn_frame.grid(row=len(champs), column=0, columnspan=2, pady=(10, 0))
        tk.Button(btn_frame, text="Créer", bg="#1565C0", fg="white",
                  font=("", 9, "bold"), width=10,
                  command=self._valider).pack(side=tk.LEFT, padx=6)
        tk.Button(btn_frame, text="Annuler", width=10,
                  command=self.destroy).pack(side=tk.LEFT, padx=6)

    def _valider(self):
        employeur = self._vars["employeur"].get().strip()
        annee     = self._vars["annee"].get().strip()
        mois_str  = self._vars["mois_str"].get().strip()
        if not employeur or not annee or not mois_str:
            messagebox.showwarning("Champs manquants",
                                   "Employeur, Année et Mois sont obligatoires.",
                                   parent=self)
            return
        mois = mois_str.split(" ")[0].zfill(2)
        self.resultat = {
            "type":       "AEM",
            "annee":      annee,
            "mois":       mois,
            "employeur":  employeur,
            "date_debut": self._vars["date_debut"].get().strip(),
            "date_fin":   self._vars["date_fin"].get().strip(),
            "heures":     self._vars["heures"].get().strip(),
            "salaire":    self._vars["salaire"].get().strip(),
            "note":       self._vars["note"].get().strip(),
        }
        self.destroy()

    def _reset_dedup(self):
        commun._dedup_en_cours = False


class _DialogueAgenda(tk.Toplevel):
    """Configuration du lien agenda (ICS), des tags de repérage perso et des
    liaisons mot-clé → employeur/type, + lancement de l'import."""

    TYPES = ["AEM", "BP", "CS", "CT", "STC"]

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Import agenda Google")
        self.resizable(False, False)
        self.grab_set()
        self.a_importe = False
        self._cfg = charger_config_agenda()
        self._construire()
        self.transient(parent)

    def _construire(self):
        nb = ttk.Notebook(self)
        nb.pack(fill=tk.BOTH, expand=True, padx=6, pady=(8, 0))
        page_connexion = tk.Frame(nb)
        page_liaisons = tk.Frame(nb)
        page_heures = tk.Frame(nb)
        nb.add(page_connexion, text="  Connexion & tags  ")
        nb.add(page_liaisons, text="  Mots-clés → employeur  ")
        nb.add(page_heures, text="  Heures par employeur  ")

        # ── Connexion à Google Agenda ────────────────────────────────────────
        f_url = tk.LabelFrame(page_connexion, text="🔗 Connexion à Google Agenda",
                              padx=10, pady=8)
        f_url.pack(fill=tk.X, padx=10, pady=(10, 4))
        tk.Label(f_url, text="1. Sur calendar.google.com → ⚙ Paramètres → "
                 "\"Paramètres de mes agendas\".\n"
                 "2. Cliquez sur l'agenda à partager (dans la colonne de gauche).\n"
                 "3. Section \"Intégrer l'agenda\" → copiez l'\"Adresse secrète au "
                 "format iCal\" (se termine par .ics).\n"
                 "4. Collez-la ci-dessous puis cliquez sur Tester la connexion.",
                 wraplength=440, justify="left", fg="#555").pack(anchor="w")
        self._var_url = tk.StringVar(value=self._cfg.get("url_ics", ""))
        tk.Entry(f_url, textvariable=self._var_url, width=60).pack(
            fill=tk.X, pady=(6, 2))
        tk.Label(f_url, text="Exemple : https://calendar.google.com/calendar/ical/"
                 "florent.olivier.revol%40gmail.com/private-3f8a1c9d2e7b4f56/basic.ics",
                 font=("", 8), fg="#888", wraplength=440,
                 justify="left").pack(anchor="w", pady=(0, 2))
        self._lbl_statut_connexion = tk.Label(f_url, text="", fg="#555")
        self._lbl_statut_connexion.pack(anchor="w")
        tk.Button(f_url, text="🔌 Tester la connexion",
                  command=self._tester_connexion).pack(anchor="w", pady=(4, 0))

        # ── Tags de repérage perso ──────────────────────────────────────────
        f_tags = tk.LabelFrame(page_connexion,
                               text="Tags qui marquent un évènement de travail",
                               padx=10, pady=8)
        f_tags.pack(fill=tk.X, padx=10, pady=4)
        tk.Label(f_tags, text="Seuls les évènements dont le titre contient un de ces "
                 "tags seront pris en compte (le reste est ignoré). "
                 "Majuscules et petites fautes (lettre en trop/manquante/inversée, "
                 "ex. [TAFF], [tafa], [fol]) sont tolérées. "
                 "Ajoutez les vôtres, ce sont vos propres repères d'agenda.",
                 wraplength=440, justify="left", fg="#555").pack(anchor="w")

        ligne_tags = tk.Frame(f_tags)
        ligne_tags.pack(fill=tk.X, pady=(6, 0))
        self._liste_tags = tk.Listbox(ligne_tags, height=4, width=20)
        for tag in self._cfg.get("tags_travail", []):
            self._liste_tags.insert(tk.END, tag)
        self._liste_tags.pack(side=tk.LEFT)

        f_tags_btn = tk.Frame(ligne_tags)
        f_tags_btn.pack(side=tk.LEFT, padx=8, anchor="n")
        self._var_nouveau_tag = tk.StringVar()
        tk.Entry(f_tags_btn, textvariable=self._var_nouveau_tag,
                 width=14).pack(pady=(0, 4))
        tk.Button(f_tags_btn, text="+ Ajouter", command=self._ajouter_tag,
                  pady=1).pack(fill=tk.X, pady=(0, 2))
        tk.Button(f_tags_btn, text="− Retirer", command=self._retirer_tag,
                  pady=1).pack(fill=tk.X)

        # ── Liaisons mot-clé → employeur/type ───────────────────────────────
        f_liaisons = tk.LabelFrame(
            page_liaisons, text="Liaisons mot-clé du titre → employeur / type",
            padx=10, pady=8)
        f_liaisons.pack(fill=tk.BOTH, padx=10, pady=4)

        cols = ("mot_cle", "employeur", "type", "heures", "salaire")
        self._tree = ttk.Treeview(f_liaisons, columns=cols, show="headings",
                                   height=5, selectmode="browse")
        for cid, label, w in [("mot_cle", "Mot-clé", 110),
                               ("employeur", "Employeur", 160),
                               ("type", "Type", 50),
                               ("heures", "Heures", 60),
                               ("salaire", "Salaire brut", 80)]:
            self._tree.heading(cid, text=label)
            self._tree.column(cid, width=w, anchor="w")
        self._tree.pack(fill=tk.X)
        for liaison in self._cfg.get("liaisons", []):
            self._tree.insert("", tk.END, values=(
                liaison.get("mot_cle", ""), liaison.get("employeur", ""),
                liaison.get("type", "AEM"), liaison.get("heures", ""),
                liaison.get("salaire", "")))

        f_liaison_form = tk.Frame(f_liaisons)
        f_liaison_form.pack(fill=tk.X, pady=(6, 0))
        from config import charger_employeurs
        employeurs_connus = charger_employeurs()

        tk.Label(f_liaison_form, text="Mot-clé :").grid(row=0, column=0, padx=2)
        self._var_mot_cle = tk.StringVar()
        tk.Entry(f_liaison_form, textvariable=self._var_mot_cle,
                 width=14).grid(row=0, column=1, padx=2)

        tk.Label(f_liaison_form, text="Employeur :").grid(row=0, column=2, padx=2)
        self._var_employeur = tk.StringVar()
        ttk.Combobox(f_liaison_form, textvariable=self._var_employeur,
                     values=employeurs_connus, width=16).grid(row=0, column=3, padx=2)

        tk.Label(f_liaison_form, text="Type :").grid(row=0, column=4, padx=2)
        self._var_type = tk.StringVar(value="AEM")
        ttk.Combobox(f_liaison_form, textvariable=self._var_type,
                     values=self.TYPES, width=6,
                     state="readonly").grid(row=0, column=5, padx=2)

        tk.Label(f_liaison_form, text="Heures :").grid(row=1, column=0, padx=2, pady=(4, 0))
        self._var_heures = tk.StringVar()
        tk.Entry(f_liaison_form, textvariable=self._var_heures,
                 width=14).grid(row=1, column=1, padx=2, pady=(4, 0))

        tk.Label(f_liaison_form, text="Salaire brut :").grid(row=1, column=2, padx=2, pady=(4, 0))
        self._var_salaire = tk.StringVar()
        tk.Entry(f_liaison_form, textvariable=self._var_salaire,
                 width=16).grid(row=1, column=3, padx=2, pady=(4, 0))
        tk.Label(f_liaison_form, text="(optionnel — si le contrat est toujours "
                 "le même, l'import n'aura plus qu'à les copier)",
                 font=("", 8), fg="#888").grid(row=1, column=4, columnspan=2,
                                                sticky="w", pady=(4, 0))

        tk.Button(f_liaison_form, text="+ Ajouter", command=self._ajouter_liaison,
                  pady=1).grid(row=2, column=0, columnspan=2, pady=(6, 0))
        tk.Button(f_liaison_form, text="− Retirer la sélection",
                  command=self._retirer_liaison, pady=1).grid(
            row=2, column=2, columnspan=2, pady=(6, 0))

        # ── Heures type par employeur ───────────────────────────────────────
        f_heures = tk.LabelFrame(page_heures, text="Nombre d'heures type par employeur",
                                 padx=10, pady=8)
        f_heures.pack(fill=tk.BOTH, padx=10, pady=10)
        tk.Label(f_heures, text="Chaque contrat importé pour cet employeur reçoit "
                 "automatiquement ce nombre d'heures (ex. APT MUSIQUE & DEVELOPPEMENT : 10 h, "
                 "LR GROUP : 7 h). Priorité : heures de la liaison mot-clé, puis heures "
                 "de l'employeur, puis durée de l'évènement dans l'agenda.",
                 wraplength=440, justify="left", fg="#555").pack(anchor="w")

        self._tree_heures = ttk.Treeview(f_heures, columns=("employeur", "heures"),
                                         show="headings", height=8, selectmode="browse")
        self._tree_heures.heading("employeur", text="Employeur")
        self._tree_heures.heading("heures", text="Heures / contrat")
        self._tree_heures.column("employeur", width=300, anchor="w")
        self._tree_heures.column("heures", width=110, anchor="w")
        self._tree_heures.pack(fill=tk.X, pady=(8, 0))
        for emp, h in sorted((self._cfg.get("heures_employeurs") or {}).items()):
            self._tree_heures.insert("", tk.END, values=(emp, h))
        self._tree_heures.bind("<<TreeviewSelect>>", self._charger_heures_selection)

        f_form_h = tk.Frame(f_heures)
        f_form_h.pack(fill=tk.X, pady=(6, 0))
        tk.Label(f_form_h, text="Employeur :").grid(row=0, column=0, padx=2)
        self._var_emp_heures = tk.StringVar()
        ttk.Combobox(f_form_h, textvariable=self._var_emp_heures,
                     values=charger_employeurs(), width=30).grid(row=0, column=1, padx=2)
        tk.Label(f_form_h, text="Heures :").grid(row=0, column=2, padx=(8, 2))
        self._var_h_employeur = tk.StringVar()
        tk.Entry(f_form_h, textvariable=self._var_h_employeur,
                 width=8).grid(row=0, column=3, padx=2)
        tk.Button(f_form_h, text="+ Ajouter / modifier",
                  command=self._ajouter_heures_employeur,
                  pady=1).grid(row=1, column=0, columnspan=2, pady=(6, 0))
        tk.Button(f_form_h, text="− Retirer la sélection",
                  command=self._retirer_heures_employeur,
                  pady=1).grid(row=1, column=2, columnspan=2, pady=(6, 0))

        # ── Boutons bas ──────────────────────────────────────────────────────
        f_bas = tk.Frame(self, pady=10)
        f_bas.pack(fill=tk.X)
        tk.Button(f_bas, text="💾 Enregistrer", command=self._sauvegarder,
                  padx=10, pady=3).pack(side=tk.LEFT, padx=10)
        tk.Button(f_bas, text="📥 Enregistrer et importer maintenant",
                  bg="#00838F", fg="white", font=("", 9, "bold"),
                  command=self._importer, padx=10, pady=3).pack(side=tk.LEFT)
        tk.Button(f_bas, text="Fermer", command=self.destroy,
                  padx=10, pady=3).pack(side=tk.RIGHT, padx=10)

    def _tester_connexion(self):
        url = self._var_url.get().strip()
        if not url:
            messagebox.showwarning("Lien manquant", "Collez d'abord votre lien ICS.",
                                   parent=self)
            return
        self._lbl_statut_connexion.config(text="Connexion en cours...", fg="#555")
        self.update_idletasks()
        try:
            texte = telecharger_ics(url)
            nb = len(parser_ics(texte))
        except Exception as e:
            self._lbl_statut_connexion.config(
                text=f"❌ Échec de connexion : {e}", fg="#C62828")
            return
        self._lbl_statut_connexion.config(
            text=f"✅ Connecté — {nb} évènement(s) trouvé(s) dans l'agenda. "
                 "Comparaison avec vos prévisionnels...",
            fg="#2E7D32")
        self.update_idletasks()

        cfg = self._config_actuelle()
        cfg["url_ics"] = url
        try:
            rapport = importer_evenements(cfg, dry_run=True)
        except Exception as e:
            self._lbl_statut_connexion.config(
                text=f"⚠ Connecté, mais échec de la comparaison : {e}", fg="#C62828")
            return
        self._lbl_statut_connexion.config(
            text=f"✅ Connecté — {nb} évènement(s) dans l'agenda, "
                 f"{len(rapport['importes'])} nouveau(x) à importer depuis le mois en cours.",
            fg="#2E7D32")
        self._afficher_rapport(rapport, "Comparaison agenda ↔ prévisionnels")

    def _ajouter_tag(self):
        tag = self._var_nouveau_tag.get().strip()
        if not tag:
            return
        if tag not in self._liste_tags.get(0, tk.END):
            self._liste_tags.insert(tk.END, tag)
        self._var_nouveau_tag.set("")

    def _retirer_tag(self):
        sel = self._liste_tags.curselection()
        if sel:
            self._liste_tags.delete(sel[0])

    def _ajouter_liaison(self):
        mot_cle = self._var_mot_cle.get().strip()
        employeur = self._var_employeur.get().strip()
        type_ = self._var_type.get().strip() or "AEM"
        heures = self._var_heures.get().strip()
        salaire = self._var_salaire.get().strip()
        if not mot_cle or not employeur:
            messagebox.showwarning("Champs manquants",
                                   "Mot-clé et Employeur sont obligatoires.",
                                   parent=self)
            return
        self._tree.insert("", tk.END, values=(mot_cle, employeur, type_, heures, salaire))
        self._var_mot_cle.set("")
        self._var_employeur.set("")
        self._var_heures.set("")
        self._var_salaire.set("")

    def _retirer_liaison(self):
        sel = self._tree.selection()
        if sel:
            self._tree.delete(sel[0])

    def _charger_heures_selection(self, _event=None):
        sel = self._tree_heures.selection()
        if sel:
            emp, h = self._tree_heures.item(sel[0], "values")
            self._var_emp_heures.set(emp)
            self._var_h_employeur.set(h)

    def _ajouter_heures_employeur(self):
        emp = self._var_emp_heures.get().strip()
        heures = self._var_h_employeur.get().strip().replace(",", ".")
        try:
            valide = float(heures) > 0
        except ValueError:
            valide = False
        if not emp or not valide:
            messagebox.showwarning("Champs invalides",
                                   "Indiquez un employeur et un nombre d'heures (ex. 7 ou 10).",
                                   parent=self)
            return
        for iid in self._tree_heures.get_children():
            if self._tree_heures.item(iid, "values")[0].strip().lower() == emp.lower():
                self._tree_heures.delete(iid)
        self._tree_heures.insert("", tk.END, values=(emp, heures))
        self._var_emp_heures.set("")
        self._var_h_employeur.set("")

    def _retirer_heures_employeur(self):
        sel = self._tree_heures.selection()
        if sel:
            self._tree_heures.delete(sel[0])

    def _config_actuelle(self) -> dict:
        return {
            "url_ics": self._var_url.get().strip(),
            "tags_travail": list(self._liste_tags.get(0, tk.END)),
            "heures_employeurs": {
                v[0]: v[1] for v in (self._tree_heures.item(i, "values")
                                     for i in self._tree_heures.get_children())
            },
            "liaisons": [
                {"mot_cle": v[0], "employeur": v[1], "type": v[2],
                 "heures": v[3], "salaire": v[4]}
                for v in (self._tree.item(iid, "values") for iid in self._tree.get_children())
            ],
        }

    def _sauvegarder(self):
        sauvegarder_config_agenda(self._config_actuelle())
        messagebox.showinfo("Enregistré", "Configuration agenda enregistrée.",
                            parent=self)

    def _importer(self):
        cfg = self._config_actuelle()
        sauvegarder_config_agenda(cfg)
        if not cfg["url_ics"]:
            messagebox.showwarning("Lien manquant",
                                   "Renseignez d'abord le lien ICS de votre agenda.",
                                   parent=self)
            return
        try:
            rapport = importer_evenements(cfg)
        except Exception as e:
            messagebox.showerror("Erreur d'import",
                                 f"Impossible de lire l'agenda :\n{e}", parent=self)
            return

        self.a_importe = bool(rapport["importes"])
        self._afficher_rapport(rapport, "Résultat de l'import", cree=True)

    def _afficher_rapport(self, rapport: dict, titre_fenetre: str, cree: bool = False):
        verbe = "créé(s)" if cree else "à créer"
        lignes = [f"✅ {len(rapport['importes'])} contrat(s) prévisionnel(s) {verbe}."]
        for titre, date_iso, employeur in rapport["importes"]:
            lignes.append(f"   • {date_iso} — {employeur} ({titre})")
        if rapport["deja_existants"]:
            lignes.append(f"\nℹ {len(rapport['deja_existants'])} déjà présent(s) dans vos "
                          "prévisionnels, ignoré(s).")
        if rapport["ignores_sans_lien"]:
            lignes.append(f"\n⚠ {len(rapport['ignores_sans_lien'])} évènement(s) de travail "
                          "sans mot-clé correspondant (ajoutez une liaison) :")
            for titre, date_iso in rapport["ignores_sans_lien"]:
                lignes.append(f"   • {date_iso} — {titre}")
        messagebox.showinfo(titre_fenetre, "\n".join(lignes), parent=self)
