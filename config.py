"""
Configuration d'IntermitDoc.
Gestion de la persistance des paramètres via config.json.
"""
import json
import threading
from pathlib import Path

import sys as _sys

_LOCK_TRAITES = threading.Lock()

def _dossier_config() -> Path:
    # Quand lance depuis le .exe PyInstaller : sauvegarder dans %APPDATA%
    # Ce dossier n est jamais efface par les rebuilds
    if getattr(_sys, "frozen", False):
        appdata = Path(_sys.executable).parent  # fallback
        try:
            import os
            appdata_env = os.environ.get("APPDATA")
            if appdata_env:
                dossier = Path(appdata_env) / "IntermitDoc"
                dossier.mkdir(parents=True, exist_ok=True)
                return dossier
        except Exception:
            pass
        return appdata
    # Quand lance en mode script Python : meme dossier que config.py
    return Path(__file__).parent

CONFIG_FILE     = _dossier_config() / "config.json"
EMPLOYEURS_FILE = _dossier_config() / "employeurs.json"
TRAITES_FILE    = _dossier_config() / "traites.json"
LOG_FILE        = _dossier_config() / "intermitdoc.log"
BACKUP_DIR      = _dossier_config() / "sauvegardes"
BACKUP_KEEP     = 10

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
import logging as _logging
from logging.handlers import RotatingFileHandler as _RotatingFileHandler

def _init_logger() -> _logging.Logger:
    logger = _logging.getLogger("IntermitDoc")
    if logger.handlers:
        return logger  # déjà initialisé
    logger.setLevel(_logging.DEBUG)
    # Fichier rotatif : 1 Mo max, 30 fichiers gardés
    fh = _RotatingFileHandler(
        LOG_FILE, maxBytes=1_000_000, backupCount=30, encoding="utf-8"
    )
    fh.setLevel(_logging.DEBUG)
    fmt = _logging.Formatter("%(asctime)s  %(levelname)-7s  %(message)s",
                              datefmt="%Y-%m-%d %H:%M:%S")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    return logger

logger = _init_logger()

# Single source of truth for Claude model ids
MODELE_CLAUDE_DEFAUT = "claude-sonnet-5-5"

# Ids written by older versions into config.json; migrated on load
MODELES_CLAUDE_OBSOLETES = {
    "claude-sonnet-4-6",
    "claude-sonnet-4-5",
    "claude-haiku-4-5",
    "claude-haiku-4-5-20251001",
}

# url_cle: page where the user creates an API key (a lost key cannot be
# recovered, only replaced by a new one)
IA_PROVIDERS = {
    "claude":  {"nom": "Claude (Anthropic)", "modele": MODELE_CLAUDE_DEFAUT,
                "url_cle": "https://platform.claude.com/settings/keys"},
    "openai":  {"nom": "GPT-4o (OpenAI)",    "modele": "gpt-4o-mini",
                "url_cle": "https://platform.openai.com/api-keys"},
    "gemini":  {"nom": "Gemini (Google)",     "modele": "gemini-1.5-flash",
                "url_cle": "https://aistudio.google.com/app/apikey"},
    "mistral": {"nom": "Mistral AI",          "modele": "mistral-small-latest",
                "url_cle": "https://console.mistral.ai/api-keys"},
    "local":   {"nom": "IA locale (bêta, sur votre PC)", "modele": "qwen3-vl:4b-instruct",
                "url_cle": "https://ollama.com/download", "local": True},
}

