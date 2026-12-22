# -*- coding: utf-8 -*-
"""Application-level dialogs: settings, backup, AI boost, welcome, updates."""
import threading
import webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from pathlib import Path

import theme as TH
from version import __version__
import updater
from config import (IA_PROVIDERS, MODELES_LOCAUX, charger_config,
                    sauvegarder_config, texte_tableau_modeles_local)
from analyzer import tester_connexion_ia, lister_modeles, expliquer_erreur_ia

from ui.commun import DialogueRapport
from ui.onglet_historique import _DialogueAgenda

# ---------------------------------------------------------------------------
AVERTISSEMENT_IA_LOCALE = (
    "IA locale (bêta) : vos documents ne quittent jamais votre ordinateur.\n"
    "Elle n'est PAS parfaite : toute AEM doit être relue avant classement, "
    "et les autres documents aussi en cas de doute. Aucun modèle testé ne "
    "descend sous 12 % de documents avec au moins une erreur.\n"
    "La liste des employeurs l'aide beaucoup : gardez-la à jour (sans elle, "
    "l'employeur est faux dans plus de 4 cas sur 10).\n"
    "Matériel : carte graphique NVIDIA conseillée. Seule une RTX 3080 de 10 Go a "
    "été testée ; les minimums et optimums ci-dessous sont des estimations. "
    "Sans carte adaptée, le traitement est bien plus lent.\n"
    "Mesures indicatives sur 200 PDF lus comme images :"
)


class DialogueTelechargementModele(tk.Toplevel):
    """Downloads the local model with a progress bar (first launch after install)."""

    def __init__(self, parent, modele: str):
        super().__init__(parent)
        self.title("IA locale — téléchargement du modèle")
        self.resizable(False, False)
        self._modele = modele
        self._fini = False
        tk.Label(self, text=f"Téléchargement du modèle {modele}\n"
                            "Plusieurs Go : cela peut durer un moment. "
                            "Vous pouvez continuer à utiliser IntermitDoc.",
                 justify="left").pack(padx=16, pady=(14, 6), anchor="w")
        self._barre = ttk.Progressbar(self, length=420, maximum=100)
        self._barre.pack(padx=16, pady=4)
        self._lbl = tk.Label(self, text="Démarrage d'Ollama...", fg="#555")
        self._lbl.pack(padx=16, anchor="w")
        self._btn = tk.Button(self, text="Fermer", command=self.destroy, state=tk.DISABLED)
        self._btn.pack(pady=12)
        self.protocol("WM_DELETE_WINDOW", self._fermer)
        threading.Thread(target=self._run, daemon=True).start()

    def _fermer(self):
        if self._fini:
            self.destroy()

    def _run(self):
        from analyzer import telecharger_modele_local, expliquer_erreur_local
        cfg_dl = {"ia_providers": {"local": {"modele": self._modele}}}

        def _rappel(statut, ratio):
            def _maj():
                if ratio is not None:
                    self._barre["value"] = ratio * 100
                self._lbl.config(text=f"{statut} {int(ratio * 100)} %" if ratio is not None else statut)
            self.after(0, _maj)

        try:
            telecharger_modele_local(cfg_dl, _rappel)
            message = "✓ Modèle prêt. L'IA locale est activée dans Boost IA."
        except Exception as e:
            message = ("✗ " + expliquer_erreur_local(e) +
                       "\nRéessayez avec Boost IA → IA locale → Télécharger le modèle.")

        def _fin():
            self._fini = True
            self._barre["value"] = self._barre["value"] if message.startswith("✗") else 100
            self._lbl.config(text=message, justify="left")
            self._btn.config(state=tk.NORMAL)
        self.after(0, _fin)


