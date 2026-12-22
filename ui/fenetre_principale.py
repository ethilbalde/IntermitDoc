# -*- coding: utf-8 -*-
"""Main window and AEM folder helpers."""
import re
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from pathlib import Path

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    DND_DISPONIBLE = True
except ImportError:
    DND_DISPONIBLE = False

import webbrowser
from version import __version__, SOUTIEN_URL
from config import (
    IA_PROVIDERS,
    charger_config,
    sauvegarder_config,
    valider_config,
    appliquer_choix_ia_locale,
    charger_employeurs,
    sauvegarder_employeurs,
    verifier_traite,
    enregistrer_traite,
    sauvegarder_donnees,
    logger,
)
from extractor import (
    ExtracteurPDF,
    extraire_valeurs_aem_page,
    extraire_valeurs_aem_natif,
    page_vers_png,
)
from analyzer import (
    analyser_document_multi,
    analyser_details_aem,
    analyser_details_aem_local,
    local_actif,
    extraire_info_nom_fichier,
    fusionner_info_nom_analyse,
)
from classifier import (
    copier_page_classifiee,
    creer_structure_dossiers,
    _synchroniser_dossier_mois,
)
import are
import theme as TH

from ui.commun import DialogueRapport
from ui.onglet_analyse import (
    DialogueDoublon,
    DialogueDejaTraite,
    LigneTableau,
    TableauPages,
    DialogueInfosManquantes,
)
from ui.onglet_suivi import OngletSuivi
from ui.onglet_employeurs import OngletEmployeurs
from ui.onglet_scan import OngletScan
from ui.onglet_historique import OngletHistorique
from ui.onglet_recap import OngletRecap
from ui.onglet_documents import OngletDocuments
from ui.onglet_revenus import OngletRevenus
from ui.dialogues import (
    DialogueBoostIA,
    DialogueTelechargementModele,
    DialogueParametres,
    DialogueSauvegarde,
    DialogueBienvenue,
    FenetreMisesAJour,
)

# Onglet Calcul — lecture des AEM depuis un dossier, totaux, total.txt
# ---------------------------------------------------------------------------
_RE_AEM = re.compile(
    r'^\[AEM\]\s+'
    r'(\d{4}-\d{2}-\d{2}(?:_\d{2})?)'          # date
    r'\s+(.*?)'                                   # employeur
    r'(?:\s+(\d+(?:\.\d+)?)h)?'                  # heures (optionnel)
    r'(?:\s+(\d+(?:\.\d+)?)EUR)?'                # salaire (optionnel)
    r'\.pdf$',
    re.IGNORECASE
)


def _scanner_aem_dossier(dossier: str) -> list:
    """
    Scanne un dossier (et son sous-dossier AEM/) pour les fichiers [AEM]*.pdf.
    Retourne une liste de dicts tries par date, sans doublons.
    """
    trouves = {}
    for rep in [Path(dossier), Path(dossier) / "AEM"]:
        if not rep.is_dir():
            continue
        for f in sorted(rep.iterdir()):
            if f.is_file() and f.name not in trouves:
                info = _parser_nom_aem(f.name)
                if info:
                    trouves[f.name] = info
    return sorted(trouves.values(), key=lambda x: x["date"])


def _ecrire_total_txt(dossier: str, contrats: list, annee: str = "") -> str:
    """
    Cree ou ecrase total.txt dans le dossier donne.
    Groupe les contrats par mois avec sous-totaux.
    Retourne le chemin du fichier cree.
    """
    from datetime import date as _d
    titre = f"RECAPITULATIF ANNUEL AEM — {annee}" if annee else "RECAPITULATIF DES CONTRATS AEM"
    lignes = [
        "=" * 65,
        titre,
        f"Genere le {_d.today().strftime('%d/%m/%Y')}  —  {dossier}",
        "=" * 65,
        "",
    ]

    total_h = total_eur = 0.0
    mois_courant = None
    mois_h = mois_eur = 0.0
    NOMS_MOIS = {
        "01": "Janvier", "02": "Fevrier",  "03": "Mars",     "04": "Avril",
        "05": "Mai",     "06": "Juin",     "07": "Juillet",  "08": "Aout",
        "09": "Septembre","10": "Octobre", "11": "Novembre", "12": "Decembre",
    }

    for c in contrats:
        mois_doc = c.get("annee_mois", c["date"][:7])   # "2026-05"
        mois_num = mois_doc[5:7] if len(mois_doc) >= 7 else "??"

        if mois_doc != mois_courant:
            # Sous-total du mois précédent
            if mois_courant is not None:
                lignes += [
                    f"  {'— Sous-total':<50}  {mois_h:>7g}h  {mois_eur:>10g} EUR",
                    "",
                ]
            mois_courant = mois_doc
            mois_h = mois_eur = 0.0
            nom_mois = NOMS_MOIS.get(mois_num, mois_num)
            lignes.append(f"── {mois_doc[:4]}/{mois_num}  {nom_mois} {'─' * 40}")

        h   = c["heures"]  or "?"
        sal = c["salaire"] or "?"
        lignes.append(f"  {c['date']:<18}  {c['employeur']:<28}  {h:>6}h  {sal:>10} EUR")
        try:
            mois_h   += float(c["heures"])
            total_h  += float(c["heures"])
        except (ValueError, TypeError):
            pass
        try:
            mois_eur  += float(c["salaire"])
            total_eur += float(c["salaire"])
        except (ValueError, TypeError):
            pass

    # Sous-total dernier mois
    if mois_courant is not None:
        lignes += [
            f"  {'— Sous-total':<50}  {mois_h:>7g}h  {mois_eur:>10g} EUR",
            "",
        ]

    lignes += [
        "=" * 65,
        f"TOTAL HEURES    : {total_h:g} h",
        f"TOTAL SALAIRE   : {total_eur:g} EUR",
        f"NOMBRE CONTRATS : {len(contrats)}",
        "=" * 65,
    ]
    chemin = Path(dossier) / "total.txt"
    chemin.write_text("\n".join(lignes), encoding="utf-8")
    return str(chemin)


