# -*- coding: utf-8 -*-
"""Tab 4 — Documents."""
import io
import re
import tkinter as tk
from tkinter import ttk
from datetime import date as _date_today
from pathlib import Path

from PIL import Image, ImageTk

import theme as TH
from config import MOIS_DOSSIERS

from ui.commun import _installer_tri, FenetreApercu, _parser_nom_doc
from ui.onglet_historique import OngletHistorique

# ---------------------------------------------------------------------------
# Onglet Documents — parcourir tous les documents d'un mois
# ---------------------------------------------------------------------------
class OngletDocuments(tk.Frame):
    """Liste tous les PDF classés d'un mois (tous types) avec aperçu intégré."""

    COL = [
        ("type",      "Type",      55),
        ("date",      "Date",      175),
        ("employeur", "Employeur", 120),
        ("fichier",   "Fichier",   260),
    ]

    def __init__(self, parent, cfg_getter):
        super().__init__(parent)
        self._cfg_getter = cfg_getter
        self._annee_var = tk.StringVar()
        self._mois_var = tk.StringVar()
        self._type_var = tk.StringVar(value="Tous")
        self._docs: list = []
        self._iid_docs: dict = {}
        self._chemin_courant = ""
        self._nb_pages = 0
        self._page = 0
        self._photo = None
        self._construire()
        self._init_navigation()

    # ── Construction UI ─────────────────────────────────────────────────────

    def _construire(self):
        page = tk.Frame(self, bg=TH.SURFACE)
        page.pack(fill=tk.BOTH, expand=True, padx=32, pady=(22, 16))

        entete, _sous, actions = TH.entete_page(
            page, "Mes documents", "Tous les PDF classés d'un mois, avec aperçu.")
        entete.pack(fill=tk.X)
        TH.Bouton(actions, "Ouvrir le dossier du mois", self._ouvrir_dossier_mois).pack(
            side=tk.RIGHT)

        nav = tk.Frame(page, bg=TH.SURFACE)
        nav.pack(fill=tk.X, pady=(16, 12))
        TH.Bouton(nav, "◀", lambda: self._naviguer(-1), largeur=38).pack(side=tk.LEFT)
        self._cb_mois = ttk.Combobox(
            nav, textvariable=self._mois_var, width=14, state="readonly",
            values=[f"{m} {n}" for m, n in OngletHistorique.MOIS_LABELS])
        self._cb_mois.pack(side=tk.LEFT, padx=(8, 6))
        self._cb_mois.bind("<<ComboboxSelected>>", lambda e: self._actualiser())
        self._cb_annee = ttk.Combobox(nav, textvariable=self._annee_var,
                                      width=7, state="readonly")
        self._cb_annee.pack(side=tk.LEFT, padx=(0, 8))
        self._cb_annee.bind("<<ComboboxSelected>>", lambda e: self._actualiser())
        TH.Bouton(nav, "▶", lambda: self._naviguer(+1), largeur=38).pack(side=tk.LEFT)

        TH.libelle(nav, "Type", "secondaire").pack(side=tk.LEFT, padx=(20, 6))
        cb_type = ttk.Combobox(nav, textvariable=self._type_var, width=8,
                               state="readonly",
                               values=["Tous", "AEM", "BP", "CS", "CT", "STC", "INCONNU"])
        cb_type.pack(side=tk.LEFT)
        cb_type.bind("<<ComboboxSelected>>", lambda e: self._actualiser())
        TH.Bouton(nav, "Actualiser", self._actualiser).pack(side=tk.RIGHT)

        corps = tk.Frame(page, bg=TH.SURFACE)
        corps.pack(fill=tk.BOTH, expand=True)
        corps.grid_columnconfigure(0, weight=3, uniform="corps")
        corps.grid_columnconfigure(1, weight=2, uniform="corps")
        corps.grid_rowconfigure(0, weight=1)

        carte_liste = TH.Carte(corps, padding=14)
        carte_liste.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        frame_liste = carte_liste.inner
        TH.libelle(frame_liste, "Documents du mois", "gras").pack(anchor="w", pady=(0, 8))
        zone_tree = tk.Frame(frame_liste, bg=TH.CARD)
        zone_tree.pack(fill=tk.BOTH, expand=True)
        cols = [c[0] for c in self.COL]
        self.tree = ttk.Treeview(zone_tree, columns=cols, show="headings",
                                 selectmode="browse", height=16)
        for cid, label, w in self.COL:
            self.tree.heading(cid, text=label)
            self.tree.column(cid, width=w, minwidth=40, anchor="w")
        sb = ttk.Scrollbar(zone_tree, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.pack(fill=tk.BOTH, expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._on_select())
        self.tree.bind("<Double-Button-1>", lambda e: self._ouvrir_apercu_plein())
        self._tri = _installer_tri(self.tree, cols)
        self._lbl_pied = TH.libelle(frame_liste, "", "petit", anchor="w")
        self._lbl_pied.pack(anchor="w", pady=(8, 0))

        carte_prev = TH.Carte(corps, padding=14)
        carte_prev.grid(row=0, column=1, sticky="nsew")
        frame_prev = carte_prev.inner
        barre = tk.Frame(frame_prev, bg=TH.CARD)
        barre.pack(fill=tk.X, pady=(0, 8))
        TH.Bouton(barre, "◀", lambda: self._changer_page(-1), largeur=38,
                  hauteur=30).pack(side=tk.LEFT)
        self._lbl_page = TH.libelle(barre, "", "secondaire", width=12)
        self._lbl_page.pack(side=tk.LEFT)
        TH.Bouton(barre, "▶", lambda: self._changer_page(+1), largeur=38,
                  hauteur=30).pack(side=tk.LEFT)
        TH.Bouton(barre, "Ouvrir", self._ouvrir_externe, hauteur=30).pack(side=tk.RIGHT)
        TH.Bouton(barre, "Plein écran", self._ouvrir_apercu_plein, hauteur=30).pack(
            side=tk.RIGHT, padx=(0, 8))

        self._canvas = tk.Canvas(frame_prev, bg=TH.SURFACE_SUBTLE, highlightthickness=0,
                                 height=420)
        self._canvas.pack(fill=tk.BOTH, expand=True)
        self._canvas.bind("<Configure>", lambda e: self._afficher_page())

    # ── Navigation ──────────────────────────────────────────────────────────

    def _init_navigation(self):
        annees = self._lister_annees()
        self._cb_annee["values"] = annees
        if not annees:
            return
        courante = str(_date_today.today().year)
        self._annee_var.set(courante if courante in annees else annees[-1])
        self._mois_var.set(
            f"{_date_today.today().month:02d} "
            f"{OngletHistorique.MOIS_NOMS[f'{_date_today.today().month:02d}']}")

    def _lister_annees(self) -> list:
        base = Path(self._cfg_getter().get("dossier_base", ""))
        if not base.is_dir():
            return []
        return sorted(d.name for d in base.iterdir()
                      if d.is_dir() and re.fullmatch(r"\d{4}", d.name))

    def _mois_num(self) -> str:
        val = self._mois_var.get()
        return val.split(" ")[0] if val else ""

    def _naviguer(self, delta: int):
        annee, mois = self._annee_var.get(), self._mois_num()
        if not annee or mois not in OngletHistorique.MOIS_NUM:
            return
        idx = OngletHistorique.MOIS_NUM.index(mois) + delta
        annee_n = int(annee)
        if idx < 0:
            idx, annee_n = 11, annee_n - 1
        elif idx > 11:
            idx, annee_n = 0, annee_n + 1
        m = OngletHistorique.MOIS_NUM[idx]
        valeurs = list(self._cb_annee["values"])
        if str(annee_n) not in valeurs:
            valeurs = sorted(valeurs + [str(annee_n)])
            self._cb_annee["values"] = valeurs
        self._annee_var.set(str(annee_n))
        self._mois_var.set(f"{m} {OngletHistorique.MOIS_NOMS[m]}")
        self._actualiser()

    # ── Données ─────────────────────────────────────────────────────────────

    def _dossier_mois(self) -> Path | None:
        base = self._cfg_getter().get("dossier_base", "")
        annee, mois = self._annee_var.get(), self._mois_num()
        nom_mois = MOIS_DOSSIERS.get(mois, "")
        if not base or not annee or not nom_mois:
            return None
        return Path(base) / annee / nom_mois

    def actualiser(self):
        self._cb_annee["values"] = self._lister_annees()
        if not self._annee_var.get() and self._cb_annee["values"]:
            self._init_navigation()
        self._actualiser()

    def _actualiser(self):
        self.tree.delete(*self.tree.get_children())
        self._iid_docs = {}
        self._docs = []
        self._vider_apercu()

        dossier = self._dossier_mois()
        if dossier is None or not dossier.is_dir():
            self._lbl_pied.config(text="Aucun dossier pour ce mois.")
            return

        filtre = self._type_var.get()
        for sous in sorted(p for p in dossier.iterdir() if p.is_dir()):
            if filtre != "Tous" and sous.name.upper() != filtre:
                continue
            for pdf in sorted(sous.glob("*.pdf")):
                info = _parser_nom_doc(pdf.name) or {}
                dd, df = info.get("date_debut", ""), info.get("date_fin", "")
                date_txt = f"{dd} → {df}" if df and df != dd else dd
                self._docs.append({
                    "chemin": str(pdf), "type": sous.name.upper(),
                    "date": date_txt, "employeur": info.get("employeur", ""),
                    "fichier": pdf.name,
                })
        self._docs.sort(key=lambda d: (d["date"], d["type"], d["fichier"]))
        for d in self._docs:
            iid = self.tree.insert("", tk.END, values=(
                d["type"], d["date"], d["employeur"], d["fichier"]))
            self._iid_docs[iid] = d
        self._lbl_pied.config(text=f"{len(self._docs)} document(s)")

    # ── Aperçu ──────────────────────────────────────────────────────────────

    def _doc_selectionne(self):
        sel = self.tree.selection()
        return self._iid_docs.get(sel[0]) if sel else None

    def _vider_apercu(self):
        self._chemin_courant = ""
        self._nb_pages = 0
        self._page = 0
        self._photo = None
        self._canvas.delete("all")
        self._lbl_page.config(text="")

    def _on_select(self):
        doc = self._doc_selectionne()
        if not doc:
            return
        self._chemin_courant = doc["chemin"]
        self._page = 0
        try:
            import fitz
            with fitz.open(self._chemin_courant) as pdf:
                self._nb_pages = len(pdf)
        except Exception:
            self._nb_pages = 0
        self._afficher_page()

    def _changer_page(self, delta: int):
        if not self._nb_pages:
            return
        self._page = max(0, min(self._nb_pages - 1, self._page + delta))
        self._afficher_page()

    def _afficher_page(self):
        self._canvas.delete("all")
        if not self._chemin_courant or not self._nb_pages:
            return
        cw = self._canvas.winfo_width()
        if cw < 50:
            return
        try:
            import fitz
            with fitz.open(self._chemin_courant) as pdf:
                page = pdf[self._page]
                zoom = max(0.3, (cw - 10) / page.rect.width)
                pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
        except Exception as e:
            self._canvas.create_text(10, 10, anchor="nw",
                                     text=f"Erreur aperçu : {e}", fill=TH.TEXT_PRIMARY)
            return
        self._photo = ImageTk.PhotoImage(img)
        self._canvas.create_image(5, 5, anchor="nw", image=self._photo)
        self._canvas.configure(scrollregion=(0, 0, img.width + 10, img.height + 10))
        self._lbl_page.config(text=f"Page {self._page + 1} / {self._nb_pages}")

    # ── Actions ─────────────────────────────────────────────────────────────

    def _ouvrir_apercu_plein(self):
        if self._chemin_courant and Path(self._chemin_courant).exists():
            FenetreApercu(self, self._chemin_courant, self._page, titre="Document")

    def _ouvrir_externe(self):
        import os
        if self._chemin_courant and Path(self._chemin_courant).exists():
            os.startfile(self._chemin_courant)

    def _ouvrir_dossier_mois(self):
        import os
        dossier = self._dossier_mois()
        if dossier and dossier.is_dir():
            os.startfile(str(dossier))