class DialogueBoostIA(tk.Toplevel):
    """
    Fenetre de gestion des fournisseurs IA.
    Chaque IA a une case a cocher + panneau de saisie de cle API inline.
    """

    def __init__(self, parent, cfg: dict):
        super().__init__(parent)
        self.title("Boost IA — Fournisseurs d'intelligence artificielle")
        self.resizable(False, False)
        self.cfg = cfg
        self._vars_enabled  = {}
        self._vars_key      = {}
        self._vars_modele   = {}
        self._frames_detail = {}
        self._construire()
        self.grab_set()

    def _construire(self):
        tk.Label(
            self,
            text="Activez les IA que vous souhaitez utiliser pour l'analyse.\n"
                 "Quand plusieurs IA sont actives, un vote majoritaire determine le type.",
            fg="#555", font=("", 9), justify="left",
        ).pack(padx=16, pady=(12, 6), anchor="w")

        self._frame_providers = tk.Frame(self)
        self._frame_providers.pack(fill=tk.X, padx=16, pady=4)

        providers = self.cfg.setdefault("ia_providers", {})

        for provider_id, meta in IA_PROVIDERS.items():
            pcfg = providers.setdefault(provider_id, {"enabled": False, "api_key": ""})

            var_en  = tk.BooleanVar(value=pcfg.get("enabled", False))
            var_key = tk.StringVar(value=pcfg.get("api_key", ""))
            var_mod = tk.StringVar(value=pcfg.get("modele", meta["modele"]))
            self._vars_enabled[provider_id] = var_en
            self._vars_key[provider_id]     = var_key
            self._vars_modele[provider_id]  = var_mod

            # Carte par fournisseur
            card = tk.LabelFrame(self._frame_providers, padx=10, pady=6)
            card.pack(fill=tk.X, pady=4)

            # Ligne titre avec checkbox
            row_titre = tk.Frame(card)
            row_titre.pack(fill=tk.X)

            cb = tk.Checkbutton(
                row_titre, text=meta["nom"],
                variable=var_en, font=("", 10, "bold"),
                command=lambda pid=provider_id: self._toggle_detail(pid),
            )
            cb.pack(side=tk.LEFT)

            # Indicateur de statut
            lbl_statut = tk.Label(row_titre, text="", font=("", 9), width=18, anchor="e")
            lbl_statut.pack(side=tk.RIGHT, padx=4)

            # Panneau detail (cle + modele + boutons)
            frame_detail = tk.Frame(card, bg="#F5F5F5", bd=1, relief=tk.GROOVE)
            self._frames_detail[provider_id] = (frame_detail, lbl_statut)

            pad = {"padx": 6, "pady": 3}
            if meta.get("local"):
                tk.Label(frame_detail, text=AVERTISSEMENT_IA_LOCALE, bg="#F5F5F5",
                         justify="left", wraplength=620, fg="#B71C1C",
                         font=("", 9)).grid(row=0, column=0, columnspan=3,
                                            sticky="w", **pad)
                tk.Label(frame_detail, text=texte_tableau_modeles_local(), bg="#F5F5F5",
                         justify="left", font=("Courier New", 9)).grid(
                             row=4, column=0, columnspan=3, sticky="w", **pad)
            else:
                tk.Label(frame_detail, text="Cle API :", bg="#F5F5F5", anchor="w", width=10).grid(
                    row=0, column=0, sticky="w", **pad)
                entry_key = tk.Entry(frame_detail, textvariable=var_key, width=52, show="*")
                entry_key.grid(row=0, column=1, sticky="w", **pad)

                tk.Button(
                    frame_detail, text="Voir",
                    command=lambda e=entry_key: e.config(show="" if e.cget("show") == "*" else "*"),
                    width=5,
                ).grid(row=0, column=2, padx=4)

            tk.Label(frame_detail, text="Modele :", bg="#F5F5F5", anchor="w", width=10).grid(
                row=1, column=0, sticky="w", **pad)
            # Editable: a model missing from the list can still be typed
            if meta.get("local"):
                combo_mod = ttk.Combobox(frame_detail, textvariable=var_mod, width=33,
                                         values=list(MODELES_LOCAUX), state="readonly")
                combo_mod.grid(row=1, column=1, sticky="w", **pad)
            else:
                combo_mod = ttk.Combobox(frame_detail, textvariable=var_mod, width=33,
                                         values=[var_mod.get()])
                combo_mod.grid(row=1, column=1, sticky="w", **pad)
                tk.Button(
                    frame_detail, text="↻ Actualiser",
                    command=lambda pid=provider_id, cb=combo_mod, ls=lbl_statut:
                        self._actualiser_modeles(pid, cb, ls),
                ).grid(row=1, column=2, padx=4)

            tk.Button(
                frame_detail, text="Tester la connexion",
                command=lambda pid=provider_id, ls=lbl_statut: self._tester(pid, ls),
                bg="#1976D2", fg="white", padx=8,
            ).grid(row=2, column=1, sticky="w", padx=6, pady=4)

            if meta.get("local"):
                tk.Button(
                    frame_detail, text="⬇ Télécharger le modèle",
                    command=lambda ls=lbl_statut, vm=var_mod: self._telecharger_local(ls, vm),
                ).grid(row=2, column=2, padx=4)

            lien = tk.Label(
                frame_detail, text=("⬇ Télécharger Ollama (moteur de l'IA locale)" if meta.get("local")
                      else "🔑 Obtenir / recréer une clé API"),
                bg="#F5F5F5", fg="#1565C0", cursor="hand2",
                font=("", 9, "underline"),
            )
            lien.grid(row=3, column=1, sticky="w", padx=6, pady=(0, 4))
            lien.bind("<Button-1>",
                      lambda _e, url=meta["url_cle"]: webbrowser.open(url))

            # Afficher le panneau si deja active ou cle presente
            if var_en.get() or var_key.get() or meta.get("local"):
                frame_detail.pack(fill=tk.X, pady=(4, 0))

        # Boutons du bas
        frame_btn = tk.Frame(self)
        frame_btn.pack(pady=10)
        tk.Button(frame_btn, text="Enregistrer",
                  command=self._sauvegarder,
                  bg="#388E3C", fg="white", padx=12, pady=4,
                  font=("", 9, "bold")).pack(side=tk.LEFT, padx=6)
        tk.Button(frame_btn, text="Annuler",
                  command=self.destroy, padx=12, pady=4).pack(side=tk.LEFT, padx=6)

    def _toggle_detail(self, provider_id: str):
        frame_detail, _ = self._frames_detail[provider_id]
        if self._vars_enabled[provider_id].get():
            frame_detail.pack(fill=tk.X, pady=(4, 0))
        else:
            frame_detail.pack_forget()

    def _cle_ou_avertir(self, provider_id: str, lbl_statut: tk.Label) -> str:
        """Returns the typed key, or explains how to get one when it is empty."""
        if IA_PROVIDERS[provider_id].get("local"):
            return "local"
        cle = self._vars_key[provider_id].get().strip()
        if cle:
            return cle
        nom = IA_PROVIDERS[provider_id]["nom"]
        lbl_statut.config(text="Cle manquante", fg="#D32F2F")
        DialogueRapport.afficher(
            self, "Cle API manquante",
            f"Ajoute d'abord une cle API pour {nom}.\n\n"
            "Clique sur « 🔑 Obtenir / recreer une cle API » pour en creer une, "
            "colle-la dans le champ « Cle API » puis reessaie.\n\n"
            "Si tu n'utilises pas ce fournisseur, tu peux l'ignorer.")
        return ""

    def _actualiser_modeles(self, provider_id: str, combo: ttk.Combobox,
                            lbl_statut: tk.Label):
        cle = self._cle_ou_avertir(provider_id, lbl_statut)
        if not cle:
            return
        lbl_statut.config(text="Chargement...", fg="#1565C0")

        def _run():
            try:
                modeles, erreur = lister_modeles(provider_id, cle), ""
            except Exception as e:
                modeles, erreur = [], expliquer_erreur_ia(
                    IA_PROVIDERS[provider_id]["nom"], e)

            def _maj():
                if erreur:
                    lbl_statut.config(text="✗ Erreur", fg="#D32F2F")
                    DialogueRapport.afficher(self, "Liste des modeles", erreur)
                    return
                combo.config(values=modeles)
                lbl_statut.config(text=f"✓ {len(modeles)} modeles", fg="#2E7D32")
                actuel = self._vars_modele[provider_id].get().strip()
                if actuel not in modeles:
                    DialogueRapport.afficher(
                        self, "Liste des modeles",
                        f"Le modele actuel « {actuel} » n'est plus propose par "
                        f"{IA_PROVIDERS[provider_id]['nom']}.\n"
                        "Choisis-en un dans la liste puis Enregistrer.")
            self.after(0, _maj)

        threading.Thread(target=_run, daemon=True).start()

    def _telecharger_local(self, lbl_statut: tk.Label, var_modele: tk.StringVar):
        from analyzer import telecharger_modele_local, expliquer_erreur_local
        cfg_dl = {"ia_providers": {"local": {"modele": var_modele.get().strip()}}}
        lbl_statut.config(text="Téléchargement...", fg="#1565C0")

        def _rappel(statut, ratio):
            texte = f"{statut} {int(ratio * 100)} %" if ratio is not None else statut
            self.after(0, lambda: lbl_statut.config(text=texte[:28], fg="#1565C0"))

        def _run():
            try:
                telecharger_modele_local(cfg_dl, _rappel)
                erreur = ""
            except Exception as e:
                erreur = expliquer_erreur_local(e)

            def _fin():
                if erreur:
                    lbl_statut.config(text="✗ Erreur", fg="#D32F2F")
                    DialogueRapport.afficher(self, "Téléchargement du modèle", erreur)
                else:
                    lbl_statut.config(text="✓ Modèle prêt", fg="#2E7D32")
            self.after(0, _fin)

        import threading
        threading.Thread(target=_run, daemon=True).start()

    def _tester(self, provider_id: str, lbl_statut: tk.Label):
        cle = self._cle_ou_avertir(provider_id, lbl_statut)
        if not cle:
            return
        lbl_statut.config(text="Test en cours...", fg="#1565C0")
        self.update_idletasks()

        # Test the model typed in the field, even if not saved yet
        cfg_test = charger_config()
        cfg_test.setdefault("ia_providers", {}).setdefault(provider_id, {})["modele"] = \
            self._vars_modele[provider_id].get().strip()

        def _run():
            ok, msg = tester_connexion_ia(provider_id, cle, cfg_test)
            def _maj():
                if ok:
                    lbl_statut.config(text="✓ Connexion OK", fg="#2E7D32")
                else:
                    lbl_statut.config(text="✗ Erreur", fg="#D32F2F")
                    DialogueRapport.afficher(self, "Erreur de connexion",
                                             f"{IA_PROVIDERS[provider_id]['nom']} :\n{msg}")
            self.after(0, _maj)

        import threading
        threading.Thread(target=_run, daemon=True).start()

    def _sauvegarder(self):
        providers = self.cfg.setdefault("ia_providers", {})
        for pid in IA_PROVIDERS:
            providers.setdefault(pid, {})
            providers[pid]["enabled"] = self._vars_enabled[pid].get()
            providers[pid]["api_key"] = self._vars_key[pid].get().strip()
            providers[pid]["modele"]  = self._vars_modele[pid].get().strip()

        # Sync cle Claude principale
        cle_claude = providers.get("claude", {}).get("api_key", "")
        if cle_claude:
            self.cfg["api_key"] = cle_claude

        sauvegarder_config(self.cfg)
        self.destroy()


