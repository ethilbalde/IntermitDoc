# IntermitDoc — Règles de Développement

Application Python/Tkinter de classification de PDF pour intermittents du spectacle.

## Commandes fréquentes

- Lancer en dev : `python main.py`
- Lancer les tests : `python -m pytest tests/ -v`
- Compiler l'exe : `python -m PyInstaller intermitdoc.spec --noconfirm`
- Exe généré : `dist\IntermitDoc\IntermitDoc.exe`
- Version : `version.py` (`__version__`, lu par `updater.py`) ET `installer.iss` (`MyAppVersion`) — toujours bumper les deux avant de recompiler, sinon l'auto-update reboucle
- Avant l'installeur : `pip install markdown` puis `python installer_assets/generer_readme_html.py` (génère `installer_assets/README.html`, ouvert en fin d'installation à la place du `.md`)
- Installeur : `"C:\Program Files\Inno Setup 7\ISCC.exe" installer.iss` → `installer_output\IntermitDoc-Setup-X.Y.Z.exe`
- Installeur : page « dossier des fichiers classés » (première installation seulement : écrit `dossier_base` dans un `config.json` neuf, ne touche jamais un `config.json` existant) ; Tesseract lancé avec `Verb: runas` (code 740 sinon)
- Bouton « Soutenir le développeur » : URL dans `version.py` (`SOUTIEN_URL`), barre latérale + menu Aide
- Release : le push du tag `vX.Y.Z` lance `release.yml`, qui crée la release (changelog auto + `IntermitDoc.exe`) et écrase les notes : refaire `gh release edit --notes-file` après, puis `gh release upload --clobber` de l'installeur
- Release : assets `IntermitDoc.exe` (nom exact attendu par `updater.py`) + `IntermitDoc-Setup-X.Y.Z.exe`
- Boost IA (`ui/dialogues.py`) : par fournisseur, lien « 🔑 Obtenir / recréer une clé API » + bouton « ↻ Actualiser » (liste des modèles) ; clé manquante/refusée/réseau → message clair (`_cle_ou_avertir`, `expliquer_erreur_ia`)
- Logs runtime : `%APPDATA%\IntermitDoc\intermitdoc.log`
- Config/données : `%APPDATA%\IntermitDoc\` (config.json, employeurs.json, traites.json, previsionnels.json)
- Sauvegarde auto : `config.sauvegarder_donnees()` appelée dans `FenetrePrincipale._quitter` → `%APPDATA%\IntermitDoc\sauvegardes\AAAA-MM-JJ_HHMMSS\`, 10 copies (`BACKUP_KEEP`) ; jamais config.json ni agenda_liaisons.json (secrets) ; ne lève jamais d'exception

## Architecture

- `main.py` — point d'entrée
- `ui/` — interface Tkinter, un module par onglet (voir section Onglets) ; `from ui import FenetrePrincipale`
  - `fenetre_principale.py` (fenêtre + helpers AEM), `dialogues.py` (Paramètres, Sauvegarde, Boost IA, Bienvenue, MAJ)
  - `commun.py` — helpers partagés (tri Treeview, `FenetreApercu`, `DialogueRapport`, parseurs de noms, périodes ARE, dédoublonnage)
  - `onglet_*.py` — un fichier par onglet, avec ses dialogues propres
- `classifier.py` — construction des noms de fichiers et copie vers la destination
- `extractor.py` — extraction texte PDF via PyMuPDF (fitz)
- `analyzer.py` — IA locale (fournisseur `local`, Ollama sur localhost, lit l'IMAGE de la page ; `analyser_details_aem_local`, `telecharger_modele_local`) ; `alertes_aem()` = contrôles de cohérence affichés dans `DialogueInfosManquantes`, qui s'ouvre pour TOUTE AEM avant classement (drapeau `aem_verifiee`, toutes IA confondues) ; installeur : tâche `installlocalai` → pages avertissement + choix du modèle (8b/4b, tableau recopié à la main dans `installer.iss` : à resynchroniser avec `config.MODELES_LOCAUX`), télécharge Ollama, écrit `%APPDATA%\IntermitDoc\ia_locale_choix.txt` ; au 1er lancement `config.appliquer_choix_ia_locale` active l'IA locale et `DialogueTelechargementModele` télécharge le modèle (barre de progression) ; analyse IA via Claude API (modèle centralisé dans `config.MODELE_CLAUDE_DEFAUT`, actuellement claude-sonnet-5-5) + providers alternatifs (OpenAI, Gemini, Mistral)
- `config.py` — configuration, logging rotatif, traites.json, employeurs.json
- `are.py` — valeurs officielles ARE (AJ min, plafond, SMIC, seuils CSG…) et calculs purs (AJ A+B+C, SJM, net, franchises), sans tkinter ; vérifiées en déc. 2026, à revoir à chaque revalorisation (1er juillet) et SMIC (1er janvier) ; rappel annuel au démarrage (`FenetrePrincipale._verifier_rappel_annuel`, clé config `rappel_annuel_annee`, réglage `taux_csg`)
- `previsionnel.py` — CRUD des contrats prévisionnels (previsionnels.json)
- `agenda.py` — import de prévisionnels depuis un agenda Google (lien ICS)
- `theme.py` — tokens couleur, palettes clair/sombre (style chaleureux), composants arrondis, `apply_theme()` + `appliquer_theme()`
- `tests/` — suite pytest (114 tests, aucune dépendance : ni tkinter, ni API, ni PyMuPDF — seul `pytest` est requis). Lancée par `.github/workflows/tests.yml` à chaque push (Ubuntu + Windows)

## Plan du code (où chercher, pour ne lire que le nécessaire)

**Règle : ne lire que les fichiers utiles à la tâche ; ne pas explorer tout le dépôt.** Repérer d'abord avec `grep -n "^def \|^class " fichier.py`, puis lire seulement la fonction concernée (`ui/onglet_suivi.py` fait 1700 lignes, `ui/onglet_historique.py` 1300).

| Besoin | Où |
|---|---|
| Calculs ARE (AJ, SJM, net, franchises, droit d'option, fenêtre 12 mois, rappel annuel) | `are.py` (pur, testé par `tests/test_are.py`) |
| Nom de fichier `[TYPE] AAAA-MM-JJ Employeur…`, dossier de destination, copie, sync AEM→BP | `classifier.py` : `construire_nom_fichier`, `resoudre_dossier_destination`, `copier_page_classifiee` |
| Lecture des noms classés, scan du dossier de base (avec cache), dédoublonnage prévisionnels, périodes ARE (anniversaire) | `ui/commun.py` : `_parser_nom_doc`, `_scanner_tous_docs`, `_deduplication_previsionnels`, `_calculer_periodes_anniversaire` |
| Config, logs, `employeurs.json`, `traites.json` (empreintes), sauvegarde auto | `config.py` |
| Contrats prévisionnels (CRUD, `previsionnels.json`) / import agenda ICS | `previsionnel.py` / `agenda.py` |
| Extraction texte PDF, OCR, valeurs AEM / analyse IA (Claude + OpenAI, Gemini, Mistral) | `extractor.py` / `analyzer.py` |
| Couleurs, polices, composants arrondis, palettes clair/sombre | `theme.py` (`TH.*`) |
| Fenêtre, navigation latérale, rappel annuel / Paramètres, Boost IA, MAJ | `ui/fenetre_principale.py` / `ui/dialogues.py` |
| Un onglet | `ui/onglet_<nom>.py` (voir section Onglets UI) |
| Mise à jour automatique / version | `updater.py` / `version.py` + `installer.iss` |
| Build | `intermitdoc.spec`, `build.bat`, `installer.iss`, `.github/workflows/` (`tests.yml`, `release.yml`) |
| Tests | `tests/` : `test_are`, `test_classifier`, `test_config`, `test_previsionnel`, `test_agenda`, `test_analyzer` (rien pour `ui/`, `theme.py`, `extractor.py`) |

**Commandes** : `python -m pytest tests/ -v` · `python -m PyInstaller intermitdoc.spec --noconfirm` · `"C:\Program Files\Inno Setup 7\ISCC.exe" installer.iss` (détails dans « Commandes fréquentes »).

**Pièges connus** (voir aussi la section Dépendances) :
- Tkinter : `padx`/`pady` à deux valeurs interdits dans le constructeur d'un widget (les passer à `pack`/`grid`) ; ne pas mélanger `grid` et `pack` dans le même parent.
- `glob`/`rglob("[AEM]*.pdf")` : `[AEM]` est une classe de caractères → `os.walk()` + comparaison exacte.
- Couleurs : toujours `TH.*` lues à la création du widget, jamais de hex en dur dans `ui/`.
- `config.py`, `are.py`, `classifier.py` : jamais d'import tkinter au niveau module (les tests tournent sans interface).
- Ne jamais lire, afficher ni committer `config.json` (clés API), `agenda_liaisons.json`, ni les PDF ou noms d'employeurs réels.

## Onglets UI (package ui/)

1. **Classer des PDF** (ex-Analyser & Classer) — `onglet_analyse.py` (`TableauPages`, `DialogueEdition`) — glisser-déposer PDF, analyse IA, classification
2. **Mes droits** (ex-Suivi Intermittent, renommé 2026-12-18) — `onglet_suivi.py` / `OngletSuivi` — suivi ARE, alerte seuil 14 400€ ; bouton « Droit d'option » → `DialogueDroitOption` : reliquat régime général saisi (clés config `rg_aj`, `rg_jours`, vides par défaut) vs nouveau droit intermittent sur la fenêtre glissante (12 mois avant la fin du dernier contrat) ; calculs purs dans `are.fenetre_reference`, `prochaine_sortie`, `meilleure_aj`, `droit_option`, `jours_general_a_consommer`, `brut_manquant_option` (pistes si refus + schéma 3 barres ; 507 h + AJ RG ≤ 20 € ou montant global ≥ +30 %, hypothèse AJ × 365 j)
3. **Mes contrats** (ex-Historique & Contrats futurs, renommé 2026-12-18) — `onglet_historique.py` / `OngletHistorique` — navigation année/mois, liste AEM, fiche éditable, contrats futurs, import agenda Google
4. **Mes documents** — `onglet_documents.py` / `OngletDocuments` — tous les PDF d'un mois (tous types), filtre type, aperçu intégré
4b. **Bilans** (ex-Bilan par période) — `onglet_recap.py` / `OngletRecap` — tableau tous documents + prévisionnels par période ARE
5. **Revenus** — `onglet_revenus.py` / `OngletRevenus` — vue pluriannuelle (par période ARE), répartition employeur/type, export CSV
6. **Ranger mes dossiers** (ex-Scan & Déplacement) — `onglet_scan.py` / `OngletScan` — scan dossier et déplacement en masse
7. **Employeurs** — `onglet_employeurs.py` / `OngletEmployeurs` — CRUD liste employeurs

Note : l'onglet "Calcul AEM" (`OngletCalcul`) a été retiré (2026-08-27) — jugé non fonctionnel/confus par l'utilisateur (scannait un seul dossier mensuel, pas le dossier de base). L'estimation ARE (formule A+B+C) reste accessible depuis Mes droits → "Calculer ARE & Congés Spectacle".

## Système de thèmes (theme.py)

- Style « chaleureux » choisi par Florent le 18/12/2026 : fond crème, barre latérale beige, accent doré, titres en serif (Instrument Serif embarquée dans `assets/fonts/`, repli Georgia). 2 palettes seulement : `"clair"` et `"sombre"` (les anciennes 19 palettes ont été retirées ; un nom inconnu en config retombe sur `"clair"` via `nom_valide`)
- Thème mémorisé dans `config["theme"]`, appliqué au démarrage par `apply_theme(root, nom)` avant toute création de widget ; `appliquer_theme(root, nom)` bascule à chaud (les couleurs codées en dur dans les onglets ne suivent qu'au redémarrage)
- TOUTES les constantes couleur (`TH.PRIMARY`, `TH.SUCCESS`, `TH.ROW_AEM`, `TH.BTN_SUCCESS`…) dépendent du thème : les lire au moment de créer le widget, jamais de hex en dur dans `ui/`
- Composants : `TH.Bouton` / `TH.bouton(..., principal=True)` (bouton arrondi dessiné sur Canvas, un seul principal doré par écran), `TH.Carte` (carte arrondie, contenu dans `.inner`), `TH.titre_page`, polices `FONT_TITLE` / `FONT_SECTION` (serif)
- sv_ttk dessine toujours les widgets ttk (tableaux, champs, listes) ; il repeint tout en gris sur `<<ThemeChanged>>` (événement différé) → `_surveiller_theme_sv` réapplique la palette juste après
- Barre de titre sombre sous Windows via `DwmSetWindowAttribute` (ctypes, sans dépendance)
- Navigation : colonne à gauche `NavigationLaterale` (ui/fenetre_principale.py) à la place du `ttk.Notebook` ; `self.navigation.select(page)` / `select()` sans argument renvoie la page courante ; `self.notebook` reste un alias du conteneur des pages
- **Performance** : option_add utilise des sélecteurs de classe précis (`*Frame`, `*Label`, etc.) — jamais le wildcard `*`
- `tk.LabelFrame` a pour classe Tk `Labelframe` (pas `LabelFrame`) : les deux sont ciblées dans `option_add` et `_recolorer_widgets`

## Contrats prévisionnels (previsionnel.py)

- Stockage : `%APPDATA%\IntermitDoc\previsionnels.json`
- Champs : `id`, `annee`, `mois`, `employeur`, `date_debut`, `date_fin`, `heures`, `salaire_brut`, `date_saisie`
- `id` auto-généré : `prev_YYYY-MM-DD_N`
- **Dédoublonnage** (déclenché à l'Actualiser de Suivi et Récap) :
  - Niveau 1 (auto-suppression) : même `annee + mois + employeur + date_debut` exact
  - Niveau 2 (avertissement) : même employeur/mois, dates chevauchantes mais `date_debut` différent
- `_DialogueRapportDedup` affiche ce qui a été supprimé + ce qui reste pour mois courant/précédent
- Affichage dans Récap : tag `"previsionnel"` (violet italique), colonne Type affiche ⏳

## Onglet Mes contrats (Historique) — points clés

- Navigation année (combobox) + mois (combobox + flèches ◀ ▶)
- Liste contrats AEM + prévisionnels, colonnes triables
- **Double-clic** → `FenetreApercu` (visionneuse plein écran)
- **Clic droit** → menu contextuel : 📄 Ouvrir / 📁 Explorateur / 📋 Dupliquer / 💾 Sauvegarder / 🗑 Supprimer
- `_iid_index` : dict `{iid_tree: index_liste}` — rebuild à chaque rechargement (évite le bug "détails sur dernier élément seulement")
- **Dupliquer vers d'autres dates** : `_DialogueDupliquerContrat` avec `tkcalendar` (`selectmode="day"` + `<<CalendarSelected>>`)
- Bouton **+ Contrat Futur** : `_DialogueContratFutur` avec combobox employeurs

## Structure des fichiers classifiés

```
D:\document pro\intermitent\
  ANNEE\
    MM Mois\          (ex: 07 Juillet)
      AEM\            [AEM] AAAA-MM-JJ Employeur Xh YYYEUR.pdf
      BP\
      CS\
      CT\
      STC\
