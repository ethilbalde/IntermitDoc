# -*- coding: utf-8 -*-
"""Tab 1 — Classer des PDF: page table and analysis dialogs."""
import io
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path

from PIL import Image, ImageTk

from config import (
    TYPES_DOCUMENTS,
    MOIS_DOSSIERS,
    charger_employeurs,
    sauvegarder_employeurs,
)
from classifier import construire_nom_fichier
import theme as TH

from ui.commun import (
    COULEURS_CONFIANCE,
    COULEUR_OK,
    COULEUR_ERR,
    _installer_tri,
    FenetreApercu,
)

# ---------------------------------------------------------------------------
# Dialogue doublon
# ---------------------------------------------------------------------------
class DialogueDoublon(tk.Toplevel):
    """Affiche deux pages ayant le meme nom prevu et demande laquelle conserver."""

    def __init__(self, parent, ligne1, ligne2, nom_fichier: str):
        super().__init__(parent)
        self.title("Doublon detecte")
        self.resizable(False, False)
        self.ligne1 = ligne1
        self.ligne2 = ligne2
        self.choix  = "les_deux"
        self._photos = []
        self._construire(nom_fichier)
        self.grab_set()
        self.focus_set()

    def _construire(self, nom_fichier):
        tk.Label(self, text="Doublon detecte — meme nom de fichier prevu :",
                 font=("", 11, "bold"), fg="#D32F2F").pack(pady=(12, 4))
        tk.Label(self, text=nom_fichier, font=("Consolas", 9), fg="#1565C0",
                 wraplength=500).pack(pady=(0, 10))

        frame = tk.Frame(self)
        frame.pack(padx=16, pady=4)

        for col, ligne in enumerate([self.ligne1, self.ligne2]):
            f = tk.LabelFrame(frame, text=f"Page {ligne.numero}", padx=8, pady=8)
            f.grid(row=0, column=col, padx=12)
            if ligne.miniature_bytes:
                try:
                    img = Image.open(io.BytesIO(ligne.miniature_bytes))
                    img.thumbnail((180, 250))
                    photo = ImageTk.PhotoImage(img)
                    self._photos.append(photo)
                    lbl = tk.Label(f, image=photo, cursor="hand2")
                    lbl.pack()
                    lbl.bind("<Button-1>", lambda e, l=ligne: FenetreApercu(
                        self, l.info_page["chemin_source"],
                        l.info_page["numero"], f"Page {l.numero}"
                    ))
                    tk.Label(f, text="Cliquer pour agrandir",
                             font=("", 8), fg="#666").pack()
                except Exception:
                    tk.Label(f, text="(pas d'apercu)").pack()
            nom_src = Path(ligne.info_page.get("chemin_source", "")).name
            tk.Label(f, text=nom_src, font=("", 8), fg="#444",
                     wraplength=180).pack(pady=(4, 0))

        frame_btn = tk.Frame(self, pady=12)
        frame_btn.pack()
        tk.Button(frame_btn, text=f"Garder page {self.ligne1.numero}",
                  command=lambda: self._choisir("page1"),
                  bg="#1976D2", fg="white", padx=10, pady=6).pack(side=tk.LEFT, padx=6)
        tk.Button(frame_btn, text=f"Garder page {self.ligne2.numero}",
                  command=lambda: self._choisir("page2"),
                  bg="#1976D2", fg="white", padx=10, pady=6).pack(side=tk.LEFT, padx=6)
        tk.Button(frame_btn, text="Garder les deux",
                  command=lambda: self._choisir("les_deux"),
                  bg="#388E3C", fg="white", padx=10, pady=6).pack(side=tk.LEFT, padx=6)

    def _choisir(self, choix):
        self.choix = choix
        self.destroy()