class DialogueParametres(tk.Toplevel):

    def __init__(self, parent, cfg: dict):
        super().__init__(parent)
        self.title("Parametres")
        self.resizable(False, False)
        self.cfg = dict(cfg)
        self._construire()
        self.grab_set()

    def _construire(self):
        pad = {"padx": 8, "pady": 4}

        tk.Label(self, text="Chemin Tesseract :").grid(row=0, column=0, sticky="w", **pad)
        self.var_tess = tk.StringVar(value=self.cfg.get("tesseract_path", ""))
        tk.Entry(self, textvariable=self.var_tess, width=50).grid(row=0, column=1, **pad)

        tk.Label(self, text="Dossier de base :").grid(row=1, column=0, sticky="w", **pad)
        self.var_base = tk.StringVar(value=self.cfg.get("dossier_base", ""))
        frame_base = tk.Frame(self)
        frame_base.grid(row=1, column=1, **pad)
        tk.Entry(frame_base, textvariable=self.var_base, width=40).pack(side=tk.LEFT)
        tk.Button(frame_base, text="...", command=self._choisir_dossier).pack(side=tk.LEFT, padx=4)

        # Détection dossiers cloud (OneDrive / Google Drive / Dropbox)
        dossiers_cloud = self._detecter_dossiers_cloud()
        if dossiers_cloud:
            frame_cloud = tk.Frame(self)
            frame_cloud.grid(row=2, column=0, columnspan=2, sticky="w", padx=8, pady=(0, 4))
            tk.Label(frame_cloud, text="☁ Synchro cloud détectée :",
                     font=("", 8, "bold"), fg=TH.PRIMARY_DARK).pack(side=tk.LEFT)
            for nom, chemin in dossiers_cloud:
                tk.Button(frame_cloud, text=f"Utiliser {nom}",
                          font=("", 8),
                          command=lambda c=chemin: self._utiliser_dossier_cloud(c)
                          ).pack(side=tk.LEFT, padx=4)

        tk.Label(self, text="Langue OCR :").grid(row=3, column=0, sticky="w", **pad)
        self.var_lang = tk.StringVar(value=self.cfg.get("langue_ocr", "fra+eng"))
        tk.Entry(self, textvariable=self.var_lang, width=20).grid(row=3, column=1, sticky="w", **pad)

        # Annexe intermittent
        tk.Label(self, text="Annexe intermittent :").grid(row=4, column=0, sticky="w", **pad)
        self.var_annexe = tk.StringVar(value=self.cfg.get("annexe", ""))
        frame_annexe = tk.Frame(self)
        frame_annexe.grid(row=4, column=1, sticky="w", **pad)
        for val, label in [("8", "Annexe 8 (Technicien)"),
                            ("10", "Annexe 10 (Artiste)"),
                            ("8+10", "Les deux")]:
            tk.Radiobutton(frame_annexe, text=label,
                           variable=self.var_annexe, value=val).pack(side=tk.LEFT, padx=6)
        tk.Button(frame_annexe, text="Changer...",
                  command=self._changer_annexe,
                  font=("", 8)).pack(side=tk.LEFT, padx=8)

        tk.Label(self, text="Date anniversaire :").grid(row=5, column=0, sticky="w", **pad)
        self.var_date_ann = tk.StringVar(value=self.cfg.get("date_anniversaire", ""))
        frame_ann = tk.Frame(self)
        frame_ann.grid(row=5, column=1, sticky="w", **pad)
        tk.Entry(frame_ann, textvariable=self.var_date_ann, width=8).pack(side=tk.LEFT)
        tk.Label(frame_ann, text="format JJ/MM  (ex: 15/09)", font=("", 8),
                 fg=TH.TEXT_MUTED).pack(side=tk.LEFT, padx=6)

        tk.Label(self, text="Abattement net (onglet Revenus) :").grid(
            row=6, column=0, sticky="w", **pad)
        self.var_taux_net = tk.StringVar(
            value=str(self.cfg.get("taux_abattement_net", 23.0)))
        frame_taux = tk.Frame(self)
        frame_taux.grid(row=6, column=1, sticky="w", **pad)
        tk.Entry(frame_taux, textvariable=self.var_taux_net, width=6).pack(side=tk.LEFT)
        tk.Label(frame_taux, text="%", font=("", 8), fg=TH.TEXT_MUTED).pack(side=tk.LEFT, padx=4)

        tk.Label(self, text="Taux de CSG sur l'allocation :").grid(
            row=7, column=0, sticky="w", **pad)
        self.var_taux_csg = tk.StringVar(value=self.cfg.get("taux_csg", "plein"))
        frame_csg = tk.Frame(self)
        frame_csg.grid(row=7, column=1, sticky="w", **pad)
        for val, label in (("plein", "Plein 6,2 %"), ("reduit", "Réduit 3,8 %"),
                           ("exonere", "Exonéré")):
            tk.Radiobutton(frame_csg, text=label, variable=self.var_taux_csg,
                           value=val).pack(side=tk.LEFT, padx=4)
        tk.Label(self, text="Indiqué sur votre lettre d'ouverture de droits France Travail",
                 font=("", 8), fg=TH.TEXT_MUTED).grid(row=8, column=1, sticky="w", padx=8)

        frame_btn = tk.Frame(self)
        frame_btn.grid(row=9, column=0, columnspan=2, pady=8)
        TH.Bouton(frame_btn, "Boost IA…", self._ouvrir_boost_ia).pack(side=tk.LEFT, padx=4)
        TH.Bouton(frame_btn, "Agenda…", self._ouvrir_dialogue_agenda).pack(side=tk.LEFT, padx=4)
        TH.Bouton(frame_btn, "Annuler", self.destroy).pack(side=tk.LEFT, padx=4)
        TH.Bouton(frame_btn, "Enregistrer", self._sauvegarder,
                  variante="principal").pack(side=tk.LEFT, padx=4)

    def _ouvrir_dialogue_agenda(self):
        dlg = _DialogueAgenda(self)
        self.wait_window(dlg)

    def _ouvrir_boost_ia(self):
        dlg = DialogueBoostIA(self, self.cfg)
        self.wait_window(dlg)
        self.cfg = charger_config()

    def _choisir_dossier(self):
        d = filedialog.askdirectory(parent=self)
        if d:
            self.var_base.set(d)

    @staticmethod
    def _detecter_dossiers_cloud() -> list:
        """Détecte les dossiers de synchro cloud courants présents sur la machine."""
        home = Path.home()
        candidats = [
            ("OneDrive",     home / "OneDrive"),
            ("Google Drive", home / "Google Drive"),
            ("Google Drive", home / "GoogleDrive"),
            ("Dropbox",      home / "Dropbox"),
        ]
        trouves = []
        noms_vus = set()
        for nom, chemin in candidats:
            if chemin.is_dir() and nom not in noms_vus:
                trouves.append((nom, str(chemin / "IntermitDoc")))
                noms_vus.add(nom)
        return trouves

    def _utiliser_dossier_cloud(self, chemin: str):
        Path(chemin).mkdir(parents=True, exist_ok=True)
        self.var_base.set(chemin)

    def _changer_annexe(self):
        dlg = DialogueBienvenue(self)
        self.wait_window(dlg)
        if dlg.annexe_choisie:
            self.var_annexe.set(dlg.annexe_choisie)

    def _sauvegarder(self):
        self.cfg["tesseract_path"]   = self.var_tess.get().strip()
        self.cfg["dossier_base"]     = self.var_base.get().strip()
        self.cfg["langue_ocr"]       = self.var_lang.get().strip()
        self.cfg["annexe"]           = self.var_annexe.get().strip()
        self.cfg["date_anniversaire"] = self.var_date_ann.get().strip()
        self.cfg["taux_csg"]         = self.var_taux_csg.get()
        try:
            self.cfg["taux_abattement_net"] = float(self.var_taux_net.get().strip().replace(",", "."))
        except ValueError:
            pass
        sauvegarder_config(self.cfg)
        try:
            self.master._maj_titre()
        except Exception:
            pass
        self.destroy()