DEFAULT_CONFIG = {
    "api_key": "",
    "tesseract_path": "C:/Program Files/Tesseract-OCR/tesseract.exe",
    "dossier_base": "",
    "langue_ocr": "fra+eng",
    "seuil_confiance": 0.7,
    "modele_claude": MODELE_CLAUDE_DEFAUT,
    "date_anniversaire": "",   # JJ/MM de la date anniversaire intermittent
    "annexe": "",              # "8", "10", ou "8+10"
    "taux_abattement_net": 23.0,  # % estimatif brut -> net (onglet Revenus) — charges
    # salariales intermittent du spectacle (retraite compl. Audiens, CSG/CRDS,
    # assurance chômage) ramènent généralement le net à ~75-78% du brut.
    "remise_facture_ae": 10.0,  # % de remise consentie à l'employeur vs coût salarié
    "type_entreprise_ae": "services",  # "vente", "services" ou "bnc" (cf. TYPES_ENTREPRISE_AE)
    "ia_providers": {
        "claude":  {"enabled": True,  "api_key": ""},
        "openai":  {"enabled": False, "api_key": ""},
        "gemini":  {"enabled": False, "api_key": ""},
        "mistral": {"enabled": False, "api_key": ""},
        "local":   {"enabled": False, "api_key": "", "modele": "qwen3-vl:4b-instruct"},
    }
}

MOIS_DOSSIERS = {
    "01": "01 Janvier",
    "02": "02 Fevrier",
    "03": "03 Mars",
    "04": "04 Avril",
    "05": "05 Mai",
    "06": "06 Juin",
    "07": "07 Juillet",
    "08": "08 Aout",
    "09": "09 Septembre",
    "10": "10 Octobre",
    "11": "11 Novembre",
    "12": "12 Decembre",
}

TYPES_DOCUMENTS = ["AEM", "BP", "CS", "CT", "STC", "INCONNU"]


def charger_config() -> dict:
    """Charge la config depuis config.json. Crée le fichier si inexistant."""
    if not CONFIG_FILE.exists():
        sauvegarder_config(DEFAULT_CONFIG.copy())
        return DEFAULT_CONFIG.copy()

    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            config = json.load(f)
    except (json.JSONDecodeError, OSError):
        config = {}

    for key, val in DEFAULT_CONFIG.items():
        if key not in config:
            config[key] = val

    # Fusionner ia_providers sans ecraser les cles existantes
    if "ia_providers" not in config:
        config["ia_providers"] = {}
    for provider_id, defaults in DEFAULT_CONFIG["ia_providers"].items():
        if provider_id not in config["ia_providers"]:
            config["ia_providers"][provider_id] = dict(defaults)
        else:
            for k, v in defaults.items():
                if k not in config["ia_providers"][provider_id]:
                    config["ia_providers"][provider_id][k] = v

    # Synchroniser la cle Claude principale avec ia_providers
    if config.get("api_key"):
        config["ia_providers"]["claude"]["api_key"] = config["api_key"]

    _migrer_modeles_claude(config)
    return config


def _migrer_modeles_claude(config: dict) -> None:
    """Remplace les identifiants de modeles Claude obsoletes par le modele courant."""
    if config.get("modele_claude") in MODELES_CLAUDE_OBSOLETES:
        config["modele_claude"] = MODELE_CLAUDE_DEFAUT
    claude_cfg = config.get("ia_providers", {}).get("claude", {})
    if claude_cfg.get("modele") in MODELES_CLAUDE_OBSOLETES:
        claude_cfg["modele"] = MODELE_CLAUDE_DEFAUT


def modele_claude(config: dict | None) -> str:
    """
    Modele Claude a utiliser. Le champ modifiable dans la fenetre IA
    (ia_providers.claude.modele) prime sur l'ancienne cle modele_claude.
    """
    config = config or {}
    choisi = config.get("ia_providers", {}).get("claude", {}).get("modele", "").strip()
    return choisi or config.get("modele_claude") or MODELE_CLAUDE_DEFAUT


def sauvegarder_config(config: dict) -> None:
    """Sauvegarde la config dans config.json. Synchronise la cle Claude principale."""
    # Garder api_key principale en sync avec ia_providers.claude.api_key
    cle_claude = config.get("ia_providers", {}).get("claude", {}).get("api_key", "")
    if cle_claude:
        config["api_key"] = cle_claude
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)