```

## Données utilisateur

- dossier_base : `D:/document pro/intermitent`
- Date anniversaire ARE : 28/03 (annexe 8)
- Seuil renouvellement : 507h sur 12 mois glissants
- Période ARE courante : 22/03/2026 → 21/03/2027

## Préférences de Code

- Langue : toujours répondre en **français**, code et commentaires en **anglais**
- Style : Python 3.10+, fonctions courtes, early returns, try/except explicites
- Tkinter : frames imbriquées, grid ou pack (pas les deux dans le même widget)
- Pas de commentaires évidents — seulement si le WHY n'est pas clair
- Ne pas créer de nouveaux fichiers inutiles — préférer éditer l'existant

## Règle d'or Avant de Coder

- Si la modification touche plus de 2 fichiers : valider le plan d'abord
- Après toute modification de `classifier.py`, `ui/` ou `theme.py` : recompiler l'exe
- Ne jamais utiliser `shutil.move()` en masse sans prévisualisation et confirmation explicite
- Le dossier de destination est TOUJOURS `dossier_base/annee/mois/TYPE/` — jamais le dossier parent du fichier source
- Après toute modification de logique métier : lancer `python -m pytest tests/ -v`

## Dépendances

- Toujours ajouter un nouveau package à `requirements.txt` immédiatement après `pip install`
- Le `.spec` PyInstaller référence les packages via `collect_all()` — vérifier qu'il est à jour aussi
- Si un widget Tkinter tombe en fallback silencieux, vérifier d'abord si son package est installé (`python -c "import X"`)

## Dépendances

- `config.py` ne doit JAMAIS importer tkinter au niveau module (import local dans les fonctions de dialogue) — sinon les tests plantent à la collecte hors Windows
- `Path.rename()` sur Windows lève `FileExistsError` si la destination existe (contrairement à Linux)
- `rglob("[AEM]*.pdf")` traite `[AEM]` comme une classe de caractères — utiliser `os.walk()` avec comparaison exacte
- `traites.json` stocke le SHA-256 du fichier SOURCE (avant injection metadata) — les fichiers classifiés ont un hash différent, c'est normal
- `date_debut` dans traites.json contient le jour seul (ex: "01"), pas une date complète — ne jamais parser `[:4]` pour l'année
- `tkcalendar` : utiliser `selectmode="day"` + événement `<<CalendarSelected>>` + `self._cal.selection_get()` — l'événement `<<CalendarDay>>` n'existe pas
- `sv_ttk` : ne jamais appeler `sv_ttk.set_theme()` dans `option_add("*", ...)` — utiliser des sélecteurs de classe précis pour éviter les ralentissements
- `option_add("*", ...)` avec wildcard est très lent — toujours cibler une classe spécifique
- Le verrou `_dedup_en_cours` vit dans `ui/commun.py` et doit être lu/écrit via `commun._dedup_en_cours` (jamais `from ui.commun import _dedup_en_cours` ni `global`, sinon chaque onglet a sa propre copie)
- `_iid_index` dans OngletHistorique doit être rebuild via `enumerate` (pas `len()-1`) après chaque insert dans le Treeview