# ---------------------------------------------------------------------------
class DialogueSauvegarde(tk.Toplevel):
    """Conseils pratiques pour sauvegarder ses documents et données IntermitDoc."""

    def __init__(self, parent, cfg: dict):
        super().__init__(parent)
        self.title("Conseils de sauvegarde")
        self.geometry("620x560")
        self.minsize(560, 480)
        self.cfg = cfg
        self._construire()
        self.grab_set()

    def _construire(self):
        hdr = tk.Frame(self, bg="#1565C0")
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="💾  Conseils de sauvegarde", bg="#1565C0", fg="white",
                 font=("", 13, "bold"), pady=10).pack(padx=14, anchor="w")

        # Zone scrollable
        frame_scroll = tk.Frame(self)
        frame_scroll.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        canvas = tk.Canvas(frame_scroll, highlightthickness=0)
        scroll = tk.Scrollbar(frame_scroll, orient=tk.VERTICAL, command=canvas.yview)
        inner = tk.Frame(canvas)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        def section(titre: str, couleur: str = "#1565C0"):
            tk.Label(inner, text=titre, font=("", 10, "bold"), fg=couleur,
                     anchor="w").pack(fill=tk.X, padx=14, pady=(14, 2))

        def texte(txt: str):
            tk.Label(inner, text=txt, font=("", 9), fg="#333", justify="left",
                     anchor="w", wraplength=560).pack(fill=tk.X, padx=14, pady=1)

        section("Pourquoi sauvegarder ?", "#C62828")
        texte(
            "Vos PDF classés (AEM, bulletins de paie, contrats) sont vos seules preuves "
            "en cas de litige ou de contrôle sur vos droits ARE. Une panne de disque dur "
            "sans sauvegarde peut vous faire perdre des années de justificatifs."
        )

        section("Méthode recommandée : synchro cloud automatique")
        texte(
            "Installez l'application de bureau de votre service cloud (Google Drive, "
            "OneDrive ou Dropbox) et configurez-la pour synchroniser votre dossier de "
            "classement en continu. Une fois configuré, chaque document classé par "
            "IntermitDoc se sauvegarde automatiquement, sans action de votre part."
        )
        texte(
            "1. Installez l'app de synchro (ex. drive.google.com/drive/download)\n"
            "2. Choisissez ou déplacez votre dossier de classement à l'intérieur du "
            "dossier synchronisé (ex. Google Drive/document pro/intermitent)\n"
            "3. Dans Outils → Paramètres, mettez à jour le Dossier de base vers ce "
            "nouvel emplacement"
        )

        dossiers_cloud = DialogueParametres._detecter_dossiers_cloud()
        if dossiers_cloud:
            section("☁ Synchro détectée sur cette machine", "#2E7D32")
            for nom, chemin in dossiers_cloud:
                texte(f"• {nom} : {chemin}")

        section("Vos PDF classés sont doublement protégés", "#2E7D32")
        texte(
            "Dès qu'un document a été traité une fois, IntermitDoc peut retrouver "
            "toutes ses infos (type, dates, employeur, heures, salaire) rien qu'en "
            "regardant vos dossiers — de deux façons indépendantes :"
        )
        texte(
            "1. Le nom du fichier lui-même (ex. [AEM] 2026-07-18 LA VOUIVRE 6h "
            "140EUR.pdf)\n"
            "2. Des métadonnées écrites à l'intérieur du PDF (invisibles à l'oeil, "
            "lues automatiquement par l'onglet Scan & Déplacement)"
        )
        texte(
            "Résultat concret : si vous restaurez juste vos PDF classés dans la bonne "
            "arborescence après un changement de PC (même sans %APPDATA%), Suivi, "
            "Bilan et Mes contrats retrouvent tout tout seuls au prochain "
            "Actualiser — même si un fichier a été renommé, l'onglet Scan le "
            "retrouve grâce à sa métadonnée interne."
        )

        section("Ce qui N'EST PAS récupérable automatiquement", "#C62828")
        texte(
            "Vos contrats prévisionnels (⏳ engagements futurs saisis à l'avance) "
            "n'ont PAS de PDF associé — ils n'existent que dans un fichier "
            "previsionnels.json. S'il est perdu, ils sont perdus pour de bon et "
            "devront être ressaisis à la main. C'est le seul élément vraiment "
            "irremplaçable de l'application."
        )

        section("Le reste de vos données (confort, pas critique)")
        texte(
            "Votre liste d'employeurs, votre clé API et l'historique anti-doublons "
            "sont stockés dans :\n%APPDATA%\\IntermitDoc\\\n(config.json, "
            "employeurs.json, traites.json, previsionnels.json)\n\n"
            "Ces fichiers ne sont PAS synchronisés automatiquement avec vos PDF. "
            "Sauvegardez au minimum previsionnels.json (voir ci-dessus) ; les "
            "autres accélèrent juste le travail au quotidien mais ne font pas "
            "perdre vos justificatifs s'ils manquent."
        )
        texte(
            "⚠ config.json contient votre clé API en clair — ne la mettez jamais sur "
            "un espace partagé ou public, uniquement sur votre propre cloud privé."
        )

        section("Bonnes pratiques")
        texte(
            "• Gardez toujours au moins 2 copies sur 2 supports différents "
            "(ex. disque local + cloud)\n"
            "• Vérifiez de temps en temps que la synchro fonctionne bien (pas d'icône "
            "d'erreur sur le dossier)\n"
            "• Avant de changer de PC, faites une copie manuelle complète en plus de "
            "la synchro automatique"
        )

        frame_btn = tk.Frame(self)
        frame_btn.pack(fill=tk.X, padx=10, pady=8)
        tk.Button(frame_btn, text="📁 Ouvrir mon dossier de classement",
                  command=self._ouvrir_dossier_base).pack(side=tk.LEFT, padx=4)
        tk.Button(frame_btn, text="Fermer", command=self.destroy).pack(side=tk.RIGHT, padx=4)

    def _ouvrir_dossier_base(self):
        dossier = self.cfg.get("dossier_base", "").strip()
        if dossier and Path(dossier).is_dir():
            import subprocess
            subprocess.Popen(["explorer", dossier])
        else:
            messagebox.showwarning(
                "Dossier introuvable",
                "Configurez d'abord votre dossier de classement dans Outils → Paramètres.",
                parent=self)