def _parser_nom_aem(nom: str) -> dict | None:
    """
    Parse un nom de fichier AEM.
    Ex : [AEM] 2026-05-01_31 LaVouivre 151h 2500EUR.pdf
    Retourne None si le nom ne correspond pas.
    """
    m = _RE_AEM.match(nom)
    if not m:
        return None
    date_str  = m.group(1)  # "2026-05-01_31"
    employeur = m.group(2).strip()
    heures    = m.group(3) or ""
    salaire   = m.group(4) or ""
    # Annee-mois pour le tri : "2026-05"
    annee_mois = date_str[:7]
    return {
        "nom":       nom,
        "date":      date_str,
        "annee_mois":annee_mois,
        "employeur": employeur,
        "heures":    heures,
        "salaire":   salaire,
    }


# ---------------------------------------------------------------------------
_ICONES_MDL2 = {
    "droits": "\uE8EF", "analyse": "\uE898", "historique": "\uE81C",
    "documents": "\uE8A5", "bilan": "\uE787", "revenus": "\uE8C7",
    "scan": "\uE8B7", "employeurs": "\uE716", "parametres": "\uE713",
    "theme": "\uE706", "soutien": "\uEB51",
}
_ICONES_TEXTE = {
    "droits": "◔", "analyse": "⇩", "historique": "☰", "documents": "▤",
    "bilan": "◫", "revenus": "€", "scan": "⇄", "employeurs": "☺",
    "parametres": "⚙", "theme": "◐", "soutien": "♥",
}


def _police_icones(root: tk.Misc) -> str | None:
    """Windows icon font if installed (Win11: Fluent Icons, Win10: MDL2)."""
    import tkinter.font as tkfont
    familles = set(tkfont.families(root))
    for nom in ("Segoe Fluent Icons", "Segoe MDL2 Assets"):
        if nom in familles:
            return nom
    return None


class NavigationLaterale(tk.Frame):
    """Left sidebar replacing ttk.Notebook: one row per page, pages stacked on the right."""

    LARGEUR = 240

    def __init__(self, parent, conteneur: tk.Frame, on_change=None):
        super().__init__(parent, width=self.LARGEUR)
        self.pack_propagate(False)
        self._conteneur = conteneur
        self._on_change = on_change
        self._pages: list[tuple[tk.Widget, tk.Frame]] = []
        self._courante: tk.Widget | None = None
        self._police_icones = _police_icones(self)

        self.entete = tk.Frame(self)
        self.entete.pack(fill=tk.X, padx=20, pady=(22, 0))
        self.lbl_nom = tk.Label(self.entete, text="IntermitDoc", font=TH.FONT_BRAND, anchor="w")
        self.lbl_nom.pack(anchor="w")
        self.lbl_sous_titre = tk.Label(self.entete, text="", font=TH.FONT_SMALL, anchor="w")
        self.lbl_sous_titre.pack(anchor="w")

        self.zone_action = tk.Frame(self)
        self.zone_action.pack(fill=tk.X, padx=20, pady=(16, 14))

        self.zone_liens = tk.Frame(self)
        self.zone_liens.pack(fill=tk.X, padx=10)

        self.pied = tk.Frame(self)
        self.pied.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=(6, 14))
        self.separateur = tk.Frame(self, height=1)
        self.separateur.pack(side=tk.BOTTOM, fill=tk.X, padx=20)
        self.recolorer()

    def _icone(self, cle: str) -> tuple[str, tuple]:
        if self._police_icones:
            return _ICONES_MDL2[cle], (self._police_icones, 11)
        return _ICONES_TEXTE[cle], (TH.FONT_FAMILY, 11)

    def _ligne(self, parent, cle: str, texte: str, commande, petite: bool = False) -> tk.Frame:
        ligne = tk.Frame(parent, cursor="hand2")
        ligne.pack(fill=tk.X, pady=1)
        barre = tk.Frame(ligne, width=3)
        barre.pack(side=tk.LEFT, fill=tk.Y)
        glyphe, police = self._icone(cle)
        ico = tk.Label(ligne, text=glyphe, font=police, width=2)
        ico.pack(side=tk.LEFT, padx=(10, 6), pady=7 if petite else 9)
        lbl = tk.Label(ligne, text=texte, font=TH.FONT_SMALL if petite else TH.FONT_NAV, anchor="w")
        lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ligne._barre, ligne._ico, ligne._lbl, ligne._petite = barre, ico, lbl, petite
        for w in (ligne, ico, lbl):
            w.bind("<Button-1>", lambda _e: commande())
            w.bind("<Enter>", lambda _e, l=ligne: self._survol(l, True))
            w.bind("<Leave>", lambda _e, l=ligne: self._survol(l, False))
        return ligne

    def ajouter(self, page: tk.Widget, cle: str, texte: str) -> None:
        ligne = self._ligne(self.zone_liens, cle, texte, lambda p=page: self.select(p))
        self._pages.append((page, ligne))
        if self._courante is None:
            self.select(page)

    def ajouter_pied(self, cle: str, texte: str, commande) -> tk.Frame:
        return self._ligne(self.pied, cle, texte, commande, petite=True)

    def select(self, page: tk.Widget | None = None):
        """Same contract as ttk.Notebook.select(): no argument returns the current page."""
        if page is None:
            return self._courante
        if page is self._courante:
            return page
        if self._courante is not None:
            self._courante.pack_forget()
        page.pack(in_=self._conteneur, fill=tk.BOTH, expand=True)
        self._courante = page
        self._peindre_lignes()
        if self._on_change:
            self._on_change()
        return page

    def _survol(self, ligne: tk.Frame, dedans: bool) -> None:
        if any(l is ligne and p is self._courante for p, l in self._pages):
            return
        fond = TH.SIDEBAR_HOVER if dedans else TH.SIDEBAR
        for w in (ligne, ligne._ico, ligne._lbl, ligne._barre):
            w.configure(bg=fond)

    def _peindre_lignes(self) -> None:
        for page, ligne in self._pages:
            active = page is self._courante
            fond = TH.SIDEBAR_SEL if active else TH.SIDEBAR
            texte = TH.TEXT_PRIMARY if active else TH.TEXT_SECONDARY
            ligne.configure(bg=fond)
            ligne._barre.configure(bg=TH.PRIMARY if active else fond)
            ligne._ico.configure(bg=fond, fg=texte)
            ligne._lbl.configure(bg=fond, fg=texte,
                                 font=TH.FONT_NAV_ACTIVE if active else TH.FONT_NAV)

    def recolorer(self) -> None:
        """Repaint with the current palette (called after a theme switch)."""
        fond = TH.SIDEBAR
        for w in (self, self.entete, self.zone_action, self.zone_liens, self.pied):
            w.configure(bg=fond)
        self.separateur.configure(bg=TH.BORDER)
        self.lbl_nom.configure(bg=fond, fg=TH.TEXT_PRIMARY)
        self.lbl_sous_titre.configure(bg=fond, fg=TH.TEXT_SECONDARY)
        for ligne in self.pied.winfo_children():
            for w in (ligne, ligne._ico, ligne._lbl, ligne._barre):
                w.configure(bg=fond)
            ligne._ico.configure(fg=TH.TEXT_MUTED)
            ligne._lbl.configure(fg=TH.TEXT_MUTED)
        self._peindre_lignes()


