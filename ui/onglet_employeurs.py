# -*- coding: utf-8 -*-
"""Tab 7 — Employeurs: employer list CRUD and merge."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from pathlib import Path

import theme as TH
from config import (
    charger_config,
    charger_employeurs,
    sauvegarder_employeurs,
    charger_traites,
    logger,
)

from ui.commun import _parser_nom_doc, DialogueRapport

# ---------------------------------------------------------------------------
# Utilitaire distance Levenshtein (détection doublons employeurs)
# ---------------------------------------------------------------------------
def _levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        curr = [i + 1]
        for j, cb in enumerate(b):
            curr.append(min(prev[j + 1] + 1, curr[j] + 1,
                            prev[j] + (0 if ca == cb else 1)))
        prev = curr
    return prev[-1]


class DialogueFusionEmployeurs(tk.Toplevel):
    """
    2 colonnes :
      - Gauche  : sélection multiple des noms à fusionner (sources)
      - Droite  : sélection du nom cible à conserver
    Double-clic sur un nom → affiche les PDFs liés.
    """

    def __init__(self, parent, employeurs: list, dossier_base: str, callback):
        super().__init__(parent)
        self.title("Fusionner des employeurs")
        self.resizable(True, True)
        self.geometry("780x520")
        self.grab_set()
        self._employeurs   = list(employeurs)
        self._dossier_base = dossier_base
        self._callback     = callback
        self._construire()

    def _construire(self):
        self.configure(bg=TH.SURFACE)
        page = tk.Frame(self, bg=TH.SURFACE)
        page.pack(fill=tk.BOTH, expand=True, padx=20, pady=(16, 12))
        TH.libelle(page, "Fusionner des employeurs", "section").pack(anchor="w")
        TH.libelle(page, "Colonne gauche : les noms à supprimer (Ctrl+clic = plusieurs). "
                         "Colonne droite : le nom à conserver. "
                         "Double-clic sur un nom pour voir ses documents.",
                   "secondaire", justify="left", wraplength=700).pack(anchor="w", pady=(2, 10))

        frame_listes = tk.Frame(page, bg=TH.SURFACE)
        frame_listes.pack(fill=tk.BOTH, expand=True)
        frame_listes.columnconfigure(0, weight=1)
        frame_listes.columnconfigure(2, weight=1)
        frame_listes.rowconfigure(0, weight=1)

        carte_g = TH.Carte(frame_listes, padding=12)
        carte_g.grid(row=0, column=0, sticky="nsew")
        TH.libelle(carte_g.inner, "Noms à fusionner (sources)", "gras",
                   fg=TH.DANGER).pack(anchor="w", pady=(0, 6))
        zone_g = tk.Frame(carte_g.inner, bg=TH.CARD)
        zone_g.pack(fill=tk.BOTH, expand=True)
        sb_g = ttk.Scrollbar(zone_g)
        self._lb_sources = tk.Listbox(zone_g, selectmode=tk.MULTIPLE,
                                      yscrollcommand=sb_g.set, exportselection=False,
                                      font=TH.FONT_MONO_MED, activestyle="none", height=16)
        sb_g.config(command=self._lb_sources.yview)
        sb_g.pack(side=tk.RIGHT, fill=tk.Y)
        self._lb_sources.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._lb_sources.bind("<Double-1>", lambda e: self._voir_docs(self._lb_sources))

        TH.libelle(frame_listes, "→", "section").grid(row=0, column=1, padx=10)

        carte_d = TH.Carte(frame_listes, padding=12)
        carte_d.grid(row=0, column=2, sticky="nsew")
        TH.libelle(carte_d.inner, "Nom à conserver (cible)", "gras",
                   fg=TH.SUCCESS).pack(anchor="w", pady=(0, 6))
        zone_d = tk.Frame(carte_d.inner, bg=TH.CARD)
        zone_d.pack(fill=tk.BOTH, expand=True)
        sb_d = ttk.Scrollbar(zone_d)
        self._lb_cible = tk.Listbox(zone_d, selectmode=tk.SINGLE,
                                    yscrollcommand=sb_d.set, exportselection=False,
                                    font=TH.FONT_MONO_MED, activestyle="none", height=16)
        sb_d.config(command=self._lb_cible.yview)
        sb_d.pack(side=tk.RIGHT, fill=tk.Y)
        self._lb_cible.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._lb_cible.bind("<Double-1>", lambda e: self._voir_docs(self._lb_cible))

        for emp in self._employeurs:
            self._lb_sources.insert(tk.END, f"  {emp}")
            self._lb_cible.insert(tk.END, f"  {emp}")

        self._lbl_statut = TH.libelle(page, "", "petit")
        self._lbl_statut.pack(pady=(10, 0))

        frame_btn = tk.Frame(page, bg=TH.SURFACE)
        frame_btn.pack(pady=(8, 0))
        TH.bouton(frame_btn, "Fusionner", self._appliquer, principal=True).pack(
            side=tk.LEFT, padx=6)
        TH.bouton(frame_btn, "Annuler", self.destroy).pack(side=tk.LEFT, padx=6)

        self._lb_sources.bind("<<ListboxSelect>>", self._maj_statut)
        self._lb_cible.bind("<<ListboxSelect>>",   self._maj_statut)

    def _maj_statut(self, *_):
        sources = [self._employeurs[i] for i in self._lb_sources.curselection()]
        cibles  = [self._employeurs[i] for i in self._lb_cible.curselection()]
        if sources and cibles:
            cible = cibles[0]
            srcs  = [s for s in sources if s != cible]
            if srcs:
                self._lbl_statut.config(
                    text=f"{len(srcs)} source(s) → \"{cible}\"", fg=TH.PRIMARY)
                return
        self._lbl_statut.config(text="Sélectionnez des sources (gauche) et une cible (droite)",
                                fg=TH.TEXT_MUTED)

    def _voir_docs(self, listbox: tk.Listbox):
        """Ouvre une fenêtre listant les PDFs liés à l'employeur double-cliqué."""
        sel = listbox.curselection()
        if not sel:
            return
        emp = self._employeurs[sel[-1]]
        if not self._dossier_base:
            messagebox.showinfo("Dossier non configuré",
                "Configurez le dossier de base dans Paramètres.", parent=self)
            return
        base = Path(self._dossier_base)
        pdfs = [str(p) for p in base.rglob("*.pdf") if emp in p.stem]
        if not pdfs:
            messagebox.showinfo(f"Documents — {emp}",
                f"Aucun PDF trouvé avec \"{emp}\" dans le nom.", parent=self)
            return

        dlg = tk.Toplevel(self)
        dlg.title(f"Documents — {emp} ({len(pdfs)} fichier(s))")
        dlg.geometry("700x340")
        dlg.configure(bg=TH.SURFACE)
        sb = ttk.Scrollbar(dlg)
        lb = tk.Listbox(dlg, yscrollcommand=sb.set, font=TH.FONT_MONO, height=18)
        sb.config(command=lb.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        lb.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        for p in sorted(pdfs):
            lb.insert(tk.END, p)
        def _ouvrir(event):
            idx = lb.curselection()
            if idx:
                import os
                os.startfile(pdfs[lb.curselection()[0]])
        lb.bind("<Double-1>", _ouvrir)
        TH.libelle(dlg, "Double-clic pour ouvrir un fichier", "petit").pack(pady=(0, 6))

    def _appliquer(self):
        sources_idx = self._lb_sources.curselection()
        cible_idx   = self._lb_cible.curselection()
        if not sources_idx or not cible_idx:
            messagebox.showwarning("Sélection incomplète",
                "Sélectionnez au moins un nom source (gauche) ET le nom cible (droite).",
                parent=self)
            return
        cible   = self._employeurs[cible_idx[0]]
        sources = [self._employeurs[i] for i in sources_idx if self._employeurs[i] != cible]
        if not sources:
            messagebox.showwarning("Rien à fusionner",
                "Les noms source et cible sont identiques.", parent=self)
            return
        resume = "\n".join(f'  "{s}"  →  "{cible}"' for s in sources)
        if messagebox.askyesno("Confirmer la fusion",
                f"Fusionner :\n{resume}\n\nContinuer ?", parent=self):
            fusions = {s: cible for s in sources}
            self._callback(fusions)
            self.destroy()


# ---------------------------------------------------------------------------
# Onglet Employeurs connus
# ---------------------------------------------------------------------------
class OngletEmployeurs(tk.Frame):
    """
    Onglet de gestion de la liste des employeurs connus.
    Ces noms sont cherches directement dans les documents et ont priorite
    sur la detection automatique par Claude.
    """

    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        self.configure(bg=TH.SURFACE)
        self._employeurs = charger_employeurs()
        self._construire()

    def _construire(self):
        page = tk.Frame(self, bg=TH.SURFACE)
        page.pack(fill=tk.BOTH, expand=True, padx=32, pady=(22, 16))

        entete, _sous, actions = TH.entete_page(
            page, "Employeurs",
            "Ces noms sont cherchés dans chaque document et priment sur la détection "
            "automatique. Double-clic pour modifier.")
        entete.pack(fill=tk.X)
        TH.bouton(actions, "Fusionner des doublons…", self._fusionner_doublons).pack(
            side=tk.RIGHT, padx=(8, 0))
        TH.bouton(actions, "Scanner les documents", self._scanner_depuis_docs).pack(
            side=tk.RIGHT)

        saisie = tk.Frame(page, bg=TH.SURFACE)
        saisie.pack(fill=tk.X, pady=(16, 12))
        TH.libelle(saisie, "Ajouter un employeur", "secondaire").pack(side=tk.LEFT)
        self.var_nom = tk.StringVar()
        entry = tk.Entry(saisie, textvariable=self.var_nom, font=TH.FONT_BASE)
        entry.pack(side=tk.LEFT, padx=10, fill=tk.X, expand=True, ipady=4)
        entry.bind("<Return>", lambda e: self._ajouter())
        TH.bouton(saisie, "Ajouter", self._ajouter, principal=True).pack(side=tk.LEFT)

        carte = TH.Carte(page, padding=14)
        carte.pack(fill=tk.X)
        zone = tk.Frame(carte.inner, bg=TH.CARD)
        zone.pack(fill=tk.BOTH, expand=True)
        scrollbar = ttk.Scrollbar(zone)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.listbox = tk.Listbox(
            zone, yscrollcommand=scrollbar.set,
            selectmode=tk.SINGLE, font=TH.FONT_MONO_MED,
            activestyle="none", height=18,
        )
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.listbox.yview)
        self.listbox.bind("<Double-1>", lambda e: self._editer())

        pied = tk.Frame(page, bg=TH.SURFACE)
        pied.pack(fill=tk.X, pady=(12, 0))
        TH.bouton(pied, "Modifier", self._editer).pack(side=tk.LEFT)
        TH.bouton(pied, "Supprimer", self._supprimer).pack(side=tk.LEFT, padx=(8, 0))
        self.lbl_count = TH.libelle(pied, "", "petit")
        self.lbl_count.pack(side=tk.RIGHT)

        self._rafraichir_liste()

    def _rafraichir_liste(self):
        self.listbox.delete(0, tk.END)
        for emp in self._employeurs:
            self.listbox.insert(tk.END, f"  {emp}")
        n = len(self._employeurs)
        self.lbl_count.config(text=f"{n} employeur(s) enregistre(s)")

    def _ajouter(self):
        nom = self.var_nom.get().strip()
        if not nom:
            return
        if nom not in self._employeurs:
            self._employeurs.append(nom)
            self._employeurs.sort()
            sauvegarder_employeurs(self._employeurs)
            self._rafraichir_liste()
            logger.info(f"[Employeur] Ajouté manuellement : {nom}")
        self.var_nom.set("")
        # Selectionner le nouvel employeur
        try:
            idx = self._employeurs.index(nom)
            self.listbox.selection_clear(0, tk.END)
            self.listbox.selection_set(idx)
            self.listbox.see(idx)
        except ValueError:
            pass

    def _editer(self):
        sel = self.listbox.curselection()
        if not sel:
            return
        idx    = sel[0]
        ancien = self._employeurs[idx]
        nouveau = simpledialog.askstring(
            "Modifier",
            "Nouveau nom :",
            initialvalue=ancien,
            parent=self,
        )
        if not nouveau or not nouveau.strip() or nouveau.strip() == ancien:
            return
        nouveau = nouveau.strip()
        self._employeurs[idx] = nouveau
        self._employeurs.sort()
        sauvegarder_employeurs(self._employeurs)
        self._rafraichir_liste()
        logger.info(f"[Employeur] Renommé : '{ancien}' -> '{nouveau}'")
        # Renommer les PDFs et mettre à jour traites.json
        self._appliquer_fusions({ancien: nouveau})

    def _supprimer(self):
        sel = self.listbox.curselection()
        if not sel:
            return
        emp = self._employeurs[sel[0]]
        if messagebox.askyesno("Supprimer", f'Supprimer "{emp}" de la liste ?', parent=self):
            logger.info(f"[Employeur] Supprimé : '{emp}'")
            self._employeurs.pop(sel[0])
            sauvegarder_employeurs(self._employeurs)
            self._rafraichir_liste()

    def _scanner_depuis_docs(self):
        """Scanne les noms de fichiers PDF du dossier de base et extrait les employeurs."""
        cfg = charger_config()
        dossier = cfg.get("dossier_base", "").strip()
        if not dossier:
            dossier = filedialog.askdirectory(
                title="Choisir le dossier de documents classifiés", parent=self)
            if not dossier:
                return

        base = Path(dossier)
        if not base.exists():
            messagebox.showerror("Dossier introuvable", f"Le dossier n'existe pas :\n{dossier}", parent=self)
            return

        # Parser tous les noms de fichiers PDF
        nouveaux = []
        existants_lower = {e.lower() for e in self._employeurs}
        for pdf in base.rglob("*.pdf"):
            info = _parser_nom_doc(pdf.name)
            if not info:
                continue
            emp = info.get("employeur", "").strip()
            if (emp and emp != "INCONNU"
                    and emp.lower() not in existants_lower
                    and emp.lower() not in {n.lower() for n in nouveaux}):
                nouveaux.append(emp)

        if not nouveaux:
            messagebox.showinfo("Scan terminé",
                "Aucun nouvel employeur trouvé dans les noms de fichiers.", parent=self)
            return

        # Afficher la liste et demander confirmation
        resume = "\n".join(f"  • {e}" for e in sorted(nouveaux)[:20])
        if len(nouveaux) > 20:
            resume += f"\n  … et {len(nouveaux) - 20} autre(s)"
        if messagebox.askyesno("Nouveaux employeurs trouvés",
                f"{len(nouveaux)} nouvel(aux) employeur(s) trouvé(s) :\n\n{resume}\n\n"
                "Ajouter tous à la liste ?", parent=self):
            self._employeurs.extend(nouveaux)
            self._employeurs.sort()
            sauvegarder_employeurs(self._employeurs)
            self._rafraichir_liste()
            messagebox.showinfo("Ajout terminé",
                f"{len(nouveaux)} employeur(s) ajouté(s).", parent=self)

    def _fusionner_doublons(self):
        """Ouvre la fenêtre de fusion manuelle à 2 colonnes."""
        if not self._employeurs:
            messagebox.showinfo("Liste vide", "Aucun employeur enregistré.", parent=self)
            return
        cfg = charger_config()
        dossier_base = cfg.get("dossier_base", "")
        DialogueFusionEmployeurs(self, self._employeurs, dossier_base, self._appliquer_fusions)

    def _appliquer_fusions(self, fusions: dict):
        """fusions = {ancien_nom: nom_cible, ...} — met à jour la liste ET renomme les PDFs."""
        for ancien, cible in fusions.items():
            if ancien in self._employeurs and ancien != cible:
                self._employeurs.remove(ancien)
                if cible not in self._employeurs:
                    self._employeurs.append(cible)
        self._employeurs.sort()
        sauvegarder_employeurs(self._employeurs)
        self._rafraichir_liste()

        # Renommer les PDFs classifiés qui contiennent l'ancien nom
        cfg = charger_config()
        dossier_base = cfg.get("dossier_base", "")
        if not dossier_base:
            return
        base = Path(dossier_base)
        if not base.exists():
            return

        # Charger traites.json pour mettre à jour les références après renommage
        traites = charger_traites()

        nb_renommes = 0
        erreurs = []
        for ancien, cible in fusions.items():
            if ancien == cible:
                continue
            for pdf in list(base.rglob("*.pdf")):
                nom = pdf.stem
                if ancien not in nom:
                    continue
                nouveau_nom = nom.replace(ancien, cible) + ".pdf"
                nouveau_chemin = pdf.parent / nouveau_nom
                if nouveau_chemin.resolve() == pdf.resolve():
                    continue
                # Destination existe déjà = doublon, la source est obsolète → supprimer
                if nouveau_chemin.exists():
                    try:
                        pdf.unlink()
                        nb_renommes += 1
                        logger.info(f"[Fusion] Doublon supprimé : {pdf.name}")
                        # Supprimer aussi l'entrée traites.json de l'ancien fichier
                        for empreinte, info in list(traites.items()):
                            if info.get("nom_fichier") == pdf.name:
                                del traites[empreinte]
                                break
                    except Exception as e:
                        erreurs.append(f"{pdf.name} (suppression doublon): {e}")
                        logger.error(f"[Fusion] Erreur suppression doublon : {pdf.name} — {e}")
                    continue
                try:
                    pdf.rename(nouveau_chemin)
                    nb_renommes += 1
                    logger.info(f"[Fusion] Renommé : {pdf.name} -> {nouveau_nom}")
                    # Mettre à jour traites.json : chercher l'entrée par nom_fichier
                    for empreinte, info in traites.items():
                        if info.get("nom_fichier") == pdf.name:
                            info["nom_fichier"] = nouveau_nom
                            info["chemin_destination"] = str(nouveau_chemin)
                            break
                except Exception as e:
                    erreurs.append(f"{pdf.name}: {e}")
                    logger.error(f"[Fusion] Erreur renommage : {pdf.name} — {e}")

        # Sauvegarder traites.json mis à jour
        if nb_renommes:
            from config import TRAITES_FILE
            import json as _json
            with open(TRAITES_FILE, "w", encoding="utf-8") as f:
                _json.dump(traites, f, indent=2, ensure_ascii=False)

        if nb_renommes or erreurs:
            msg = f"{nb_renommes} fichier(s) traité(s) (renommés ou doublons supprimés)."
            if erreurs:
                msg += f"\n\n{len(erreurs)} erreur(s) :\n" + "\n".join(erreurs)
                DialogueRapport.afficher(self, "Fusion — erreurs", msg)
            else:
                messagebox.showinfo("Fusion terminée", msg, parent=self)

    def recharger(self):
        """Recharge depuis le fichier (appele apres import ou modif externe)."""
        self._employeurs = charger_employeurs()
        self._rafraichir_liste()