# ---------------------------------------------------------------------------
# Dialogue de bienvenue / premier lancement
# ---------------------------------------------------------------------------
class DialogueBienvenue(tk.Toplevel):
    """
    Affiché au premier lancement (ou si annexe non définie).
    Demande sous quelle annexe l'utilisateur cotise.
    """

    ANNEXES = {
        "8":    {
            "label": "Annexe 8 — Technicien du spectacle",
            "desc":  (
                "Techniciens, ouvriers, machinistes, régisseurs,\n"
                "ingénieurs du son, éclairagistes, décorateurs…\n\n"
                "Période de référence : 12 mois\n"
                "Seuil d'ouverture des droits : 507 heures"
            ),
            "couleur": "#1565C0",
        },
        "10":   {
            "label": "Annexe 10 — Artiste du spectacle",
            "desc":  (
                "Comédiens, musiciens, chanteurs, danseurs,\n"
                "metteurs en scène, chorégraphes, réalisateurs…\n\n"
                "Période de référence : 12 mois\n"
                "Seuil d'ouverture des droits : 507 heures"
            ),
            "couleur": "#6A1B9A",
        },
        "8+10": {
            "label": "Les deux (Annexe 8 + Annexe 10)",
            "desc":  (
                "Vous exercez des activités techniques ET artistiques.\n"
                "Les heures des deux annexes sont cumulées pour\n"
                "atteindre le seuil de 507 heures.\n\n"
                "IntermitDoc suivra les deux types de contrats."
            ),
            "couleur": "#2E7D32",
        },
    }

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Bienvenue dans IntermitDoc")
        self.resizable(False, False)
        self.annexe_choisie = ""
        self.dossier_choisi = ""
        self._var = tk.StringVar(value="")
        self._construire()
        self.grab_set()
        self.focus_set()
        # Centrer sur l'écran
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        x = (self.winfo_screenwidth()  - w) // 2
        y = (self.winfo_screenheight() - h) // 2
        self.geometry(f"+{x}+{y}")

    def _construire(self):
        # ── En-tête ──────────────────────────────────────────────────────
        hdr = tk.Frame(self, bg="#1A237E")
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="IntermitDoc",
                 bg="#1A237E", fg="white",
                 font=("", 20, "bold"), pady=14).pack()
        tk.Label(hdr, text="Suivi des droits — Intermittent du Spectacle",
                 bg="#1A237E", fg="#C5CAE9",
                 font=("", 10), pady=0).pack()
        tk.Label(hdr, text="", bg="#1A237E").pack(pady=4)

        tk.Label(self,
                 text="Sous quelle annexe êtes-vous affilié ?",
                 font=("", 12, "bold"), pady=14).pack()

        # ── Cartes de choix ───────────────────────────────────────────────
        frame_cartes = tk.Frame(self, padx=20)
        frame_cartes.pack(fill=tk.X)

        for val, info in self.ANNEXES.items():
            self._carte(frame_cartes, val, info)

        # ── Dossier de base ──────────────────────────────────────────────────
        tk.Label(self, text="Dossier où seront classés vos documents",
                 font=("", 12, "bold")).pack(pady=(14, 6))
        frame_dossier = tk.Frame(self, padx=20)
        frame_dossier.pack(fill=tk.X)
        self._var_dossier = tk.StringVar()
        tk.Entry(frame_dossier, textvariable=self._var_dossier, width=45).pack(
            side=tk.LEFT, fill=tk.X, expand=True)
        tk.Button(frame_dossier, text="Parcourir...",
                  command=self._choisir_dossier).pack(side=tk.LEFT, padx=(6, 0))
        tk.Label(self, text="Optionnel ici — configurable plus tard dans Paramètres.",
                 font=("", 8), fg="#777").pack(pady=(2, 0))

        # ── Note ──────────────────────────────────────────────────────────
        tk.Label(self,
                 text="Ces informations sont stockées dans votre configuration\n"
                      "et peuvent être modifiées à tout moment dans Outils → Paramètres\n"
                      "(qui donne aussi accès à Boost IA et à l'import agenda Google).",
                 font=("", 8), fg="#777", justify=tk.CENTER).pack(pady=(8, 4))

        tk.Label(self,
                 text="⚠ Les calculs sont des estimations : ni conseil juridique, ni décision\n"
                      "de France Travail. Logiciel libre (AGPL-3.0) fourni sans garantie.",
                 font=("", 8, "bold"), fg="#B26A00", justify=tk.CENTER).pack(pady=(0, 4))

        # ── Bouton valider ────────────────────────────────────────────────
        self.btn_ok = tk.Button(self,
                                text="Démarrer IntermitDoc",
                                command=self._valider,
                                bg="#1A237E", fg="white",
                                font=("", 10, "bold"),
                                padx=20, pady=8,
                                state=tk.DISABLED)
        self.btn_ok.pack(pady=(4, 16))

    def _choisir_dossier(self):
        d = filedialog.askdirectory(parent=self)
        if d:
            self._var_dossier.set(d)

    def _carte(self, parent, val: str, info: dict):
        """Crée une carte cliquable pour un choix d'annexe."""
        couleur = info["couleur"]

        frame = tk.Frame(parent, relief=tk.GROOVE, bd=2,
                         cursor="hand2", padx=12, pady=8)
        frame.pack(fill=tk.X, pady=6)

        # Indicateur radio
        rb = tk.Radiobutton(frame, variable=self._var, value=val,
                            command=lambda v=val: self._selectionner(v),
                            bg=frame.cget("bg"))
        rb.pack(side=tk.LEFT, padx=(0, 8))

        inner = tk.Frame(frame)
        inner.pack(side=tk.LEFT, fill=tk.X, expand=True)

        lbl_titre = tk.Label(inner, text=info["label"],
                             font=("", 10, "bold"), fg=couleur,
                             anchor="w")
        lbl_titre.pack(fill=tk.X)

        lbl_desc = tk.Label(inner, text=info["desc"],
                            font=("", 9), fg="#444",
                            justify=tk.LEFT, anchor="w")
        lbl_desc.pack(fill=tk.X)

        # Rendre toute la carte cliquable
        for widget in (frame, inner, lbl_titre, lbl_desc):
            widget.bind("<Button-1>", lambda e, v=val: self._clic_carte(v))

        # Stocker la frame pour changer sa bordure à la sélection
        if not hasattr(self, "_frames_cartes"):
            self._frames_cartes = {}
        self._frames_cartes[val] = (frame, couleur)

    def _clic_carte(self, val: str):
        self._var.set(val)
        self._selectionner(val)

    def _selectionner(self, val: str):
        self.annexe_choisie = val
        self.btn_ok.config(state=tk.NORMAL)
        # Mettre en évidence la carte sélectionnée
        for v, (frame, couleur) in self._frames_cartes.items():
            if v == val:
                frame.config(relief=tk.SOLID, bd=2,
                             bg="#F3F4FF" if val != "8+10" else "#F1FFF3")
            else:
                frame.config(relief=tk.GROOVE, bd=2, bg="SystemButtonFace")

    def _valider(self):
        if self.annexe_choisie:
            self.dossier_choisi = self._var_dossier.get().strip()
            self.destroy()


