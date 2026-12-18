# -*- coding: utf-8 -*-
"""Tab 6 — Ranger mes dossiers (scan et déplacement)."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path

from config import MOIS_DOSSIERS, logger
from classifier import synchroniser_aem_vers_bp

from ui.commun import _installer_tri, DialogueRapport

# ---------------------------------------------------------------------------
# Onglet Scan & Déplacement
# ---------------------------------------------------------------------------
class OngletScan(tk.Frame):
    """
    Scanne un dossier source à la recherche de fichiers déjà classifiés
    (nommés selon la convention IntermitDoc) et les déplace vers le dossier
    de base en respectant la structure ANNEE/MM Mois/TYPE/.
    """

    COL = [
        ("type",       "Type",        50),
        ("date_debut", "Date début",  95),
        ("employeur",  "Employeur",  200),
        ("heures",     "Heures",      60),
        ("salaire",    "Salaire",     80),
        ("source",     "Fichier source", 300),
        ("statut",     "Statut",      100),
    ]

    def __init__(self, parent, cfg_getter, **kwargs):
        super().__init__(parent, **kwargs)
        self._cfg_getter = cfg_getter
        self._docs: list = []   # [{"info": dict, "chemin": str, "statut": str}, ...]
        self._construire()

    def _construire(self):
        # ── Barre du haut ──────────────────────────────────────────────────
        frame_top = tk.LabelFrame(self, text="Dossiers", padx=8, pady=6)
        frame_top.pack(fill=tk.X, padx=10, pady=(8, 4))

        # Dossier source
        row1 = tk.Frame(frame_top)
        row1.pack(fill=tk.X, pady=2)
        tk.Label(row1, text="Dossier à scanner :", width=18, anchor="w").pack(side=tk.LEFT)
        self.var_source = tk.StringVar()
        tk.Entry(row1, textvariable=self.var_source, width=55).pack(
            side=tk.LEFT, padx=4, fill=tk.X, expand=True)
        tk.Button(row1, text="Parcourir...",
                  command=self._choisir_source).pack(side=tk.LEFT, padx=2)
        tk.Button(row1, text="🔍 Scanner",
                  command=self._scanner,
                  bg="#1976D2", fg="white", padx=8).pack(side=tk.LEFT, padx=4)

        # Dossier de sortie
        row2 = tk.Frame(frame_top)
        row2.pack(fill=tk.X, pady=2)
        tk.Label(row2, text="Dossier de sortie :", width=18, anchor="w").pack(side=tk.LEFT)
        cfg = self._cfg_getter()
        self.var_sortie = tk.StringVar(value=cfg.get("dossier_base", ""))
        tk.Entry(row2, textvariable=self.var_sortie, width=55).pack(
            side=tk.LEFT, padx=4, fill=tk.X, expand=True)
        tk.Button(row2, text="Parcourir...",
                  command=self._choisir_sortie).pack(side=tk.LEFT, padx=2)
        tk.Label(row2, text="(dossier de base par défaut)",
                 fg="#888", font=("", 8)).pack(side=tk.LEFT, padx=6)

        # ── Rattrapage heures/salaire AEM → BP ───────────────────────────────
        row3 = tk.Frame(frame_top)
        row3.pack(fill=tk.X, pady=(6, 2))
        tk.Button(row3, text="🔗 Synchroniser AEM ↔ BP (heures/salaire)",
                  command=self._synchroniser_aem_bp,
                  bg="#5E35B1", fg="white", padx=8).pack(side=tk.LEFT)
        tk.Label(row3,
                 text="Complète les BP dont les heures/salaire manquent, "
                      "à partir de l'AEM du même mois/employeur.",
                 fg="#888", font=("", 8)).pack(side=tk.LEFT, padx=6)

        # ── Tableau ────────────────────────────────────────────────────────
        frame_tree = tk.LabelFrame(self, text="Fichiers classifiés trouvés", padx=4, pady=4)
        frame_tree.pack(fill=tk.BOTH, expand=True, padx=10, pady=4)

        sv = tk.Scrollbar(frame_tree, orient=tk.VERTICAL)
        sh = tk.Scrollbar(frame_tree, orient=tk.HORIZONTAL)
        self.tree = ttk.Treeview(
            frame_tree,
            columns=[c[0] for c in self.COL],
            show="headings",
            yscrollcommand=sv.set,
            xscrollcommand=sh.set,
            selectmode="extended",
        )
        sv.config(command=self.tree.yview)
        sh.config(command=self.tree.xview)
        for col_id, col_titre, col_larg in self.COL:
            self.tree.column(col_id, width=col_larg, minwidth=40,
                             stretch=(col_id in ("employeur", "source")))
            self.tree.heading(col_id, text=col_titre)
        self.tree.tag_configure("ok",      background="#E8F5E9")
        self.tree.tag_configure("erreur",  background="#FFEBEE")
        self.tree.tag_configure("deplace", background="#E3F2FD", foreground="#555")
        self.tree.grid(row=0, column=0, sticky="nsew")
        sv.grid(row=0, column=1, sticky="ns")
        sh.grid(row=1, column=0, sticky="ew")
        frame_tree.grid_rowconfigure(0, weight=1)
        frame_tree.grid_columnconfigure(0, weight=1)

        self._tri = _installer_tri(self.tree,
                                   [c[0] for c in self.COL if c[0] != "statut"])

        # ── Pied ───────────────────────────────────────────────────────────
        frame_pied = tk.Frame(self, pady=6)
        frame_pied.pack(fill=tk.X, padx=10)

        self._lbl_pied = tk.Label(frame_pied, text="Aucun fichier scanné.", fg="#555", font=("", 9))
        self._lbl_pied.pack(side=tk.LEFT)

        tk.Button(frame_pied, text="Tout sélectionner",
                  command=self._tout_selectionner).pack(side=tk.RIGHT, padx=4)
        tk.Button(frame_pied, text="📦 Déplacer la sélection",
                  command=self._deplacer_selection,
                  bg="#2E7D32", fg="white", padx=10, pady=4,
                  font=("", 9, "bold")).pack(side=tk.RIGHT, padx=4)

    # ── Actions ──────────────────────────────────────────────────────────────

    def _choisir_source(self):
        d = filedialog.askdirectory(title="Dossier à scanner")
        if d:
            self.var_source.set(d)

    def _choisir_sortie(self):
        d = filedialog.askdirectory(title="Dossier de sortie (dossier de base)")
        if d:
            self.var_sortie.set(d)

    def _synchroniser_aem_bp(self):
        cfg = self._cfg_getter()
        dossier = self.var_sortie.get().strip() or cfg.get("dossier_base", "")
        if not dossier or not Path(dossier).is_dir():
            messagebox.showwarning(
                "Dossier invalide",
                "Sélectionnez un dossier de sortie valide.", parent=self)
            return
        if not messagebox.askyesno(
            "Synchroniser AEM ↔ BP",
            f"Parcourir {dossier} et compléter les BP dont les heures/salaire "
            "manquent avec les valeurs de l'AEM correspondant (même mois, "
            "même employeur) ?\n\nLes fichiers déjà complets ne sont pas "
            "modifiés.", parent=self):
            return
        rapport = synchroniser_aem_vers_bp(dossier)
        n_sync = len(rapport["synchronises"])
        n_sans = len(rapport["sans_correspondance"])
        detail = ""
        if rapport["synchronises"]:
            detail += "Synchronisés :\n" + "\n".join(
                f"  • {n}" for n in rapport["synchronises"][:30])
            if n_sync > 30:
                detail += f"\n  … et {n_sync - 30} de plus"
        if rapport["sans_correspondance"]:
            if detail:
                detail += "\n\n"
            detail += "Sans AEM correspondant :\n" + "\n".join(
                f"  • {n}" for n in rapport["sans_correspondance"][:15])
            if n_sans > 15:
                detail += f"\n  … et {n_sans - 15} de plus"
        messagebox.showinfo(
            "Synchronisation terminée",
            f"{n_sync} BP complété(s).\n{n_sans} sans AEM correspondant.\n\n"
            + (detail or "Tous les BP étaient déjà complets."),
            parent=self)

    def _scanner(self):
        source = self.var_source.get().strip()
        if not source or not Path(source).is_dir():
            messagebox.showwarning("Dossier invalide",
                "Sélectionnez un dossier source valide.", parent=self)
            return

        # Mettre à jour le dossier de sortie depuis la config si vide
        if not self.var_sortie.get().strip():
            cfg = self._cfg_getter()
            self.var_sortie.set(cfg.get("dossier_base", ""))

        # Vider le tableau
        for item in self.tree.get_children():
            self.tree.delete(item)
        self._docs.clear()

        from classifier import lire_metadata_intermitdoc

        base = Path(source)
        trouves = 0
        for pdf in sorted(base.rglob("*.pdf")):
            # Détection uniquement par métadonnée PDF IntermitDoc
            meta = lire_metadata_intermitdoc(str(pdf))
            if not meta:
                continue

            annee = meta.get("annee", "")
            mois  = meta.get("mois",  "")
            # Contrat chevauchant deux mois (AEM) : la date de début a son
            # propre mois/année si différent du mois de classement.
            annee_d = meta.get("annee_debut", "") or annee
            mois_d  = meta.get("mois_debut", "") or mois
            jour_debut = meta.get("date_debut", "")
            jour_fin   = meta.get("date_fin", "") or jour_debut
            info = {
                "type":       meta.get("type", ""),
                "date_debut": (f"{annee_d}-{mois_d}-{jour_debut}" if jour_debut
                               else f"{annee}-{mois}-01" if annee and mois else ""),
                "date_fin":   f"{annee}-{mois}-{jour_fin}" if jour_fin else "",
                "employeur":  meta.get("employeur", ""),
                "heures":     meta.get("heures", ""),
                "salaire":    meta.get("salaire", ""),
                "annee":      annee,
                "mois":       mois,
            }

            if not info.get("type") or info.get("type") == "INCONNU":
                continue

            doc = {"info": info, "chemin": str(pdf), "statut": "En attente"}
            self._docs.append(doc)
            h = info.get("heures", "")
            s = info.get("salaire", "")
            statut_lbl = "✓ métadonnée"
            self.tree.insert("", tk.END, iid=str(len(self._docs) - 1), values=(
                info.get("type", ""),
                info.get("date_debut", ""),
                info.get("employeur", ""),
                f"{h}h" if h else "—",
                f"{s}€" if s else "—",
                str(pdf),
                statut_lbl,
            ), tags=("ok",))
            trouves += 1

        self._lbl_pied.config(
            text=f"{trouves} fichier(s) IntermitDoc trouvé(s) — "
                 "sélectionnez puis cliquez Déplacer.")
        if trouves:
            self._tout_selectionner()

    def _tout_selectionner(self):
        for item in self.tree.get_children():
            self.tree.selection_add(item)

    def _deplacer_selection(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Rien sélectionné",
                "Sélectionnez d'abord les fichiers à déplacer.", parent=self)
            return

        sortie = self.var_sortie.get().strip()
        if not sortie:
            messagebox.showwarning("Dossier de sortie manquant",
                "Configurez le dossier de sortie (dossier de base).", parent=self)
            return

        if not messagebox.askyesno(
            "Confirmer le déplacement",
            f"Déplacer {len(sel)} fichier(s) vers la structure IntermitDoc ?\n\nCette action est irréversible.",
            icon="warning",
            parent=self,
        ):
            return

        base_sortie = Path(sortie)
        nb_ok = nb_err = 0

        for iid in sel:
            idx = int(iid)
            doc = self._docs[idx]
            if doc["statut"] == "Déplacé":
                continue

            info    = doc["info"]
            chemin  = Path(doc["chemin"])
            type_doc = info.get("type", "INCONNU")
            # Utiliser annee/mois directement (date_debut peut être juste le jour "01")
            annee = info.get("annee", "") or info.get("date_debut", "")[:4] or "0000"
            mois  = info.get("mois",  "") or info.get("date_debut", "")[5:7] or "00"
            nom_mois = MOIS_DOSSIERS.get(mois, mois)

            # Structure : dossier_base / ANNEE / MM Mois / TYPE /
            dest_dossier = base_sortie / annee / nom_mois / type_doc
            dest_dossier.mkdir(parents=True, exist_ok=True)
            dest_fichier = dest_dossier / chemin.name

            # Éviter d'écraser si identique
            if dest_fichier == chemin:
                doc["statut"] = "Déjà en place"
                self._maj_ligne(iid, "Déjà en place", "deplace")
                nb_ok += 1
                continue

            try:
                import shutil
                shutil.move(str(chemin), str(dest_fichier))
                doc["statut"] = "Déplacé"
                doc["chemin"] = str(dest_fichier)
                self._maj_ligne(iid, f"→ {annee}/{nom_mois}/{type_doc}", "deplace")
                logger.info(f"[Scan] Déplacé : {Path(chemin).name} -> {annee}/{nom_mois}/{type_doc}/")
                nb_ok += 1
            except Exception as e:
                doc["statut"] = f"Erreur"
                self._maj_ligne(iid, f"Erreur: {str(e)[:30]}", "erreur")
                logger.error(f"[Scan] Erreur déplacement : {Path(chemin).name} — {e}")
                nb_err += 1

        msg = f"{nb_ok} fichier(s) déplacé(s)."
        if nb_err:
            msg += f"\n{nb_err} erreur(s)."
        self._lbl_pied.config(text=msg)
        if nb_err:
            rapport = msg + "\n\nDétail des erreurs :\n" + "\n".join(
                f"  {self.tree.item(iid, 'values')[0]}" for iid in sel
                if self.tree.item(iid, 'tags') and 'erreur' in self.tree.item(iid, 'tags')
            )
            DialogueRapport.afficher(self, "Déplacement — erreurs", rapport)
        else:
            messagebox.showinfo("Déplacement terminé", msg, parent=self)

    def _maj_ligne(self, iid: str, statut: str, tag: str):
        vals = list(self.tree.item(iid, "values"))
        vals[6] = statut
        self.tree.item(iid, values=vals, tags=(tag,))