def demander_api_key(parent=None) -> str | None:
    """Ouvre une boîte de dialogue pour saisir la clé API."""
    # Lazy import keeps config importable where tkinter is absent (CI, tests)
    import tkinter as tk
    from tkinter import simpledialog

    root = parent
    created = False
    if root is None:
        root = tk.Tk()
        root.withdraw()
        created = True

    api_key = simpledialog.askstring(
        "Clé API Anthropic",
        "Entrez votre clé API Anthropic :\n(Disponible sur console.anthropic.com)",
        parent=root,
        show="*"
    )

    if created:
        root.destroy()

    return api_key


def _autre_ia_utilisable(config: dict) -> bool:
    """True when an enabled provider can work without the Claude key."""
    for pid, pcfg in config.get("ia_providers", {}).items():
        if pid != "claude" and pcfg.get("enabled") and (pcfg.get("api_key") or pid == "local"):
            return True
    return False


def valider_config(config: dict, parent=None) -> bool:
    """
    Vérifie que la config est valide.
    Demande la clé API si absente.
    Retourne True si la config est utilisable.
    """
    if not config.get("api_key") and not _autre_ia_utilisable(config):
        api_key = demander_api_key(parent)
        if not api_key:
            from tkinter import messagebox
            messagebox.showerror(
                "Clé API manquante",
                "Une clé API Anthropic est requise pour analyser les documents."
            )
            return False
        config["api_key"] = api_key
        sauvegarder_config(config)

    return True