# ---------------------------------------------------------------------------
# Dialogue document deja traite
# ---------------------------------------------------------------------------
class DialogueDejaTraite(tk.Toplevel):
    """Propose 4 actions quand IntermitDoc reconnait un document deja classe."""

    CHOIX_LABELS = [
        ("ignorer",  "Ignorer",           "#757575", "Ne pas retraiter ce document."),
        ("retraiter","Retraiter (analyse)","#1976D2", "Relancer l'analyse IA complète."),
        ("voir",     "Voir où classé",    "#388E3C", "Ouvrir le dossier de destination."),
        ("reclasser","Classer à nouveau", "#F57C00", "Copier sans relancer l'analyse."),
    ]

    def __init__(self, parent, chemin_source: str, info_traite: dict):
        super().__init__(parent)
        self.title("Document déjà traité")
        self.resizable(False, False)
        self.choix = "ignorer"
        self._construire(chemin_source, info_traite)
        self.grab_set()
        self.focus_set()

    def _construire(self, chemin_source: str, info_traite: dict):
        tk.Label(self, text="Ce document a déjà été traité par IntermitDoc :",
                 font=("", 11, "bold"), fg="#E65100").pack(pady=(14, 4))

        nom = Path(chemin_source).name
        tk.Label(self, text=nom, font=("Consolas", 9), fg="#1565C0",
                 wraplength=480).pack(pady=(0, 6))

        # Infos du traitement précédent
        frame_info = tk.Frame(self, relief=tk.GROOVE, bd=1)
        frame_info.pack(padx=16, pady=4, fill=tk.X)
        infos = [
            ("Traité le",    info_traite.get("date_traitement", "?")),
            ("Type",         info_traite.get("type", "?")),
            ("Employeur",    info_traite.get("employeur", "?")),
            ("Classé dans",  info_traite.get("chemin_destination", "?")),
        ]
        for label, valeur in infos:
            row = tk.Frame(frame_info)
            row.pack(fill=tk.X, padx=8, pady=2)
            tk.Label(row, text=f"{label} :", width=12, anchor="e",
                     font=("", 9, "bold")).pack(side=tk.LEFT)
            tk.Label(row, text=str(valeur), anchor="w", font=("", 9),
                     fg="#333", wraplength=380).pack(side=tk.LEFT, fill=tk.X)

        frame_btn = tk.Frame(self, pady=14)
        frame_btn.pack()
        for val, texte, couleur, _ in self.CHOIX_LABELS:
            tk.Button(frame_btn, text=texte,
                      command=lambda v=val: self._choisir(v),
                      bg=couleur, fg="white", padx=8, pady=6,
                      relief=tk.FLAT).pack(side=tk.LEFT, padx=6)

    def _choisir(self, choix):
        self.choix = choix
        self.destroy()


