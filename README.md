# IntermitDoc — Assistant administratif de l'intermittent du spectacle

IntermitDoc classe automatiquement vos documents PDF (AEM, bulletins de paie, contrats…),
suit vos heures pour le renouvellement de vos droits ARE et estime votre allocation
journalière selon les formules officielles France Travail.

**Aucune compétence technique requise** : téléchargez, installez, lancez.

> ⚠️ **Estimations uniquement.** Les montants, dates et droits affichés par IntermitDoc
> sont des **estimations** à titre indicatif. Ce n'est ni un conseil juridique, ni une
> décision de France Travail : seul France Travail fixe vos droits réels. Vérifiez toujours
> avec vos documents officiels et votre agence. Logiciel libre et gratuit, **fourni sans
> aucune garantie** (voir [Licence](#licence)).

---

## À quoi ça sert

En tant qu'intermittent, vous accumulez des dizaines de PDF chaque année : attestations
employeur, bulletins de paie, contrats, soldes de tout compte… IntermitDoc s'occupe de
tout :

- **Range** chaque document au bon endroit, avec un nom clair et cohérent
- **Lit** automatiquement l'employeur, la période, les heures et le salaire
- **Suit** votre progression vers le seuil des 507 h qui ouvre vos droits
- **Estime** votre allocation journalière (ARE) avec les vraies formules France Travail
- **Anticipe** grâce aux contrats prévisionnels : voyez où vous en serez après vos
  prochains cachets, importables automatiquement depuis votre agenda Google
- **Alerte** quand votre revenu dépasse le seuil où déclarer en intermittent n'est plus
  rentable

Tout se passe sur votre ordinateur, sauf l'analyse par IA (optionnelle) : voir
[Clé API et confidentialité](#clé-api-et-confidentialité).

---

## Comment ça marche — les 8 onglets

### 1. Classer des PDF
Le cœur du programme. Déposez un ou plusieurs PDF (ou un dossier entier) : le programme
lit le texte, identifie le type de document, l'employeur, la période, les heures et le
salaire brut. Pour les AEM, une seconde analyse cible précisément les libellés officiels
Unedic (« Nombre d'HEURES effectuées », « salaire brut soumis à la contribution
d'assurance chômage »). Chaque document déjà traité est reconnu — pas de doublon possible.
Vous vérifiez, corrigez si besoin, puis classez d'un clic.

### 2. Mes droits
Votre tableau de bord ARE :
- **Période automatique** calculée depuis votre date anniversaire
- **Jauge 507 h** : vos heures réelles + prévisionnelles vers le seuil de renouvellement
- **Indicateurs** : heures travaillées, heures manquantes, salaire brut, SJR, allocation
  journalière estimée, nombre de documents — chaque tuile affiche la valeur réelle **et**
  la projection avec vos contrats prévisionnels (⏳)
- **Alerte seuil de rentabilité** : au-delà de 14 400 € brut (réel + prévisionnel) sur la
  période, le programme signale qu'il n'est plus rentable de déclarer en intermittent
- **Calculer ARE & Congés Spectacle** : détail complet de l'estimation
- **Droit d'option** : vous saisissez l'allocation journalière et les jours restants de votre
  chômage régime général (champs vides au départ, gardés sur votre PC). La fenêtre calcule le
  nouveau droit intermittent sur les 12 mois avant la fin du dernier contrat (heures/507, heures
  manquantes, AJ brute/nette, date de sortie de chaque contrat = sa date de début + 12 mois) et
  indique si l'option semble possible : 507 h et soit AJ régime général ≤ 20 €, soit nouveau
  montant global ≥ 30 % au-dessus du reliquat. Si ce n'est pas possible, elle indique combien
  de jours de régime général consommer, ou quel brut intermittent ajouter, avec un schéma en
  3 barres. Simulation possible avec les prévisionnels.
  Ce sont des estimations

### 3. Mes contrats (historique et contrats futurs)
Navigation mois par mois dans vos contrats. Double-clic : aperçu du PDF. Clic droit :
ouvrir, dupliquer vers d'autres dates (calendrier), modifier, supprimer (sélection
multiple possible). Bouton **+ Contrat Futur** pour saisir un engagement à venir, et
**📅 Agenda...** pour importer automatiquement vos prévisionnels depuis un agenda Google
(lien ICS, sans OAuth) via une table de correspondance mot-clé du titre → employeur/type
entièrement personnalisable, avec un nombre d'heures type par employeur (ex. LR GROUP : 7 h) appliqué automatiquement aux contrats importés ; les tags de travail (`[taff]`, `[Flo]`…) tolèrent majuscules et fautes de frappe.

### 4. Mes documents
Parcourez d'un coup d'œil **tous les documents d'un mois** (AEM, bulletins de paie, CS, CT,
STC) : navigation année/mois, filtre par type, aperçu PDF intégré à droite (pages, plein
écran, ouverture dans votre lecteur, accès au dossier du mois).

### 4b. Bilans (par période)
Vue d'ensemble par période anniversaire ARE : toutes vos périodes côte à côte (heures,
salaire, contrats, employeurs, droits ouverts ou non) + tableau détaillé de tous les
contrats, filtrable par type de document, avec alerte sur les bulletins de paie sans AEM
correspondante.

### 5. Revenus
Vue transversale toutes périodes ARE confondues : graphique d'évolution du salaire brut
(réel + prévisionnel, avec % d'évolution d'une période sur l'autre), tableau par période,
répartition par employeur et par type de document, revenu mensuel moyen, estimation nette
(taux d'abattement personnalisable), historique du seuil de rentabilité, export CSV.

### 6. Ranger mes dossiers (scan et déplacement)
Scanne un dossier plein de PDF en vrac et propose un classement en masse, avec
prévisualisation et confirmation avant tout déplacement.

### 7. Employeurs
Votre carnet d'employeurs. Les noms enregistrés ici sont reconnus **directement dans le
texte des documents** — détection instantanée et fiable pour vos employeurs habituels.
Fusion des doublons intégrée (« LR GROUP » / « Lr Group »).

---

## Utilisation au quotidien

1. Onglet **Analyse** : glissez vos PDF
2. Cliquez **Analyser le PDF** — les informations sont détectées automatiquement
3. Vérifiez / corrigez si besoin (double-clic sur une ligne)
4. Cliquez **Classifier** : le fichier est renommé et rangé au bon endroit

Vos fichiers sont classés selon ce modèle :

```
<dossier de classement>\
  2026\
    07 Juillet\
      AEM\   [AEM] 2026-07-18 LA VOUIVRE 6h 140EUR.pdf
      BP\    CS\    CT\    STC\
```

### Documents reconnus

| Code | Nom complet |
|------|-------------|
| AEM  | Attestation Employeur Mensuelle |
| BP   | Bulletin de Paie |
| CS   | Contrat CDDU spectacle / Congés Spectacles |
| CT   | Contrat ou certificat de travail |
| STC  | Solde de Tout Compte |

---

## Contrats prévisionnels

Vous pouvez saisir vos engagements futurs (depuis Mes contrats). Ils apparaissent
en violet italique partout et alimentent les projections (jauge 507 h, indicateurs ⏳).

Quand l'AEM réelle arrive et est classée, le programme **détecte et supprime
automatiquement** le prévisionnel correspondant (même employeur, même mois, même date de
début). En cas de chevauchement ambigu, il vous avertit au lieu de supprimer. Un rapport
s'affiche à chaque actualisation si des prévisionnels ont été nettoyés.

---

## Calcul de l'allocation (formules officielles France Travail)

L'allocation journalière est estimée avec la formule intermittents **AJ = A + B + C** :

| Partie | Annexe 8 (technicien) | Annexe 10 (artiste) |
|---|---|---|
| A (salaires) | AJ min × (42 % × SR ≤ 14 400 € + 5 % au-delà) / 5000 | AJ min × (36 % × SR ≤ 13 700 € + 5 % au-delà) / 5000 |
| B (heures) | AJ min × (26 % × NHT ≤ 720 h + 8 % au-delà) / 507 | AJ min × (26 % × NHT ≤ 690 h + 8 % au-delà) / 507 |
| C (fixe) | AJ min × 40 % | AJ min × 70 % |
| Plancher | 38,00 € | 44,00 € |

AJ minimale : 31,96 € (depuis juillet 2023, pas de revalorisation en juillet 2026), plafond
174,80 €/j. Déductions : entre 31,96 et 62 €/j, retraite complémentaire 0,93 % du SJM (salaire ÷
(heures ÷ 8), ou ÷ 10 en annexe 10) ; au-delà de 62 €/j, CSG + CRDS 0,5 % (assiette 98,25 %)
à la place. Le taux de CSG (plein 6,2 %, réduit 3,8 % ou exonéré) se règle dans Paramètres,
d'après la lettre d'ouverture de droits. Chaque année, au premier lancement après le 1er janvier, l'app
rappelle de revérifier ce taux et d'installer la dernière mise à jour (taux SMIC, AE…). Franchise congés payés : jours travaillés × 2,5 / 24 (max 30 j). Franchise salaires :
(SR ÷ SMIC mensuel) × (SJM ÷ (3 × SMIC journalier)) − 27, sans plafond, étalée sur 8 mois max.
Les droits courent jusqu'à la date anniversaire (12 mois). Toutes ces valeurs sont dans
`are.py` (vérifiées en décembre 2026). Si votre annexe est « 8+10 », l'estimation retient la
plus favorable.

> ⚠ Ces calculs sont des **estimations** — seul France Travail calcule vos droits exacts.
> Vous pouvez recouper avec [tauxintermittent.net](http://tauxintermittent.net/allocation-journaliere/).

---

## Installation

### Installeur (recommandé)

1. Téléchargez `IntermitDoc-Setup-X.Y.Z.exe` depuis la page
   [Releases](https://github.com/ethilbalde/IntermitDoc/releases/latest)
2. Double-cliquez, suivez l'assistant (aucun droit administrateur requis)
3. À la première installation, une page vous demande le dossier où ranger vos PDF classés
   (en mise à jour, rien n'est redemandé et votre dossier est conservé)
4. À la fin, le guide d'utilisation s'ouvre dans votre navigateur et le programme se lance

Un raccourci est créé dans le menu Démarrer (et sur le Bureau si vous cochez l'option).
L'assistant propose aussi d'installer **Tesseract OCR** (coché par défaut, ignoré
automatiquement s'il est déjà présent ; Windows demande alors une autorisation administrateur) — nécessaire uniquement si vous analysez des PDF
scannés/photographiés sans texte numérique ; vous pouvez décocher si vous n'en avez pas
l'usage.

La désinstallation se fait via **Paramètres → Applications**, et conserve vos données
(clés API, employeurs, contrats) en cas de réinstallation ultérieure.

### Alternative — zip portable

Si vous préférez ne rien installer (ex : usage depuis une clé USB) : téléchargez
`IntermitDoc-vX.Y.Z-win64.zip`, dézippez, lancez `IntermitDoc.exe` directement.

Aucune installation de Python n'est nécessaire dans les deux cas. Windows 10/11.

### Premier lancement

Au premier démarrage, le programme vous demande :

- **Votre clé API IA** — pour l'analyse automatique des PDF (voir section technique
  ci-dessous pour les fournisseurs). Sans clé, le programme classe par heuristiques
  locales, plus lent mais fonctionnel.
- **Votre annexe** : **8** (technicien), **10** (artiste) ou **8+10** — elle pilote les
  formules de calcul de votre allocation.
- **Votre dossier de classement** : là où les PDF classés seront rangés.
- **Votre date anniversaire** ARE (JJ/MM) pour le calcul automatique de votre période.

Vos réglages et données sont stockés dans `%APPDATA%\IntermitDoc\` sur **votre** machine.

**Sauvegarde automatique** : à chaque fermeture, l'app copie `employeurs.json`, `traites.json` et
`previsionnels.json` dans `%APPDATA%\IntermitDoc\sauvegardes\AAAA-MM-JJ_HHMMSS\` et garde les
10 copies les plus récentes. Pour restaurer, fermez l'app et recopiez le fichier voulu dans
`%APPDATA%\IntermitDoc\`. `config.json` (clés API) et `agenda_liaisons.json` (lien d'agenda)
ne sont jamais copiés. Ces copies restent sur le même disque : elles ne protègent pas d'une panne.

---

## Clé API et confidentialité

- **Chaque utilisateur crée SA PROPRE clé API** chez le fournisseur d'IA de son choix
  (Anthropic, OpenAI, Google ou Mistral) et en **paie l'usage lui-même**. Le programme
  affiche un lien pour créer la clé dans Outils → Boost IA. Aucune clé
  n'est fournie avec le programme. Sans clé, le classement fonctionne par heuristiques
  locales (moins précis).
- **Ce qui part sur Internet** : lors d'une analyse IA, le texte extrait des PDF
  (qui peut contenir nom, adresse, salaire…) est envoyé au fournisseur que vous avez
  choisi, avec votre clé. Ses conditions et son tarif s'appliquent. Si cela vous gêne,
  n'activez pas l'IA.
- **Ce qui reste en local** : vos PDF, leur classement, vos employeurs, contrats,
  prévisionnels et réglages, dans `%APPDATA%\IntermitDoc\` et dans votre dossier de
  classement. Aucun compte, aucune télémétrie.
- Les clés API sont enregistrées en clair dans `config.json` sur votre PC : ne
  partagez jamais ce fichier.
- L'exe distribué ne contient **aucune donnée personnelle**.
- Seule connexion hors analyse IA : la recherche de mises à jour sur GitHub.

## Mises à jour

Le programme vérifie les nouvelles versions au démarrage (menu **Outils → Mises à jour**)
et peut se mettre à jour tout seul depuis les releases GitHub.

## Licence

IntermitDoc est un logiciel libre distribué sous licence **GNU AGPL-3.0** (fichier
[LICENSE](LICENSE)). Vous pouvez l'utiliser, le copier, le modifier et le redistribuer
selon ses termes ; si vous diffusez une version modifiée, vous devez en fournir le code
source sous la même licence. Il est fourni **sans aucune garantie**, y compris sur
l'exactitude des calculs. Les composants tiers et leurs licences sont listés dans
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---
---

# Partie technique

## Fournisseurs IA supportés

L'analyse automatique des PDF s'appuie sur un modèle d'IA. Quatre fournisseurs sont
supportés — configurables dans **Outils → Boost IA** :

| Fournisseur | Modèle | Qualité | Latence | Configuration |
|---|---|---|---|---|
| **Claude** (Anthropic) | claude-sonnet-5-5 | ⭐⭐⭐⭐⭐ Excellent français | Moyen | Défaut, recommandé |
| OpenAI | gpt-4o | ⭐⭐⭐⭐⭐ Très bon | Rapide | Menu Outils → Boost IA |
| Google Gemini | gemini-1.5-flash | ⭐⭐⭐⭐ Bon multilangue | Rapide | Menu Outils → Boost IA |
| Mistral | mistral-small-latest | ⭐⭐⭐⭐ Bon, léger | ⭐ Très rapide | Menu Outils → Boost IA |

Créez une clé sur le site du fournisseur choisi
([console.anthropic.com](https://console.anthropic.com) pour Claude). Dans **Outils →
Boost IA**, chaque fournisseur a un lien **🔑 Obtenir / recréer une clé API** qui ouvre
directement la bonne page, et un bouton **↻ Actualiser** qui récupère la liste des
modèles disponibles. Si la clé manque, est refusée ou si la connexion internet coupe,
un message explique quoi faire. Sans clé API, le
programme classe par heuristiques locales (détection de mots-clés) — plus lent, moins
précis, mais fonctionnel.

## Tesseract OCR (optionnel)

L'OCR n'est utile que pour les PDF **scannés sans texte intégré** (rare — la plupart des
AEM et bulletins de paie contiennent déjà du texte numérique, extrait directement sans
OCR). Le programme cherche Tesseract au chemin par défaut
`C:\Program Files\Tesseract-OCR\tesseract.exe`.

- **L'installeur `.exe` le propose automatiquement** (case cochée par défaut, ignorée si
  déjà présent) — installation silencieuse au chemin standard.
- Installé ailleurs ? Reconfigurez le chemin dans **Outils → Paramètres → Chemin
  Tesseract**, ou éditez `config.json` : `"tesseract_path": "C:\\votre\\chemin\\tesseract.exe"`
- Absent ? Aucun problème si vos PDF contiennent du texte (cas courant) — seuls les
  documents image tomberont en type INCONNU et devront être complétés manuellement.

Téléchargement manuel : [Tesseract OCR (UB Mannheim)](https://github.com/UB-Mannheim/tesseract/wiki).

## Lancement depuis les sources

Installez Python 3.10+ :
- **Windows** : [python.org](https://www.python.org/downloads/) (cochez « Add Python to
  PATH ») ou via [Microsoft Store](https://apps.microsoft.com/detail/9NRWMJP3717K)
- Vérification : `python --version` doit afficher 3.10 ou +

```bash
pip install -r requirements.txt
python main.py
```

## Tests

```bash
python -m pytest tests/ -v
```

## Soutenir le projet

IntermitDoc est gratuit. Si il vous est utile, vous pouvez [soutenir le développeur sur Ko-fi](https://ko-fi.com/ethilbalde).

Le bouton **Soutenir le développeur** (barre de gauche, et menu **Aide**) ouvre la même page.

## Installeur Windows

Pas besoin de Python ni de compiler quoi que ce soit : téléchargez directement le
dernier installeur depuis la page des [releases GitHub](https://github.com/ethilbalde/IntermitDoc/releases/latest)
(`IntermitDoc-Setup-X.Y.Z.exe`), lancez-le et suivez l'assistant.

## Architecture

| Fichier | Rôle |
|---|---|
| `main.py` | point d'entrée |
| `ui/` | interface Tkinter, un module par onglet (`onglet_*.py`) + `commun.py`, `dialogues.py`, `fenetre_principale.py` |
| `extractor.py` | extraction texte PDF (PyMuPDF) |
| `analyzer.py` | analyse IA (Claude par défaut ; OpenAI / Gemini / Mistral en option) |
| `classifier.py` | renommage + copie vers l'arborescence |
| `config.py` | configuration, logs, registre des fichiers traités |
| `previsionnel.py` | contrats prévisionnels + dédoublonnage |
| `agenda.py` | import de prévisionnels depuis un agenda Google (lien ICS) |
| `updater.py` | mise à jour automatique via GitHub Releases |