# ---------------------------------------------------------------------------
# Fenêtre "Mises à jour"
# ---------------------------------------------------------------------------
class FenetreMisesAJour(tk.Toplevel):
    """Dialog to check for and apply updates from GitHub Releases."""

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Mises à jour — IntermitDoc")
        self.resizable(False, False)
        self.grab_set()

        self._release_info = None
        self._bat_path = None

        pad = {"padx": 16, "pady": 8}

        # Version actuelle
        frm_ver = tk.Frame(self)
        frm_ver.pack(fill=tk.X, **pad)
        tk.Label(frm_ver, text="Version installée :", font=("", 10)).pack(side=tk.LEFT)
        tk.Label(frm_ver, text=__version__, font=("", 10, "bold")).pack(side=tk.LEFT, padx=6)

        # Version disponible
        frm_dispo = tk.Frame(self)
        frm_dispo.pack(fill=tk.X, padx=16, pady=(0, 4))
        tk.Label(frm_dispo, text="Version disponible :").pack(side=tk.LEFT)
        self._lbl_dispo = tk.Label(frm_dispo, text="—", font=("", 10, "bold"))
        self._lbl_dispo.pack(side=tk.LEFT, padx=6)

        # Notes de version
        self._txt_notes = scrolledtext.ScrolledText(
            self, height=8, width=52, state="disabled", wrap=tk.WORD
        )
        self._txt_notes.pack(padx=16, pady=4)

        # Barre de progression
        self._progress = ttk.Progressbar(self, length=380, mode="determinate")
        self._progress.pack(padx=16, pady=(4, 0))
        self._lbl_status = tk.Label(self, text="")
        self._lbl_status.pack(padx=16, pady=(2, 8))

        # Boutons
        frm_btn = tk.Frame(self)
        frm_btn.pack(pady=(0, 12))
        self._btn_check = ttk.Button(frm_btn, text="Vérifier",    command=self._verifier)
        self._btn_check.pack(side=tk.LEFT, padx=6)
        self._btn_update = ttk.Button(frm_btn, text="Mettre à jour", command=self._mettre_a_jour, state="disabled")
        self._btn_update.pack(side=tk.LEFT, padx=6)
        ttk.Button(frm_btn, text="Fermer", command=self.destroy).pack(side=tk.LEFT, padx=6)

        self._centrer()
        # Lancer la vérification automatiquement
        self.after(100, self._verifier)

    def _centrer(self):
        self.update_idletasks()
        x = self.master.winfo_x() + (self.master.winfo_width()  - self.winfo_width())  // 2
        y = self.master.winfo_y() + (self.master.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{x}+{y}")

    def _verifier(self):
        self._btn_check.config(state="disabled")
        self._lbl_status.config(text="Vérification en cours…")
        threading.Thread(target=self._check_thread, daemon=True).start()

    def _check_thread(self):
        try:
            info = updater.check_for_update()
            self.after(0, self._on_check_done, info, None)
        except Exception as exc:
            self.after(0, self._on_check_done, None, str(exc))

    def _on_check_done(self, info, error):
        self._btn_check.config(state="normal")
        if error:
            self._lbl_status.config(text=f"Erreur : {error}")
            return
        if info is None:
            self._lbl_dispo.config(text=__version__)
            self._lbl_status.config(text="Vous avez la dernière version.")
            return
        self._release_info = info
        self._lbl_dispo.config(text=info["version"])
        self._lbl_status.config(text="Mise à jour disponible !")
        self._btn_update.config(state="normal" if info["url"] else "disabled")
        notes = info.get("notes", "") or "Aucune note de version."
        self._txt_notes.config(state="normal")
        self._txt_notes.delete("1.0", tk.END)
        self._txt_notes.insert(tk.END, notes)
        self._txt_notes.config(state="disabled")

    def _mettre_a_jour(self):
        if not self._release_info or not self._release_info.get("url"):
            return
        self._btn_update.config(state="disabled")
        self._btn_check.config(state="disabled")
        self._lbl_status.config(text="Téléchargement…")
        self._progress["value"] = 0
        updater.download_and_apply(
            url=self._release_info["url"],
            progress_cb=self._on_progress,
            done_cb=self._on_done,
            error_cb=self._on_error,
        )

    def _on_progress(self, ratio: float):
        self.after(0, lambda: self._progress.config(value=int(ratio * 100)))

    def _on_done(self, bat_path: str):
        self._bat_path = bat_path
        self.after(0, self._proposer_redemarrage)

    def _on_error(self, msg: str):
        self.after(0, lambda: self._lbl_status.config(text=f"Erreur : {msg}"))
        self.after(0, lambda: self._btn_update.config(state="normal"))

    def _proposer_redemarrage(self):
        self._lbl_status.config(text="Téléchargement terminé.")
        ok = messagebox.askyesno(
            "Redémarrer",
            "La mise à jour est prête.\n\nL'application va se fermer et redémarrer automatiquement.\n\nContinuer ?",
            parent=self,
        )
        if ok:
            updater.launch_updater_and_exit(self._bat_path)