# ---------------------------------------------------------------------------
def _differents(a: str, b: str) -> bool:
    try:
        return abs(float(str(a).replace(",", ".")) - float(str(b).replace(",", "."))) > 0.005
    except ValueError:
        return str(a).strip() != str(b).strip()


class FenetrePrincipale(TkinterDnD.Tk if DND_DISPONIBLE else tk.Tk):

    def __init__(self):
        super().__init__()
        self.geometry("1300x860")
        self.minsize(900, 620)

        self.cfg            = charger_config()

        # Apply theme before building any widgets
        TH.apply_theme(self, TH.nom_valide(self.cfg.get("theme")))
        self._en_traitement = False
        self._thread        = None

        self._construire_menu()
        self._construire_interface()
        self.protocol("WM_DELETE_WINDOW", self._quitter)

        # Premier lancement : demander l'annexe si non définie
        self.after(100, self._verifier_annexe)
        self.after(800, self._verifier_choix_ia_locale)

    def _verifier_choix_ia_locale(self):
        """The installer left a model choice: enable the local AI and download it."""
        modele = appliquer_choix_ia_locale(self.cfg)
        if modele:
            DialogueTelechargementModele(self, modele)

    def _verifier_annexe(self):
        """Affiche le dialogue de bienvenue si l'annexe n'est pas encore définie."""
        if not self.cfg.get("annexe"):
            dlg = DialogueBienvenue(self)
            self.wait_window(dlg)
            if dlg.annexe_choisie:
                self.cfg["annexe"] = dlg.annexe_choisie
                if dlg.dossier_choisi and not self.cfg.get("dossier_base"):
                    self.cfg["dossier_base"] = dlg.dossier_choisi
                sauvegarder_config(self.cfg)
        self._maj_titre()
        self._verifier_rappel_annuel()

    def _verifier_rappel_annuel(self):
        """Once a year, remind to check the CSG rate and the built-in rates."""
        from datetime import date
        annee = date.today().year
        derniere = self.cfg.get("rappel_annuel_annee")
        if derniere is not None and not are.rappel_annuel_du(derniere, annee):
            return
        self.cfg["rappel_annuel_annee"] = annee
        sauvegarder_config(self.cfg)
        if derniere is None:
            return
        if messagebox.askyesno(
                "Vérification annuelle",
                are.message_rappel_annuel(annee, self.cfg.get("taux_csg", "plein")),
                parent=self):
            self._ouvrir_parametres()

    def _maj_titre(self):
        """Met à jour le titre et rafraîchit les bandeaux de l'onglet suivi."""
        annexe = self.cfg.get("annexe", "")
        labels = {"8": "Annexe 8 — Technicien", "10": "Annexe 10 — Artiste",
                  "8+10": "Annexes 8 & 10"}
        suffix = f"  [{labels.get(annexe, '')}]" if annexe else ""
        self.title(f"IntermitDoc — Intermittent du Spectacle{suffix}")
        if hasattr(self, "navigation"):
            courts = {"8": "Annexe 8, technicien", "10": "Annexe 10, artiste",
                      "8+10": "Annexes 8 et 10"}
            self.navigation.lbl_sous_titre.configure(text=courts.get(annexe, ""))
        try:
            self.tab_suivi._maj_lbl_annexe()
            self.tab_suivi._maj_lbl_anniversaire()
        except Exception:
            pass

    def _construire_menu(self):
        menubar = tk.Menu(self)
        self.configure(menu=menubar)

        menu_fichier = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Fichier", menu=menu_fichier)
        menu_fichier.add_command(label="Ouvrir PDF...", command=self._choisir_fichier)
        menu_fichier.add_separator()
        menu_fichier.add_command(label="Quitter", command=self._quitter)

        menu_outils = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Outils", menu=menu_outils)
        menu_outils.add_command(label="Parametres...",      command=self._ouvrir_parametres)
        menu_outils.add_command(label="Boost IA...",        command=self._ouvrir_boost_ia)
        menu_outils.add_command(label="Creer la structure de dossiers", command=self._creer_dossiers)

        menu_theme = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Thème", menu=menu_theme)
        self._var_theme = tk.StringVar(value=TH.theme_courant())
        menu_theme.add_radiobutton(label="Clair", value="clair", variable=self._var_theme,
                                   command=lambda: self._changer_theme("clair"))
        menu_theme.add_radiobutton(label="Sombre", value="sombre", variable=self._var_theme,
                                   command=lambda: self._changer_theme("sombre"))

        menu_aide = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Aide", menu=menu_aide)
        menu_aide.add_command(label=f"Version {__version__}", state="disabled")
        menu_aide.add_separator()
        menu_aide.add_command(label="💾 Conseils de sauvegarde...", command=self._ouvrir_conseils_sauvegarde)
        menu_aide.add_command(label="Vérifier les mises à jour...", command=self._ouvrir_mises_a_jour)
        menu_aide.add_separator()
        menu_aide.add_command(label="☕ Soutenir le développeur",
                              command=lambda: webbrowser.open(SOUTIEN_URL))

    def _changer_theme(self, nom: str) -> None:
        TH.appliquer_theme(self, nom)
        self._var_theme.set(TH.theme_courant())
        self.navigation.recolorer()
        self._bordure_nav.configure(bg=TH.BORDER)
        # Gauges are drawn on canvases with fixed item colours: redraw them (after sv_ttk repaint)
        self.after(50, self.tab_suivi.redessiner_jauges)
        self.cfg["theme"] = TH.theme_courant()
        sauvegarder_config(self.cfg)
        messagebox.showinfo(
            "Thème",
            "Thème enregistré. Relancez IntermitDoc pour l'appliquer "
            "à tous les onglets.",
            parent=self)

    def _ouvrir_mises_a_jour(self):
        FenetreMisesAJour(self)

    def _ouvrir_conseils_sauvegarde(self):
        DialogueSauvegarde(self, self.cfg)

    def _construire_interface(self):
        self._contenu = tk.Frame(self)
        self.navigation = NavigationLaterale(self, self._contenu,
                                             on_change=self._on_changement_onglet)
        self.navigation.pack(side=tk.LEFT, fill=tk.Y)
        self._bordure_nav = tk.Frame(self, width=1, bg=TH.BORDER)
        self._bordure_nav.pack(side=tk.LEFT, fill=tk.Y)
        self._contenu.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        # Kept under the old name: pages are still children of this container
        self.notebook = self._contenu

        TH.bouton(self.navigation.zone_action, "+  Analyser des PDF",
                  command=self._action_analyser, principal=True).pack(fill=tk.X)

        self.tab_suivi = OngletSuivi(self._contenu, cfg_getter=lambda: self.cfg)
        self.tab_analyse = tk.Frame(self._contenu)
        self._construire_onglet_analyse(self.tab_analyse)
        self.tab_historique = OngletHistorique(self._contenu, cfg_getter=lambda: self.cfg)
        self.tab_documents = OngletDocuments(self._contenu, cfg_getter=lambda: self.cfg)
        self.tab_recap = OngletRecap(self._contenu, cfg_getter=lambda: self.cfg)
        self.tab_revenus = OngletRevenus(self._contenu, cfg_getter=lambda: self.cfg)
        self.tab_scan = OngletScan(self._contenu, cfg_getter=lambda: self.cfg)
        self.tab_employeurs = OngletEmployeurs(self._contenu)

        nav = self.navigation
        nav.ajouter(self.tab_analyse, "analyse", "Classer des PDF")
        nav.ajouter(self.tab_suivi, "droits", "Mes droits")
        nav.ajouter(self.tab_historique, "historique", "Mes contrats")
        nav.ajouter(self.tab_documents, "documents", "Mes documents")
        nav.ajouter(self.tab_recap, "bilan", "Bilans")
        nav.ajouter(self.tab_revenus, "revenus", "Revenus")
        nav.ajouter(self.tab_scan, "scan", "Ranger mes dossiers")
        nav.ajouter(self.tab_employeurs, "employeurs", "Employeurs")
        nav.ajouter_pied("parametres", "Paramètres", self._ouvrir_parametres)
        nav.ajouter_pied("theme", "Thème clair / sombre", self._basculer_theme)
        nav.ajouter_pied("soutien", "Soutenir le développeur",
                         lambda: webbrowser.open(SOUTIEN_URL))
        nav.recolorer()

    def _action_analyser(self):
        self.navigation.select(self.tab_analyse)
        self._choisir_fichier()

    def _basculer_theme(self):
        self._changer_theme("clair" if TH.theme_courant() == "sombre" else "sombre")

    def _on_changement_onglet(self, _event=None):
        """Refresh contract data when Suivi or Récap tab becomes visible."""
        onglet = self.navigation.select()
        if onglet is None:
            return
        # Skip auto-refresh when no folder is configured (avoids warning popup)
        if not self.cfg.get("dossier_base", "").strip():
            return
        if onglet is self.tab_suivi:
            self.tab_suivi._actualiser()
        elif onglet is self.tab_recap:
            self.tab_recap.actualiser()
        elif onglet is self.tab_revenus:
            self.tab_revenus.actualiser()
        elif onglet is self.tab_documents:
            self.tab_documents.actualiser()

    def _construire_onglet_analyse(self, parent):
        page = tk.Frame(parent, bg=TH.SURFACE)
        page.pack(fill=tk.BOTH, expand=True, padx=32, pady=(22, 16))

        entete, _sous, actions = TH.entete_page(
            page, "Classer des PDF",
            "Déposez vos PDF : l'IA les lit, vous vérifiez, puis on les range.")
        entete.pack(fill=tk.X)
        TH.Bouton(actions, "Scanner un dossier…",
                  self._scanner_dossier_recursif).pack(side=tk.RIGHT)
        TH.Bouton(actions, "Parcourir…", self._choisir_fichier).pack(
            side=tk.RIGHT, padx=(0, 10))

        # Zone de drop
        carte_drop = TH.Carte(page, padding=8)
        carte_drop.pack(fill=tk.X, pady=(16, 10))
        self.lbl_drop = tk.Label(
            carte_drop.inner,
            text="Glissez un PDF, plusieurs PDF ou un dossier ici, ou cliquez pour parcourir",
            bd=0, pady=18, bg=TH.PRIMARY_LIGHT, fg=TH.PRIMARY_DARK,
            font=TH.FONT_BODY, cursor="hand2",
        )
        self.lbl_drop.pack(fill=tk.X)
        self.lbl_drop.bind("<Button-1>", lambda e: self._choisir_fichier())

        if DND_DISPONIBLE:
            self.lbl_drop.drop_target_register(DND_FILES)
            self.lbl_drop.dnd_bind("<<Drop>>", self._on_drop)
        else:
            self.lbl_drop.config(
                text="Cliquez pour choisir un ou plusieurs PDF",
                bg=TH.WARNING_LIGHT, fg=TH.WARNING)

        # Fichiers + dossier de sortie
        grille = tk.Frame(page, bg=TH.SURFACE)
        grille.pack(fill=tk.X)
        grille.columnconfigure(1, weight=1)
        TH.libelle(grille, "Fichier(s)", "secondaire").grid(row=0, column=0, sticky="w", padx=(0, 12))
        self.var_chemin = tk.StringVar()
        ttk.Entry(grille, textvariable=self.var_chemin, state="readonly").grid(
            row=0, column=1, sticky="ew", pady=3)
        TH.libelle(grille, "Dossier de sortie", "secondaire").grid(row=1, column=0, sticky="w", padx=(0, 12))
        self.var_dossier_sortie = tk.StringVar(value=self.cfg.get("dossier_base", ""))
        ttk.Entry(grille, textvariable=self.var_dossier_sortie).grid(
            row=1, column=1, sticky="ew", pady=3)
        TH.Bouton(grille, "Choisir…", self._choisir_dossier_sortie).grid(
            row=1, column=2, padx=(10, 0))

        # Bouton analyser
        frame_action = tk.Frame(page, bg=TH.SURFACE)
        frame_action.pack(fill=tk.X, pady=(12, 10))
        self.btn_analyser = TH.Bouton(frame_action, "Analyser le PDF",
                                      self._lancer_analyse, variante="principal")
        self.btn_analyser.pack(side=tk.LEFT)
        TH.libelle(frame_action,
                   "Double-clic ou Éditer pour corriger. AEM : 2e analyse heures/salaire automatique.",
                   "petit").pack(side=tk.LEFT, padx=14)

        # Journal
        self.log = scrolledtext.ScrolledText(
            page, height=5, state=tk.DISABLED, font=("Consolas", 9), bd=0,
            bg=TH.CARD, fg=TH.TEXT_PRIMARY, highlightthickness=1,
            highlightbackground=TH.BORDER, highlightcolor=TH.BORDER)
        self.log.pack(side=tk.BOTTOM, fill=tk.X)

        # Progression
        frame_progress = tk.Frame(page, bg=TH.SURFACE)
        frame_progress.pack(side=tk.BOTTOM, fill=tk.X, pady=(10, 4))
        self.lbl_progress = TH.libelle(frame_progress, "Prêt.", "petit", anchor="w")
        self.lbl_progress.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.progress = ttk.Progressbar(frame_progress, mode="determinate", length=300)
        self.progress.pack(side=tk.RIGHT)

        # Tableau (gauche) + actions (droite)
        frame_milieu = tk.Frame(page, bg=TH.SURFACE)
        frame_milieu.pack(fill=tk.BOTH, expand=True)

        frame_actions = tk.Frame(frame_milieu, bg=TH.SURFACE)
        frame_actions.pack(side=tk.RIGHT, fill=tk.Y, padx=(14, 0))
        self.btn_classifier = TH.Bouton(
            frame_actions, "Classer tout", self._classifier_tout,
            variante="fort", largeur=170, hauteur=40, state=tk.DISABLED)
        self.btn_classifier.pack(fill=tk.X, pady=(0, 10))
        self.btn_classifier_sel = TH.Bouton(
            frame_actions, "Classer la sélection", self._classifier_selection,
            largeur=170, state=tk.DISABLED)
        self.btn_classifier_sel.pack(fill=tk.X, pady=(0, 10))
        TH.Bouton(frame_actions, "Vider", self._vider_tableau, largeur=170).pack(fill=tk.X)

        self.tableau = TableauPages(frame_milieu, app=self)
        self.tableau.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    # ---- helpers UI ----

    def _log(self, message: str):
        def _ajouter():
            self.log.config(state=tk.NORMAL)
            self.log.insert(tk.END, message + "\n")
            self.log.see(tk.END)
            self.log.config(state=tk.DISABLED)
        self.after(0, _ajouter)

    def _on_drop(self, event):
        chemins = self._parser_chemins_drop(event.data)
        # Dossier déposé → scanner récursivement
        if len(chemins) == 1 and Path(chemins[0]).is_dir():
            self._scanner_dossier_recursif(chemins[0])
            return
        pdfs = [p for p in chemins if p.lower().endswith(".pdf") and Path(p).exists()]
        if not pdfs:
            messagebox.showwarning("Aucun PDF", "Aucun fichier PDF valide detecte.")
            return
        self._charger_fichiers(pdfs)

    def _parser_chemins_drop(self, data: str) -> list[str]:
        chemins = []
        reste   = data.strip()
        while reste:
            if reste.startswith("{"):
                fin = reste.find("}")
                if fin != -1:
                    chemins.append(reste[1:fin])
                    reste = reste[fin+1:].strip()
                else:
                    break
            else:
                parts = reste.split(None, 1)
                chemins.append(parts[0])
                reste = parts[1].strip() if len(parts) > 1 else ""
        return chemins

    def _choisir_fichier(self):
        chemins = filedialog.askopenfilenames(
            title="Ouvrir un ou plusieurs fichiers PDF",
            filetypes=[("Fichiers PDF", "*.pdf"), ("Tous les fichiers", "*.*")]
        )
        if chemins:
            self._charger_fichiers(list(chemins))

    EXTENSIONS_SCAN = (".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp")

    def _scanner_dossier_recursif(self, dossier: str = None):
        """Cherche récursivement tous les PDF/images dans un dossier à analyser.
        Si dossier est fourni (drop), utilise directement ce chemin sans dialogue."""
        if dossier is None:
            dossier = filedialog.askdirectory(
                title="Choisir le dossier à scanner (sous-dossiers inclus)",
                initialdir=self.cfg.get("dossier_base", "") or str(Path.home()),
            )
        if not dossier:
            return

        base = Path(dossier)
        fichiers = sorted(
            str(p) for p in base.rglob("*")
            if p.is_file() and p.suffix.lower() in self.EXTENSIONS_SCAN
        )

        if not fichiers:
            messagebox.showinfo(
                "Aucun document trouvé",
                f"Aucun PDF ou image trouvé dans :\n{dossier}\n(sous-dossiers inclus)"
            )
            return

        reponse = messagebox.askyesno(
            "Documents trouvés",
            f"{len(fichiers)} document(s) trouvé(s) dans ce dossier et ses sous-dossiers.\n\n"
            f"Les charger dans le tableau pour analyse ?"
        )
        if reponse:
            self._charger_fichiers(fichiers)
            self._log(f"[Scan] {len(fichiers)} fichier(s) trouvé(s) sous {dossier}")

    def _charger_fichiers(self, chemins: list[str], dossier_sortie: str = None):
        if len(chemins) == 1:
            affichage = chemins[0]
        else:
            affichage = f"{len(chemins)} fichiers : " + ", ".join(Path(p).name for p in chemins)

        self.var_chemin.set(affichage)
        self._fichiers_en_attente = chemins

        # Le dossier de sortie reste toujours celui configuré dans Paramètres.
        # On ne le modifie pas en fonction des fichiers chargés.

        noms = ", ".join(Path(p).name for p in chemins)
        self.lbl_drop.config(
            text=f"  {len(chemins)} fichier(s) : {noms[:80]}",
            bg=TH.SUCCESS_LIGHT, fg=TH.SUCCESS
        )

    def _choisir_dossier_sortie(self):
        dossier = filedialog.askdirectory(
            title="Choisir le dossier de sortie",
            initialdir=self.var_dossier_sortie.get() or str(Path.home()),
        )
        if dossier:
            self.var_dossier_sortie.set(dossier)
            self.cfg["dossier_base"] = dossier
            sauvegarder_config(self.cfg)

    def _lancer_analyse(self):
        fichiers = getattr(self, "_fichiers_en_attente", [])
        if not fichiers:
            messagebox.showwarning("Aucun fichier", "Glissez un PDF ou cliquez Parcourir.")
            return
        if self._en_traitement:
            return
        if not valider_config(self.cfg, self):
            return

        dossier_ui = self.var_dossier_sortie.get().strip()

        # Pre-check : fichiers deja traites
        fichiers_a_analyser = []
        for chemin in fichiers:
            info_traite = verifier_traite(chemin)
            if info_traite:
                dlg = DialogueDejaTraite(self, chemin, info_traite)
                self.wait_window(dlg)
                choix = dlg.choix
                if choix == "ignorer":
                    self._log(f"[~] Ignore (deja traite) : {Path(chemin).name}")
                    continue
                elif choix == "voir":
                    dest = info_traite.get("chemin_destination", "")
                    if dest and Path(dest).exists():
                        import os
                        os.startfile(str(Path(dest).parent))
                    else:
                        messagebox.showwarning("Introuvable", f"Dossier destination introuvable :\n{dest}")
                    continue
                elif choix == "reclasser":
                    # Marquer pour reclassement sans analyse
                    fichiers_a_analyser.append((chemin, "reclasser"))
                    continue
                # choix == "retraiter" : analyse normale
            fichiers_a_analyser.append((chemin, "analyser"))

        if not fichiers_a_analyser:
            return

        self.tableau.vider()
        self._en_traitement = True
        self.btn_analyser.config(state=tk.DISABLED)
        self.btn_classifier.config(state=tk.DISABLED)
        self.btn_classifier_sel.config(state=tk.DISABLED)
        self.progress["value"] = 0

        self._thread = threading.Thread(
            target=self._thread_analyse_multi, args=(fichiers_a_analyser,), daemon=True
        )
        self._thread.start()

    def _thread_analyse_multi(self, fichiers: list):
        total_pages = 0
        employeurs  = charger_employeurs()   # charge une fois pour tout le traitement
        try:
            import fitz
            for item in fichiers:
                chemin = item[0] if isinstance(item, tuple) else item
                try:
                    doc = fitz.open(chemin)
                    total_pages += len(doc)
                    doc.close()
                except Exception:
                    total_pages += 1

            self.after(0, lambda: self.progress.config(maximum=max(total_pages, 1), value=0))
            pages_traitees = 0

            for item in fichiers:
                chemin, mode_item = (item if isinstance(item, tuple) else (item, "analyser"))
                if not self._en_traitement:
                    break
                try:
                    with ExtracteurPDF(chemin, self.cfg) as extracteur:
                        nb = extracteur.nb_pages
                        self._log(f"--- {Path(chemin).name} ({nb} page(s)) ---")

                        for i, info_page in enumerate(extracteur.pages()):
                            if not self._en_traitement:
                                break

                            # Pré-parser le nom de fichier
                            info_nom = extraire_info_nom_fichier(info_page.get("nom_fichier_source", ""))

                            if mode_item == "reclasser":
                                self._log(f"  Page {i+1}/{nb} -- reclassement direct (sans analyse)")
                                analyse = dict(info_nom)
                                analyse.setdefault("type", "INCONNU")
                                analyse.setdefault("confiance", 0.5)
                            else:
                                mode   = "OCR" if info_page.get("est_ocr") else "natif"
                                self._log(f"  Page {i+1}/{nb} -- {mode}")
                                image_png = None
                                if local_actif(self.cfg):
                                    image_png = page_vers_png(extracteur.doc[i])
                                analyse  = analyser_document_multi(
                                    info_page["texte"], self.cfg, employeurs, image_png)
                                analyse  = fusionner_info_nom_analyse(info_nom, analyse)

                            # Second passage pour les AEM : heures + salaire brut
                            if analyse.get("type") == "AEM" and not analyse.get("erreur"):
                                self._log(f"  Page {i+1} AEM -- analyse details...")

                                # 1a. PDF natif : extraction par position (sans OCR)
                                if not info_page.get("est_ocr"):
                                    details = extraire_valeurs_aem_natif(extracteur.doc[i])
                                    self._log(f"  (natif pos) h={details.get('heures','?')}  s={details.get('salaire_brut','?')}")
                                # 1b. PDF scanne : OCR cible par coordonnees cellule
                                else:
                                    details = extraire_valeurs_aem_page(
                                        extracteur.doc[i], self.cfg
                                    )
                                    self._log(f"  (OCR cellule) h={details.get('heures','?')}  s={details.get('salaire_brut','?')}")

                                alertes = {}
                                # 1c. IA locale : lit l'image de la page ; en cas de
                                # désaccord avec l'extracteur, on garde l'IA et on alerte
                                if local_actif(self.cfg):
                                    if image_png is None:
                                        image_png = page_vers_png(extracteur.doc[i])
                                    lu = analyser_details_aem_local(
                                        self.cfg, image_png, info_page["texte"])
                                    self._log(f"  (IA locale) h={lu.get('heures','?')}  s={lu.get('salaire_brut','?')}")
                                    for cle, libelle in (("heures", "heures"),
                                                         ("salaire_brut", "salaire brut")):
                                        ancien, nouveau = details.get(cle, ""), lu.get(cle, "")
                                        if ancien and nouveau and _differents(ancien, nouveau):
                                            alertes[cle] = (f"Deux lectures différentes : IA locale {nouveau}, "
                                                            f"extracteur {ancien}.")
                                        if nouveau:
                                            details[cle] = nouveau

                                # 2. Compléter avec Claude si valeurs manquantes
                                if (not details.get("heures") or not details.get("salaire_brut")) \
                                        and self.cfg.get("api_key"):
                                    details_claude = analyser_details_aem(info_page["texte"], self.cfg)
                                    if not details.get("heures"):
                                        details["heures"]       = details_claude.get("heures", "")
                                    if not details.get("salaire_brut"):
                                        details["salaire_brut"] = details_claude.get("salaire_brut", "")

                                analyse["alertes"] = alertes
                                analyse["heures"]      = details.get("heures", "")
                                analyse["salaire_brut"]= details.get("salaire_brut", "")
                                if details.get("heures") or details.get("salaire_brut"):
                                    self._log(
                                        f"  -> {details.get('heures','?')}h  "
                                        f"{details.get('salaire_brut','?')} EUR"
                                    )

                            if analyse.get("erreur"):
                                self._log(f"  [!] {analyse['erreur']}")

                            # Auto-enregistrement de l'employeur détecté
                            emp = analyse.get("employeur", "").strip()
                            if emp and emp != "INCONNU":
                                emp_lower = emp.lower()
                                existant = next((e for e in employeurs if e.lower() == emp_lower), None)
                                if existant is None:
                                    employeurs.append(emp)
                                    employeurs.sort()
                                    sauvegarder_employeurs(employeurs)
                                    self._log(f"  [Employeur] Ajouté : {emp}")
                                elif existant != emp:
                                    # Variante casse différente — on garde la version déjà enregistrée
                                    self._log(f"  [Employeur] Déjà connu sous : {existant} (ignoré : {emp})")

                            ligne = LigneTableau(info_page, analyse)
                            self.after(0, lambda l=ligne: self.tableau.ajouter_ligne(l))
                            pages_traitees += 1
                            self.after(0, lambda v=pages_traitees: self.progress.config(value=v))

                except Exception as e:
                    self._log(f"[ERREUR] {Path(chemin).name} : {e}")

        finally:
            def _fin():
                self._en_traitement = False
                self.btn_analyser.config(state=tk.NORMAL)
                if len(self.tableau.lignes) > 0:
                    self.btn_classifier.config(state=tk.NORMAL)
                    self.btn_classifier_sel.config(state=tk.NORMAL)
                self.lbl_progress.config(
                    text=f"Termine -- {len(self.tableau.lignes)} page(s) analysee(s)."
                )
                self._log("Analyse terminee.")
                self._detecter_doublons()
            self.after(0, _fin)

    def _detecter_doublons(self):
        """Cherche les pages avec le meme nom de fichier prevu et propose de resoudre."""
        groupes: dict[str, list[int]] = {}
        for idx, ligne in enumerate(self.tableau.lignes):
            nom = ligne.nom_fichier_prevu()
            groupes.setdefault(nom, []).append(idx)

        for nom, indices in groupes.items():
            if len(indices) < 2:
                continue
            idx1, idx2 = indices[0], indices[1]
            ligne1 = self.tableau.lignes[idx1]
            ligne2 = self.tableau.lignes[idx2]
            dlg = DialogueDoublon(self, ligne1, ligne2, nom)
            self.wait_window(dlg)
            if dlg.choix == "page1":
                ligne2.statut = "Ignore (doublon)"
                self.tableau.mettre_a_jour_ligne(idx2)
                self._log(f"[doublon] Page {ligne2.numero} ignoree, page {ligne1.numero} conservee.")
            elif dlg.choix == "page2":
                ligne1.statut = "Ignore (doublon)"
                self.tableau.mettre_a_jour_ligne(idx1)
                self._log(f"[doublon] Page {ligne1.numero} ignoree, page {ligne2.numero} conservee.")
            else:
                self._log(f"[doublon] Pages {ligne1.numero} et {ligne2.numero} conservees toutes les deux.")

    def _classifier_ligne(self, idx: int):
        if idx >= len(self.tableau.lignes):
            return
        ligne = self.tableau.lignes[idx]

        if ligne.statut == "Ignore (doublon)":
            return

        if ligne.analyse.get("type") == "AEM" and not ligne.analyse.get("aem_verifiee"):
            # Human check is mandatory for every AEM, whatever the AI used
            nouveau = DialogueInfosManquantes.demander(
                self.winfo_toplevel(), ligne.analyse, ligne.numero,
                page_pdf_bytes=ligne.page_pdf_bytes)
            if nouveau is None:
                return
            nouveau["aem_verifiee"] = True
            ligne.analyse = nouveau

        chemin_source = ligne.info_page.get("chemin_source", "")
        res = copier_page_classifiee(ligne.page_pdf_bytes, ligne.analyse,
                                     self.cfg, chemin_source=chemin_source)
        if res["succes"]:
            if res.get("fallback"):
                ligne.statut       = "Non classe"
                ligne.chemin_copie = res["chemin_destination"]
                self._log(f"[?]   Page {ligne.numero} -> non classee, exportee : {res['nom_fichier']}")
            else:
                ligne.statut       = "Copie"
                ligne.chemin_copie = res["chemin_destination"]
                self._log(f"[OK]  Page {ligne.numero} -> {res['nom_fichier']}")
                logger.info(f"[Classif] {res['nom_fichier']}")
                # AEM/BP du même mois : compléter heures/salaire manquants
                if ligne.analyse.get("type") in ("AEM", "BP"):
                    try:
                        dossier_mois = Path(res["chemin_destination"]).parent.parent
                        _synchroniser_dossier_mois(dossier_mois)
                    except Exception as e:
                        logger.warning(f"[Sync AEM/BP] {e}")
                # Enregistrer l'empreinte pour ne pas retraiter
                chemin_src = ligne.info_page.get("chemin_source", "")
                if chemin_src:
                    try:
                        enregistrer_traite(chemin_src, {**ligne.analyse, "chemin_destination": res["chemin_destination"], "nom_fichier": res["nom_fichier"]})
                    except Exception:
                        pass
                # Generer total.txt si c est un AEM
                if ligne.analyse.get("type") == "AEM":
                    self._maj_total_txt_depuis_destination(res["chemin_destination"])
        else:
            ligne.statut = f"Erreur : {res['erreur'][:40]}"
            self._log(f"[ERR] Page {ligne.numero} : {res['erreur']}")
            logger.error(f"[Classif] Erreur page {ligne.numero} : {res['erreur']}")
        self.tableau.mettre_a_jour_ligne(idx)

    def _classifier_tout(self):
        if not self.tableau.lignes:
            return

        # Pre-check : every AEM must be checked by a human before copying
        for idx, l in enumerate(self.tableau.lignes):
            if l.statut == "Ignore (doublon)":
                continue
            if l.analyse.get("type") == "AEM" and not l.analyse.get("aem_verifiee"):
                nouveau = DialogueInfosManquantes.demander(
                    self.winfo_toplevel(), l.analyse, l.numero,
                    page_pdf_bytes=l.page_pdf_bytes)
                if nouveau is not None:
                    nouveau["aem_verifiee"] = True
                    l.analyse = nouveau
                else:
                    l.statut = "Info manquante"
                    self.tableau.mettre_a_jour_ligne(idx)

        nb_ok = nb_err = nb_fallback = nb_ignore = 0
        dossiers_a_synchroniser = set()
        for idx in range(len(self.tableau.lignes)):
            ligne = self.tableau.lignes[idx]

            if ligne.statut == "Ignore (doublon)":
                nb_ignore += 1
                continue

            if ligne.statut == "Info manquante":
                nb_err += 1
                self._log(f"[!]   Page {ligne.numero} AEM : non vérifiée, non classée")
                continue

            chemin_source = ligne.info_page.get("chemin_source", "")
            res = copier_page_classifiee(ligne.page_pdf_bytes, ligne.analyse,
                                         self.cfg, chemin_source=chemin_source)
            if res["succes"]:
                if res.get("fallback"):
                    ligne.statut       = "Non classe"
                    ligne.chemin_copie = res["chemin_destination"]
                    nb_fallback += 1
                    self._log(f"[?]   Page {ligne.numero} -> non classee, exportee : {res['nom_fichier']}")
                else:
                    ligne.statut       = "Copie"
                    ligne.chemin_copie = res["chemin_destination"]
                    nb_ok += 1
                    self._log(f"[OK]  Page {ligne.numero} -> {res['nom_fichier']}")
                    if ligne.analyse.get("type") in ("AEM", "BP"):
                        dossiers_a_synchroniser.add(
                            str(Path(res["chemin_destination"]).parent.parent))
                    chemin_src = ligne.info_page.get("chemin_source", "")
                    if chemin_src:
                        try:
                            enregistrer_traite(chemin_src, {**ligne.analyse, "chemin_destination": res["chemin_destination"], "nom_fichier": res["nom_fichier"]})
                        except Exception:
                            pass
            else:
                ligne.statut = f"Erreur : {res['erreur'][:40]}"
                nb_err += 1
                self._log(f"[ERR] Page {ligne.numero} : {res['erreur']}")
            self.tableau.mettre_a_jour_ligne(idx)

        # AEM/BP du même mois : compléter heures/salaire manquants (une seule
        # passe par dossier mois, pas par page, pour éviter de le rescanner)
        for dossier_mois in dossiers_a_synchroniser:
            try:
                _synchroniser_dossier_mois(Path(dossier_mois))
            except Exception as e:
                logger.warning(f"[Sync AEM/BP] {e}")

        # Generer total.txt pour chaque dossier AEM concerne
        dossiers_aem = set()
        for ligne in self.tableau.lignes:
            if ligne.analyse.get("type") == "AEM" and ligne.chemin_copie:
                dossiers_aem.add(str(Path(ligne.chemin_copie).parent))
        for dossier in dossiers_aem:
            self._maj_total_txt_depuis_destination(str(Path(dossier) / "dummy.pdf"))

        msg = f"{nb_ok} page(s) classifiee(s)."
        if nb_fallback:
            msg += f"\n{nb_fallback} page(s) non classee(s) exportee(s) dans le dossier source."
        if nb_err:
            msg += f"\n{nb_err} page(s) ignoree(s) (AEM incomplets)."
        if nb_ignore:
            msg += f"\n{nb_ignore} page(s) ignoree(s) (doublons)."
        if dossiers_aem:
            msg += f"\ntotal.txt mis a jour ({len(dossiers_aem)} dossier(s) AEM)."
        if nb_err or nb_fallback:
            DialogueRapport.afficher(self, "Classification — rapport", msg)
        else:
            messagebox.showinfo("Classification terminee", msg)

    def _maj_total_txt_depuis_destination(self, chemin_fichier: str):
        """
        A partir du chemin d un fichier AEM copie, remonte au dossier AEM,
        scanne tous les fichiers et regenere total.txt silencieusement.
        Met aussi a jour l onglet Calcul si le meme dossier est ouvert.
        """
        try:
            dossier_aem = str(Path(chemin_fichier).parent)
            contrats    = _scanner_aem_dossier(dossier_aem)
            if contrats:
                _ecrire_total_txt(dossier_aem, contrats)
                self._log(f"[AEM] total.txt mis a jour : {dossier_aem}")
                # Rafraichir l onglet Calcul si c est le meme dossier
                if hasattr(self, "tab_calcul") and self.tab_calcul._dossier == dossier_aem:
                    self.tab_calcul.rafraichir_depuis_dossier(dossier_aem)
                # Rafraichir l onglet Suivi et Récapitulatif
                if hasattr(self, "tab_suivi"):
                    dossier_base = self.cfg.get("dossier_base", "")
                    if dossier_base:
                        self.tab_suivi.rafraichir_depuis_dossier(dossier_base)
                if hasattr(self, "tab_recap"):
                    dossier_base = self.cfg.get("dossier_base", "")
                    if dossier_base:
                        self.tab_recap.rafraichir_depuis_dossier(dossier_base)
                if hasattr(self, "tab_scan"):
                    dossier_base = self.cfg.get("dossier_base", "")
                    if dossier_base and not self.tab_scan.var_sortie.get().strip():
                        self.tab_scan.var_sortie.set(dossier_base)
        except Exception as e:
            self._log(f"[!] total.txt : {e}")

    def _classifier_selection(self):
        selection = self.tableau.tree.selection()
        if not selection:
            messagebox.showinfo("Aucune selection", "Selectionnez une ligne dans le tableau.")
            return
        item_id = selection[0]
        idx     = self.tableau._items.get(item_id)
        if idx is not None:
            self._classifier_ligne(idx)

    def _vider_tableau(self):
        self.tableau.vider()
        self.btn_classifier.config(state=tk.DISABLED)
        self.btn_classifier_sel.config(state=tk.DISABLED)
        self.lbl_progress.config(text="Pret.")
        self.progress["value"] = 0

    def _ouvrir_parametres(self):
        dlg = DialogueParametres(self, self.cfg)
        self.wait_window(dlg)
        self.cfg = charger_config()
        self.tab_employeurs.recharger()

    def _ouvrir_boost_ia(self):
        dlg = DialogueBoostIA(self, self.cfg)
        self.wait_window(dlg)
        self.cfg = charger_config()
        # Mettre a jour le titre avec les IA actives
        actifs = [
            IA_PROVIDERS[pid]["nom"].split(" ")[0]
            for pid, pcfg in self.cfg.get("ia_providers", {}).items()
            if pcfg.get("enabled") and (pcfg.get("api_key") or pid == "local")
        ]
        if len(actifs) > 1:
            self.title(f"IntermitDoc  [Boost IA :{', '.join(actifs)}]")
        else:
            self.title("IntermitDoc - Intermittent du Spectacle")

    def _creer_dossiers(self):
        n = creer_structure_dossiers(self.cfg)
        if n:
            messagebox.showinfo("Dossiers crees", f"{n} dossier(s) cree(s).")
        else:
            messagebox.showinfo("Dossiers", "Tous les dossiers existent deja.")

    def _quitter(self):
        self._en_traitement = False
        sauvegarder_donnees()
        self.destroy()