def charger_employeurs() -> list:
    """Charge la liste des employeurs connus depuis employeurs.json."""
    if not EMPLOYEURS_FILE.exists():
        return []
    try:
        with open(EMPLOYEURS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return sorted(data) if isinstance(data, list) else []
    except Exception:
        return []


def sauvegarder_employeurs(employeurs: list) -> None:
    """Sauvegarde la liste des employeurs connus."""
    with open(EMPLOYEURS_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(set(e.strip() for e in employeurs if e.strip())),
                  f, indent=2, ensure_ascii=False)


def calculer_empreinte(chemin: str) -> str:
    """SHA-256 des premiers 64 Ko du PDF — rapide et suffisant pour identifier un fichier."""
    import hashlib
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        h.update(f.read(65536))
    return h.hexdigest()


def charger_traites() -> dict:
    """Charge le registre des fichiers deja traites par IntermitDoc."""
    if not TRAITES_FILE.exists():
        return {}
    try:
        with open(TRAITES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def enregistrer_traite(chemin_source: str, info: dict) -> str:
    """
    Enregistre un fichier comme traite dans traites.json.
    Retourne l'empreinte calculee.
    """
    from datetime import date as _date
    empreinte = calculer_empreinte(chemin_source)
    with _LOCK_TRAITES:
        traites = charger_traites()
        traites[empreinte] = {
            "chemin_source":      chemin_source,
            "chemin_destination": info.get("chemin_destination", ""),
            "nom_fichier":        info.get("nom_fichier", ""),
            "date_traitement":    str(_date.today()),
            "type":               info.get("type", ""),
            "annee":              info.get("annee", ""),
            "mois":               info.get("mois", ""),
            "date_debut":         info.get("date_debut", ""),
            "date_fin":           info.get("date_fin", ""),
            "employeur":          info.get("employeur", ""),
            "heures":             info.get("heures", ""),
            "salaire_brut":       info.get("salaire_brut", ""),
        }
        with open(TRAITES_FILE, "w", encoding="utf-8") as f:
            json.dump(traites, f, indent=2, ensure_ascii=False)
    return empreinte


def verifier_traite(chemin: str) -> dict | None:
    """
    Verifie si un fichier a deja ete traite.
    Retourne le dict d'info ou None.
    """
    try:
        empreinte = calculer_empreinte(chemin)
        with _LOCK_TRAITES:
            return charger_traites().get(empreinte)
    except Exception:
        return None


def scanner_aem_classes(dossier_base: str) -> list:
    """
    Scanne récursivement dossier_base à la recherche de fichiers AEM classés.
    Retourne une liste de dicts {annee, mois, employeur, heures, salaire_brut, chemin}.
    Format attendu : [AEM] AAAA-MM-DD_DD Employeur Xh YYYYeurEUR.pdf
    """
    import re as _re
    base = Path(dossier_base)
    if not base.exists():
        return []

    resultats = []
    # Pattern : [AEM] 2025-03-01_31 Employeur 120h 2639EUR.pdf (ou variantes)
    pat = _re.compile(
        r"\[AEM\]\s*"
        r"(\d{4})-(\d{2})-\d{2}(?:_\d+)?\s+"   # année-mois
        r"(.+?)\s+"                               # employeur
        r"(\d+(?:[.,]\d+)?)h\s*"                 # heures
        r"(\d+(?:[.,]\d+)?)(?:EUR|eur)?",         # salaire
        _re.IGNORECASE,
    )

    for pdf in base.rglob("*.pdf"):
        nom = pdf.stem
        m = pat.search(nom)
        if not m:
            # Tentative sur le nom complet avec crochets
            continue
        annee, mois, employeur, heures_str, salaire_str = m.groups()
        try:
            heures      = float(heures_str.replace(",", "."))
            salaire_brut = float(salaire_str.replace(",", "."))
        except ValueError:
            continue
        resultats.append({
            "annee":       annee,
            "mois":        mois,
            "employeur":   employeur.strip(),
            "heures":      heures,
            "salaire_brut": salaire_brut,
            "chemin":      str(pdf),
            "nom":         pdf.name,
        })

    resultats.sort(key=lambda r: (r["annee"], r["mois"]))
    return resultats


def resoudre_dossier_base(config: dict) -> Path:
    """
    Résout le dossier de base pour les fichiers classifiés.
    Si non configuré, utilise le dossier Documents de l'utilisateur.
    """
    if config.get("dossier_base"):
        return Path(config["dossier_base"])
    return Path.home() / "Documents"


# ---------------------------------------------------------------------------
# Automatic data backup (run on app close)
# ---------------------------------------------------------------------------
# config.json (API keys) and agenda_liaisons.json (private ICS link) are
# deliberately excluded: backups must never duplicate secrets.
_BACKUP_NAME_FORMAT = "%Y-%m-%d_%H%M%S"


def fichiers_a_sauvegarder() -> list:
    from previsionnel import _chemin_prev
    return [EMPLOYEURS_FILE, TRAITES_FILE, _chemin_prev()]


def _est_dossier_sauvegarde(p: Path) -> bool:
    from datetime import datetime
    if not p.is_dir():
        return False
    try:
        datetime.strptime(p.name[:17], _BACKUP_NAME_FORMAT)
    except ValueError:
        return False
    return True


def _nettoyer_sauvegardes(dossier: Path, garder: int) -> None:
    import shutil
    anciens = sorted(p for p in dossier.iterdir() if _est_dossier_sauvegarde(p))
    for p in anciens[:max(len(anciens) - garder, 0)]:
        shutil.rmtree(p, ignore_errors=True)


def sauvegarder_donnees(sources: list | None = None,
                        dossier: Path | None = None,
                        garder: int = BACKUP_KEEP) -> Path | None:
    """
    Copy the user data JSON files into a timestamped sub-folder of
    `dossier` and keep only the `garder` most recent copies.
    Returns the new folder, or None if there was nothing to copy.
    Never raises: a failed backup must not block closing the app.
    """
    import shutil
    from datetime import datetime
    try:
        if sources is None:
            sources = fichiers_a_sauvegarder()
        sources = [Path(s) for s in sources]
        existants = [s for s in sources if s.is_file()]
        if not existants:
            return None
        dossier = Path(dossier or BACKUP_DIR)
        dossier.mkdir(parents=True, exist_ok=True)
        base = datetime.now().strftime(_BACKUP_NAME_FORMAT)
        cible = dossier / base
        n = 2
        while cible.exists():
            cible = dossier / f"{base}_{n}"
            n += 1
        cible.mkdir()
        for s in existants:
            shutil.copy2(s, cible / s.name)
        _nettoyer_sauvegardes(dossier, garder)
        logger.info("Sauvegarde des donnees : %d fichier(s) -> %s",
                    len(existants), cible)
        return cible
    except Exception:
        logger.exception("Sauvegarde des donnees echouee")
        return None