# ---------------------------------------------------------------------------
# Dialogue d'edition
# ---------------------------------------------------------------------------
class DialogueEdition(tk.Toplevel):

    NOMS_MOIS = {v: k for k, v in MOIS_DOSSIERS.items()}
    LISTE_MOIS = [
        "01 - Janvier", "02 - Fevrier", "03 - Mars",    "04 - Avril",
        "05 - Mai",     "06 - Juin",    "07 - Juillet",  "08 - Aout",
        "09 - Septembre","10 - Octobre","11 - Novembre", "12 - Decembre",
    ]

    def __init__(self, parent, ligne, callback_maj):
        super().__init__(parent)
        self.title(f"Edition -- Page {ligne.numero}")
        self.resizable(False, False)
        self.ligne        = ligne
        self.callback_maj = callback_maj
        self._valide      = False
        self._construire()
        self.grab_set()
        self.focus_set()

    def _construire(self):
        # ── Left panel: PDF preview ──────────────────────────────────────────
        frame_gauche = tk.LabelFrame(self, text="  Aperçu  ", padx=4, pady=4)
        frame_gauche.grid(row=0, column=0, padx=10, pady=10, sticky="n")

        if self.ligne.miniature_bytes:
            try:
                img = Image.open(io.BytesIO(self.ligne.miniature_bytes))
                img.thumbnail((200, 280))
                self._photo = ImageTk.PhotoImage(img)
                lbl = tk.Label(frame_gauche, image=self._photo, cursor="hand2")
                lbl.pack()
                lbl.bind("<Button-1>", lambda e: FenetreApercu(
                    self,
                    self.ligne.info_page["chemin_source"],
                    self.ligne.info_page["numero"],
                    f"Page {self.ligne.numero}"
                ))
                tk.Label(frame_gauche, text="Cliquer pour agrandir",
                         font=TH.FONT_SMALL, fg=TH.TEXT_MUTED).pack()
            except Exception:
                tk.Label(frame_gauche, text="(pas d'aperçu)").pack()

        # ── Right panel: form ────────────────────────────────────────────────
        frame_form = tk.LabelFrame(self, text="  Informations du document  ",
                                   padx=12, pady=8)
        frame_form.grid(row=0, column=1, padx=10, pady=10, sticky="nsew")

        a   = self.ligne.analyse
        row = 0

        # Type
        tk.Label(frame_form, text="Type :", anchor="w",
                 font=TH.FONT_BASE).grid(row=row, column=0, sticky="w", pady=3)
        self.var_type = tk.StringVar(value=a.get("type", "INCONNU"))
        cb_type = ttk.Combobox(frame_form, textvariable=self.var_type,
                               values=TYPES_DOCUMENTS, state="readonly", width=12)
        cb_type.grid(row=row, column=1, sticky="w", padx=6, pady=3)

        # Confidence badge next to type
        conf   = a.get("confiance", 0)
        if conf >= 0.8:
            conf_txt, conf_fg = f"Confiance : {conf:.0%}  ✓ élevée", TH.SUCCESS
        elif conf >= 0.5:
            conf_txt, conf_fg = f"Confiance : {conf:.0%}  ~ moyenne", TH.WARNING_MED
        else:
            conf_txt, conf_fg = (f"Confiance : {conf:.0%}  ✗ basse", TH.DANGER) if conf else ("", TH.TEXT_MUTED)
        if conf_txt:
            tk.Label(frame_form, text=conf_txt, font=TH.FONT_SMALL,
                     fg=conf_fg).grid(row=row, column=2, sticky="w", padx=4)
        row += 1

        # Annee
        tk.Label(frame_form, text="Année (YYYY) :", anchor="w",
                 font=TH.FONT_BASE).grid(row=row, column=0, sticky="w", pady=3)
        self.var_annee = tk.StringVar(value=a.get("annee", ""))
        tk.Entry(frame_form, textvariable=self.var_annee, width=8).grid(
            row=row, column=1, sticky="w", padx=6, pady=3)
        row += 1

        # Mois
        tk.Label(frame_form, text="Mois :", anchor="w",
                 font=TH.FONT_BASE).grid(row=row, column=0, sticky="w", pady=3)
        mois_val   = a.get("mois", "")
        mois_label = next((m for m in self.LISTE_MOIS if m.startswith(mois_val)), self.LISTE_MOIS[0])
        self.var_mois = tk.StringVar(value=mois_label)
        ttk.Combobox(frame_form, textvariable=self.var_mois,
                     values=self.LISTE_MOIS, state="readonly", width=18).grid(
            row=row, column=1, sticky="w", padx=6, pady=3)
        row += 1

        # Date debut
        tk.Label(frame_form, text="Date début (JJ) :", anchor="w",
                 font=TH.FONT_BASE).grid(row=row, column=0, sticky="w", pady=3)
        self.var_debut = tk.StringVar(value=a.get("date_debut", ""))
        tk.Entry(frame_form, textvariable=self.var_debut, width=5).grid(
            row=row, column=1, sticky="w", padx=6, pady=3)
        row += 1

        # Date fin
        tk.Label(frame_form, text="Date fin (JJ) :", anchor="w",
                 font=TH.FONT_BASE).grid(row=row, column=0, sticky="w", pady=3)
        self.var_fin = tk.StringVar(value=a.get("date_fin", ""))
        tk.Entry(frame_form, textvariable=self.var_fin, width=5).grid(
            row=row, column=1, sticky="w", padx=6, pady=3)
        row += 1

        # Employeur
        tk.Label(frame_form, text="Employeur :", anchor="w",
                 font=TH.FONT_BASE).grid(row=row, column=0, sticky="w", pady=3)
        self.var_employeur = tk.StringVar(value=a.get("employeur", ""))
        frame_emp = tk.Frame(frame_form)
        frame_emp.grid(row=row, column=1, columnspan=2, sticky="w", padx=6, pady=3)
        self._employeurs_liste = charger_employeurs()
        self._cb_employeur = ttk.Combobox(
            frame_emp, textvariable=self.var_employeur,
            values=self._employeurs_liste, width=30)
        self._cb_employeur.pack(side=tk.LEFT)
        tk.Button(frame_emp, text="+ Ajouter", width=9, padx=0,
                  command=self._ajouter_employeur,
                  font=TH.FONT_SMALL).pack(side=tk.LEFT, padx=(4, 0))
        row += 1

        # ── AEM-only section (progressive disclosure) ────────────────────────
        # Separator + label visible only when type == AEM
        self._sep_aem = ttk.Separator(frame_form, orient=tk.HORIZONTAL)
        self._sep_aem.grid(row=row, column=0, columnspan=3, sticky="ew", pady=(8, 2))
        row += 1

        self._lbl_aem_section = tk.Label(
            frame_form,
            text="Champs spécifiques AEM",
            font=TH.FONT_SMALL,
            fg=TH.TEXT_MUTED,
            anchor="w",
        )
        self._lbl_aem_section.grid(row=row, column=0, columnspan=3,
                                   sticky="w", padx=2, pady=(0, 4))
        row += 1

        # Heures
        self._lbl_heures = tk.Label(frame_form, text="Heures :", anchor="w",
                                    font=TH.FONT_BASE)
        self._lbl_heures.grid(row=row, column=0, sticky="w", pady=3)
        self.var_heures = tk.StringVar(value=a.get("heures", ""))
        self.entry_heures = tk.Entry(frame_form, textvariable=self.var_heures, width=10)
        self.entry_heures.grid(row=row, column=1, sticky="w", padx=6, pady=3)
        tk.Label(frame_form, text="h", font=TH.FONT_BASE,
                 fg=TH.TEXT_SECONDARY).grid(row=row, column=2, sticky="w")
        self.var_heures.trace_add("write", lambda *_: self.entry_heures.config(bg="white"))
        self._row_heures = row
        row += 1

        # Salaire brut
        self._lbl_salaire = tk.Label(frame_form, text="Salaire brut :", anchor="w",
                                     font=TH.FONT_BASE)
        self._lbl_salaire.grid(row=row, column=0, sticky="w", pady=3)
        self.var_salaire = tk.StringVar(value=a.get("salaire_brut", ""))
        self.entry_salaire = tk.Entry(frame_form, textvariable=self.var_salaire, width=12)
        self.entry_salaire.grid(row=row, column=1, sticky="w", padx=6, pady=3)
        tk.Label(frame_form, text="EUR", font=TH.FONT_BASE,
                 fg=TH.TEXT_SECONDARY).grid(row=row, column=2, sticky="w")
        self.var_salaire.trace_add("write", lambda *_: self.entry_salaire.config(bg="white"))
        self._row_salaire = row
        row += 1

        # ── File name preview ────────────────────────────────────────────────
        ttk.Separator(frame_form, orient=tk.HORIZONTAL).grid(
            row=row, column=0, columnspan=3, sticky="ew", pady=(8, 4))
        row += 1

        tk.Label(frame_form, text="Nom prévu :", anchor="w",
                 font=TH.FONT_BASE).grid(row=row, column=0, sticky="w", pady=4)
        self.lbl_nom = tk.Label(
            frame_form,
            text=self.ligne.nom_fichier_prevu(),
            font=TH.FONT_MONO,
            fg=TH.PRIMARY_DARK,
            wraplength=380,
            justify="left",
        )
        self.lbl_nom.grid(row=row, column=1, columnspan=2, sticky="w", padx=6)
        row += 1

        # Wire all vars to live-update the filename preview
        for var in (self.var_type, self.var_annee, self.var_mois,
                    self.var_debut, self.var_fin, self.var_employeur,
                    self.var_heures, self.var_salaire):
            var.trace_add("write", self._maj_nom_prevu)

        # Wire type change to show/hide AEM section
        self.var_type.trace_add("write", self._on_type_change)
        self._on_type_change()   # apply initial state

        # ── Action buttons ───────────────────────────────────────────────────
        ttk.Separator(frame_form, orient=tk.HORIZONTAL).grid(
            row=row, column=0, columnspan=3, sticky="ew", pady=6)
        row += 1

        frame_btn = tk.Frame(frame_form)
        frame_btn.grid(row=row, column=0, columnspan=3, pady=4)

        tk.Button(
            frame_btn,
            text="Enregistrer et classifier",
            command=self._enregistrer_et_classifier,
            bg=TH.BTN_SUCCESS[0], fg=TH.BTN_SUCCESS[1],
            padx=10, pady=4,
            font=TH.FONT_LABEL,
            relief=tk.FLAT, cursor="hand2",
        ).pack(side=tk.LEFT, padx=4)

        tk.Button(
            frame_btn,
            text="Enregistrer seulement",
            command=self._enregistrer,
            bg=TH.BTN_PRIMARY[0], fg=TH.BTN_PRIMARY[1],
            padx=10, pady=4,
            relief=tk.FLAT, cursor="hand2",
        ).pack(side=tk.LEFT, padx=4)

        tk.Button(
            frame_btn,
            text="Annuler",
            command=self.destroy,
            padx=10, pady=4,
            relief=tk.FLAT, cursor="hand2",
        ).pack(side=tk.LEFT, padx=4)

    def _on_type_change(self, *_):
        """Show AEM-specific fields only when type == AEM (progressive disclosure)."""
        is_aem = self.var_type.get() == "AEM"
        state  = tk.NORMAL if is_aem else tk.DISABLED

        for widget in (self._lbl_aem_section, self._sep_aem,
                       self._lbl_heures, self.entry_heures,
                       self._lbl_salaire, self.entry_salaire):
            try:
                widget.config(state=state)
            except tk.TclError:
                # ttk.Separator does not accept state= kwarg
                pass

        # Visual hint: dim the label when inactive
        dim_color = TH.TEXT_MUTED if not is_aem else TH.TEXT_PRIMARY
        self._lbl_aem_section.config(
            fg=TH.PRIMARY_DARK if is_aem else TH.TEXT_MUTED,
            text="Champs spécifiques AEM" if is_aem else "Champs AEM (non applicable pour ce type)",
        )
        self._lbl_heures.config(fg=dim_color)
        self._lbl_salaire.config(fg=dim_color)

    def _ajouter_employeur(self):
        """Ajoute un nouvel employeur à la liste après confirmation."""
        nom = self.var_employeur.get().strip()
        if not nom:
            messagebox.showinfo("Saisir un nom",
                "Tapez d'abord le nom de l'employeur dans le champ,\n"
                "puis cliquez ➕ pour l'enregistrer.", parent=self)
            return
        if nom in self._employeurs_liste:
            messagebox.showinfo("Déjà enregistré",
                f'"{nom}" est déjà dans la liste des employeurs.', parent=self)
            return
        if messagebox.askyesno("Ajouter un employeur",
                f'Ajouter "{nom}" à la liste des employeurs ?', parent=self):
            self._employeurs_liste.append(nom)
            self._employeurs_liste.sort()
            sauvegarder_employeurs(self._employeurs_liste)
            self._cb_employeur["values"] = self._employeurs_liste
            messagebox.showinfo("Enregistré",
                f'"{nom}" ajouté à la liste des employeurs.', parent=self)

    def _lire_mois(self) -> str:
        return self.var_mois.get()[:2]

    def _maj_nom_prevu(self, *_):
        a_temp = {
            "type":        self.var_type.get(),
            "annee":       self.var_annee.get().strip(),
            "mois":        self._lire_mois(),
            "date_debut":  self.var_debut.get().strip().zfill(2) if self.var_debut.get().strip() else "",
            "date_fin":    self.var_fin.get().strip().zfill(2)   if self.var_fin.get().strip()   else "",
            "employeur":   self.var_employeur.get().strip(),
            "heures":      self.var_heures.get().strip(),
            "salaire_brut":self.var_salaire.get().strip(),
        }
        self.lbl_nom.config(text=construire_nom_fichier(a_temp))

    def _appliquer(self):
        a = self.ligne.analyse
        a["type"]        = self.var_type.get()
        a["annee"]       = self.var_annee.get().strip()
        a["mois"]        = self._lire_mois()
        a["date_debut"]  = self.var_debut.get().strip().zfill(2) if self.var_debut.get().strip() else ""
        a["date_fin"]    = self.var_fin.get().strip().zfill(2)   if self.var_fin.get().strip()   else ""
        a["employeur"]   = self.var_employeur.get().strip()
        a["heures"]      = self.var_heures.get().strip()
        a["salaire_brut"]= self.var_salaire.get().strip()

    def _enregistrer(self):
        self._appliquer()
        self.callback_maj()
        self.destroy()

    def _enregistrer_et_classifier(self):
        self._appliquer()
        a = self.ligne.analyse

        if a.get("type") == "AEM":
            heures  = a.get("heures",      "").strip()
            salaire = a.get("salaire_brut", "").strip()
            manquant = False
            self.entry_heures.config( bg="#FFCDD2" if not heures  else "white")
            self.entry_salaire.config(bg="#FFCDD2" if not salaire else "white")
            if not heures or not salaire:
                messagebox.showwarning(
                    "Information manquante",
                    "Les champs surlignés en rouge sont obligatoires pour une AEM.",
                    parent=self,
                )
                return
            try:
                if 1 <= float(heures) <= 4:
                    if not messagebox.askyesno(
                        "Heures suspectes",
                        f"{heures}h semble anormalement bas pour une AEM.\n"
                        "Classifier quand même ?",
                        parent=self,
                    ):
                        return
            except ValueError:
                pass

        if a.get("type") == "AEM":
            a["aem_verifiee"] = True  # the user just reviewed it next to the preview
        self.callback_maj(classifier=True)
        self.destroy()


# ---------------------------------------------------------------------------
class LigneTableau:
    def __init__(self, info_page: dict, analyse: dict):
        self.info_page       = info_page
        self.analyse         = dict(analyse)
        self.miniature_bytes = info_page.get("miniature_bytes", b"")
        self.page_pdf_bytes  = info_page.get("page_pdf_bytes", b"")
        self.statut          = "En attente"
        self.chemin_copie    = ""

    @property
    def numero(self) -> int:
        return self.info_page.get("numero", 0) + 1

    def nom_fichier_prevu(self) -> str:
        return construire_nom_fichier(self.analyse)


# ---------------------------------------------------------------------------
class TableauPages(tk.Frame):

    COLONNES = [
        ("num",         "#",             35),
        ("type",        "Type",          70),
        ("annee",       "Annee",         55),
        ("mois",        "Mois",          45),
        ("dates",       "Dates",         90),
        ("employeur",   "Employeur",    180),
        ("confiance",   "Conf.",         50),
        ("nom_fichier", "Nom de fichier",310),
        ("statut",      "Statut",        90),
        ("actions",     "Actions",       80),
    ]

    def __init__(self, parent, app, **kwargs):
        super().__init__(parent, **kwargs)
        self.app    = app
        self.lignes: list[LigneTableau] = []
        self._photos: dict[int, ImageTk.PhotoImage] = {}
        self._items:  dict[str, int] = {}
        self._widget_edition = None
        self._construire()

    def _construire(self):
        scroll_v = ttk.Scrollbar(self, orient=tk.VERTICAL)
        scroll_h = ttk.Scrollbar(self, orient=tk.HORIZONTAL)

        # Style dédié : la ligne doit être assez haute pour la miniature
        # (voir _creer_photo) — sinon l'image déborde sur les lignes
        # suivantes et donne une impression d'empilement illisible.
        style = ttk.Style()
        style.configure("Apercu.Treeview", rowheight=100)

        self.tree = ttk.Treeview(
            self,
            columns=[c[0] for c in self.COLONNES],
            show="tree headings",
            yscrollcommand=scroll_v.set,
            xscrollcommand=scroll_h.set,
            height=14,
            selectmode="browse",
            style="Apercu.Treeview",
        )
        scroll_v.config(command=self.tree.yview)
        scroll_h.config(command=self.tree.xview)

        self.tree.column("#0", width=90, minwidth=80, stretch=False)
        self.tree.heading("#0", text="Apercu  (clic)")

        for col_id, col_titre, col_larg in self.COLONNES:
            self.tree.column(col_id, width=col_larg, minwidth=30,
                             stretch=(col_id == "nom_fichier"))
            self.tree.heading(col_id, text=col_titre)

        self.tree.tag_configure("conf_haute",      background=COULEURS_CONFIANCE["haute"])
        self.tree.tag_configure("conf_moyenne",    background=COULEURS_CONFIANCE["moyenne"])
        self.tree.tag_configure("conf_basse",      background=COULEURS_CONFIANCE["basse"])
        self.tree.tag_configure("statut_ok",       background=COULEUR_OK)
        self.tree.tag_configure("statut_err",      background=COULEUR_ERR)
        self.tree.tag_configure("statut_fallback", background=TH.ROW_FALLBACK)
        self.tree.tag_configure("statut_ignore",   background=TH.ROW_IGNORE, foreground=TH.TEXT_MUTED)
        self.tree.tag_configure("aem_incomplet",   background=TH.ROW_ERR)

        self.tree.bind("<Button-1>", self._on_clic)
        self.tree.bind("<Double-1>", self._on_double_clic)

        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll_v.grid(row=0, column=1, sticky="ns")
        scroll_h.grid(row=1, column=0, sticky="ew")

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Tri par clic sur les en-têtes (sauf Apercu, num et actions)
        cols_triables = [c[0] for c in self.COLONNES
                         if c[0] not in ("num", "actions")]
        self._tri = _installer_tri(self.tree, cols_triables)

    def vider(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.lignes.clear()
        self._photos.clear()
        self._items.clear()

    def ajouter_ligne(self, ligne: LigneTableau):
        idx   = len(self.lignes)
        self.lignes.append(ligne)
        photo = self._creer_photo(ligne.miniature_bytes)
        if photo:
            self._photos[idx] = photo
        tag     = self._tag_confiance(ligne.analyse.get("confiance", 0))
        item_id = self.tree.insert(
            "", tk.END,
            image=photo if photo else "",
            values=self._valeurs_ligne(ligne),
            tags=(tag,)
        )
        self._items[item_id] = idx

    def mettre_a_jour_ligne(self, idx: int):
        if idx >= len(self.lignes):
            return
        ligne = self.lignes[idx]
        items = self.tree.get_children()
        if idx < len(items):
            item_id = items[idx]
            tag = self._tag_confiance(ligne.analyse.get("confiance", 0))
            if ligne.statut == "Copie":
                tag = "statut_ok"
            elif ligne.statut == "Non classe":
                tag = "statut_fallback"
            elif ligne.statut in ("Ignore (doublon)", "Info manquante"):
                tag = "statut_ignore"
            elif ligne.statut.startswith("Erreur"):
                tag = "statut_err"
            self.tree.item(item_id, values=self._valeurs_ligne(ligne), tags=(tag,))

    def _valeurs_ligne(self, ligne: LigneTableau) -> tuple:
        a  = ligne.analyse
        d1 = a.get("date_debut", "")
        d2 = a.get("date_fin", "")
        if d1 and d2 and d1 != d2:
            dates = f"{d1} au {d2}"
        elif d1:
            dates = d1
        else:
            dates = ""
        conf     = a.get("confiance", 0)
        conf_str = f"{conf:.0%}" if conf else "-"
        return (
            ligne.numero,
            a.get("type",      "-"),
            a.get("annee",     "-"),
            a.get("mois",      "-"),
            dates,
            a.get("employeur", "-"),
            conf_str,
            ligne.nom_fichier_prevu(),
            ligne.statut,
            "[ Editer ]",
        )

    def _creer_photo(self, data: bytes):
        if not data:
            return None
        try:
            img = Image.open(io.BytesIO(data))
            img.thumbnail((80, 92))  # tient dans rowheight=100 (style Apercu.Treeview)
            return ImageTk.PhotoImage(img)
        except Exception:
            return None

    def _tag_confiance(self, confiance: float) -> str:
        if confiance >= 0.8:
            return "conf_haute"
        elif confiance >= 0.5:
            return "conf_moyenne"
        return "conf_basse"

    def _idx_depuis_event(self, event) -> int | None:
        item_id = self.tree.identify_row(event.y)
        if not item_id:
            return None
        return self._items.get(item_id)

    def _on_clic(self, event):
        if self._widget_edition:
            self._widget_edition.destroy()
            self._widget_edition = None

        region  = self.tree.identify("region", event.x, event.y)
        col_id  = self.tree.identify_column(event.x)
        item_id = self.tree.identify_row(event.y)
        idx     = self._items.get(item_id) if item_id else None
        if idx is None:
            return

        ligne = self.lignes[idx]

        if col_id == "#0" and region in ("tree", "cell"):
            FenetreApercu(
                self,
                ligne.info_page["chemin_source"],
                ligne.info_page["numero"],
                f"Page {ligne.numero}"
            )
            return

        if col_id == "#10":
            self._ouvrir_edition(idx)

    def _on_double_clic(self, event):
        region  = self.tree.identify("region", event.x, event.y)
        item_id = self.tree.identify_row(event.y)
        if region not in ("cell", "tree") or not item_id:
            return
        idx = self._items.get(item_id)
        if idx is not None:
            self._ouvrir_edition(idx)

    def _ouvrir_edition(self, idx: int):
        ligne = self.lignes[idx]

        def callback_maj(classifier=False):
            self.mettre_a_jour_ligne(idx)
            if classifier:
                self.app._classifier_ligne(idx)

        DialogueEdition(self, ligne, callback_maj)


# ---------------------------------------------------------------------------
# Dialogue saisie infos manquantes AEM
# ---------------------------------------------------------------------------
class DialogueInfosManquantes(tk.Toplevel):
    """
    Affiche les champs extraits d'un AEM et permet de compléter les manquants.
    Panneau gauche : preview PDF de la page.
    Panneau droit  : formulaire de saisie.
    Retourne l'analyse complétée ou None si annulé.
    """

    CHAMPS = [
        ("employeur",    "Employeur",    False),
        ("date_debut",   "Date début",   False),
        ("date_fin",     "Date fin",     False),
        ("heures",       "Heures",       True),
        ("salaire_brut", "Salaire brut", True),
    ]
    TITRE_AVERTISSEMENT = (
        "Aucune IA n'est parfaite : relisez chaque valeur sur l'image "
        "avant de valider. En rouge : ce qui mérite un second regard."
    )

    def __init__(self, parent, analyse: dict, numero_page: int,
                 page_pdf_bytes: bytes = b""):
        super().__init__(parent)
        self.title(f"AEM page {numero_page} — Vérification obligatoire")
        self.geometry("960x600")
        self.minsize(700, 450)
        self.resizable(True, True)
        self.grab_set()
        from analyzer import alertes_aem
        self._analyse        = dict(analyse)
        self._alertes        = alertes_aem(self._analyse)
        self._resultat       = None
        self._vars           = {}
        self._page_pdf_bytes = page_pdf_bytes
        self._photo          = None
        self._img_base       = None
        self._construire(numero_page)
        self._rendre_preview()
        self.update_idletasks()
        w = self.winfo_width()
        h = self.winfo_height()
        x = (self.winfo_screenwidth()  - w) // 2
        y = (self.winfo_screenheight() - h) // 2
        self.geometry(f"+{x}+{y}")
        self.wait_window()

    def _construire(self, numero_page):
        main = tk.Frame(self)
        main.pack(fill=tk.BOTH, expand=True)

        # ── Panneau gauche : preview ──────────────────────────────────────────
        frame_prev = tk.Frame(main, bg="#444", width=480)
        frame_prev.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        frame_prev.pack_propagate(False)

        self.canvas_prev = tk.Canvas(frame_prev, bg="#555", cursor="crosshair",
                                     highlightthickness=0)
        sb_v = tk.Scrollbar(frame_prev, orient=tk.VERTICAL,
                             command=self.canvas_prev.yview)
        sb_h = tk.Scrollbar(frame_prev, orient=tk.HORIZONTAL,
                             command=self.canvas_prev.xview)
        self.canvas_prev.configure(yscrollcommand=sb_v.set,
                                   xscrollcommand=sb_h.set)
        sb_v.pack(side=tk.RIGHT,  fill=tk.Y)
        sb_h.pack(side=tk.BOTTOM, fill=tk.X)
        self.canvas_prev.pack(fill=tk.BOTH, expand=True)
        self.canvas_prev.bind("<Configure>", lambda e: self._afficher_preview())
        self.canvas_prev.bind("<MouseWheel>", self._on_scroll)

        # ── Panneau droit : formulaire ────────────────────────────────────────
        frame_form = tk.Frame(main, padx=20, pady=14, width=380)
        frame_form.pack(side=tk.LEFT, fill=tk.Y)
        frame_form.pack_propagate(False)

        tk.Label(frame_form, text=f"AEM — Page {numero_page}",
                 font=("", 11, "bold"), fg="#1A237E").pack(anchor="w")
        tk.Label(frame_form,
                 text=self.TITRE_AVERTISSEMENT, wraplength=340, justify="left",
                 fg="#555", font=("", 9)).pack(anchor="w", pady=(2, 10))

        grid = tk.Frame(frame_form)
        grid.pack(fill=tk.X)

        for row, (cle, libelle, obligatoire) in enumerate(self.CHAMPS):
            valeur   = self._analyse.get(cle, "").strip()
            manquant = (not valeur and obligatoire) or cle in self._alertes
            couleur  = "#B71C1C" if manquant else "#333"

            tk.Label(grid, text=f"{libelle} :", width=14, anchor="e",
                     fg=couleur,
                     font=("", 9, "bold" if manquant else "normal")
                     ).grid(row=row, column=0, sticky="e", pady=4)

            var = tk.StringVar(value=valeur)
            self._vars[cle] = var
            e = tk.Entry(grid, textvariable=var, width=26,
                         bg="#FFEBEE" if manquant else "white",
                         font=("", 10))
            e.grid(row=row, column=1, sticky="w", padx=(8, 0), pady=4)

        libelles = {cle: lib for cle, lib, _ in self.CHAMPS}
        for cle, message in self._alertes.items():
            prefixe = f"{libelles[cle]} : " if cle in libelles else ""
            tk.Label(frame_form, text=f"⚠ {prefixe}{message}", fg="#B71C1C",
                     font=("", 8), wraplength=340, justify="left"
                     ).pack(anchor="w", pady=(6, 0))

        # Boutons
        frame_btn = tk.Frame(frame_form, pady=16)
        frame_btn.pack(side=tk.BOTTOM, fill=tk.X)
        tk.Button(frame_btn, text="J'ai vérifié — Valider", bg="#1976D2", fg="white",
                  font=("", 10, "bold"), width=13,
                  command=self._valider).pack(pady=4, fill=tk.X)
        tk.Button(frame_btn, text="Ignorer cette page", fg="#B71C1C",
                  width=13, command=self.destroy).pack(fill=tk.X)

    def _rendre_preview(self):
        if not self._page_pdf_bytes:
            self.canvas_prev.create_text(
                10, 10, anchor="nw", text="Aucune preview disponible",
                fill="#aaa", font=("", 10))
            return
        try:
            import fitz
            doc  = fitz.open(stream=self._page_pdf_bytes, filetype="pdf")
            page = doc[0]
            mat  = fitz.Matrix(150 / 72, 150 / 72)
            pix  = page.get_pixmap(matrix=mat, alpha=False)
            data = pix.tobytes("png")
            doc.close()
            self._img_base = Image.open(io.BytesIO(data))
            self.after(100, self._afficher_preview)
        except Exception as e:
            self.canvas_prev.create_text(
                10, 10, anchor="nw", text=f"Erreur preview : {e}",
                fill="red", font=("", 9))

    def _afficher_preview(self):
        if self._img_base is None:
            return
        cw = self.canvas_prev.winfo_width()
        ch = self.canvas_prev.winfo_height()
        if cw < 10 or ch < 10:
            return
        zoom = min(cw / self._img_base.width, ch / self._img_base.height) * 0.97
        w = int(self._img_base.width  * zoom)
        h = int(self._img_base.height * zoom)
        img = self._img_base.resize((w, h), Image.LANCZOS)
        self._photo = ImageTk.PhotoImage(img)
        self.canvas_prev.delete("all")
        self.canvas_prev.create_image(0, 0, anchor="nw", image=self._photo)
        self.canvas_prev.configure(scrollregion=(0, 0, w, h))

    def _on_scroll(self, event):
        if event.delta > 0:
            self.canvas_prev.yview_scroll(-1, "units")
        else:
            self.canvas_prev.yview_scroll(1, "units")

    def _valider(self):
        for cle, libelle, obligatoire in self.CHAMPS:
            if obligatoire and not self._vars[cle].get().strip():
                messagebox.showwarning("Champ requis",
                    f"Le champ « {libelle} » est obligatoire.", parent=self)
                return
        for cle, _, _ in self.CHAMPS:
            val = self._vars[cle].get().strip()
            if val:
                self._analyse[cle] = val
        self._resultat = self._analyse
        self.destroy()

    @classmethod
    def demander(cls, parent, analyse: dict, numero_page: int,
                 page_pdf_bytes: bytes = b"") -> dict | None:
        dlg = cls(parent, analyse, numero_page, page_pdf_bytes)
        return dlg._resultat
