# -*- coding: utf-8 -*-
"""
Analyse des documents via les APIs IA (Claude, OpenAI, Gemini, Mistral).
Classe le type de document et extrait les informations cles.
"""
import base64
import json
import re
import urllib.request
import urllib.error
from anthropic import Anthropic

from config import modele_claude, MODELE_LOCAL_DEFAUT

_client_cache: dict[str, Anthropic] = {}

def _get_client(api_key: str) -> Anthropic:
    if api_key not in _client_cache:
        _client_cache[api_key] = Anthropic(api_key=api_key)
    return _client_cache[api_key]


def _options_claude(modele: str) -> dict:
    """
    Extra request options. Claude 5.x models think by default; a short
    extraction task does not need it, so low effort keeps it fast and cheap.
    Older models (Haiku 4.5) reject effort, hence the version check.
    """
    m = re.match(r"claude-[a-z]+-(\d+)", modele)
    if not m or int(m.group(1)) < 5:
        return {}
    # extra_body: works whatever the installed SDK version
    return {"extra_body": {"output_config": {"effort": "low"}}}


def _texte_reponse(message) -> str:
    """Text of the reply; content[0] can be a thinking block on Claude 5.x."""
    for bloc in message.content:
        if getattr(bloc, "type", "") == "text":
            return bloc.text.strip()
    raise ValueError(f"Reponse sans texte (stop_reason={message.stop_reason})")

PROMPT_SYSTEME = """Tu es un assistant specialise dans la classification de documents administratifs francais pour les intermittents du spectacle.

Tu dois analyser le texte extrait d'une page PDF et identifier :
1. Le TYPE de document parmi : AEM, BP, CS, CT, STC, INCONNU
2. Les informations cles du document

TYPES DE DOCUMENTS :
- AEM : Attestation Employeur Mensuelle - contient "attestation employeur mensuelle", "AEM", "Unedic". PRIORITE ABSOLUE sur tous les autres types.
- BP : Bulletin de Paie / Fiche de Salaire - contient "bulletin de paie", "fiche de paie", cotisations sociales, net a payer. ATTENTION : un BP peut mentionner "conges spectacles" comme cotisation, ca reste un BP.
- CS : Contrat CDDU dans le spectacle OU document emis par l organisme Conges Spectacles (www.conges-spectacles.com). Classifier CS uniquement si le document provient de conges-spectacles.com ou est un contrat d engagement intermittent.
- CT : Contrat de travail ou Certificat de travail - contient "contrat de travail", "certificat de travail", CDI/CDD, avenant.
- STC : Solde de Tout Compte - contient "solde de tout compte", recu pour solde.
- INCONNU : Aucun des types precedents identifiables.

REGLES D EXTRACTION :
- Employeur : nom de l entreprise/association qui emploie (pas le salarie).
- Annee / Mois : le mois de CLASSEMENT du document (celui de la date de FIN
  de periode/contrat pour une AEM ; le mois du bulletin pour un BP, etc.)
- Date debut : format DD sur 2 chiffres, jour dans le mois de FIN ci-dessus
- Date fin : format DD sur 2 chiffres (dernier jour si periode)
- annee_debut / mois_debut (AEM uniquement, sinon omettre ou laisser vide) :
  Une AEM a deux champs de date distincts : "Date d'embauche (Date de debut
  du contrat)" et "Date de fin du contrat de travail". Si ces deux dates
  tombent dans des MOIS DIFFERENTS (ex: embauche 22/06/2026, fin de contrat
  20/07/2026 -- un contrat qui chevauche deux mois civils), renseigne
  annee_debut/mois_debut avec l annee/mois de la date d embauche, et mets
  date_debut au jour de cette date d embauche (22, pas 20). annee/mois
  restent ceux de la date de fin de contrat (mois de classement). Si les
  deux dates sont dans le meme mois (cas normal), laisse annee_debut et
  mois_debut vides ("").
- Confiance : valeur entre 0.0 et 1.0

REPONSE OBLIGATOIREMENT EN JSON valide, aucun texte avant ou apres :
{
  "type": "BP",
  "annee": "2024",
  "mois": "03",
  "date_debut": "01",
  "date_fin": "31",
  "annee_debut": "",
  "mois_debut": "",
  "employeur": "Productions XYZ",
  "confiance": 0.95,
  "notes": "Bulletin de paie Mars 2024"
}

Exemple AEM chevauchant deux mois (embauche 22/06/2026, fin de contrat
20/07/2026, mois de classement = juillet) :
{
  "type": "AEM",
  "annee": "2026",
  "mois": "07",
  "date_debut": "22",
  "date_fin": "20",
  "annee_debut": "2026",
  "mois_debut": "06",
  "employeur": "La Vouivre",
  "confiance": 0.95,
  "notes": "AEM juillet, contrat debute en juin"
}"""


PROMPT_DETAILS_AEM = """Tu es un assistant specialise dans l analyse d attestations employeur mensuelle (AEM) pour les intermittents du spectacle francais.

Extrais UNIQUEMENT ces deux valeurs du document en cherchant les libelles EXACTS suivants :

1. HEURES TRAVAILLEES :
   Cherche le libelle exact (avec ou sans accents/majuscules) :
   "Nombre d HEURES effectuees" ou "Nombre d'HEURES effectuees"
   Prends le nombre qui se trouve juste en face ou juste apres ce libelle.
   NE PAS confondre avec des horaires de journee (ex: "10h00", "22h30").

2. SALAIRE BRUT :
   Cherche le libelle exact (avec ou sans accents/majuscules) :
   "salaire brut soumis a la contribution d assurance chomage"
   ou "salaires bruts soumis a la contribution d assurance chomage"
   ou "salaire bruts soumis aux contributions d assurance chomage"
   Prends le montant numerique qui se trouve juste en face ou juste apres.

REPONSE OBLIGATOIREMENT EN JSON valide, rien d autre :
{
  "heures": "12",
  "salaire_brut": "180.52"
}

Si une valeur est introuvable, utilise "" (chaine vide).
Heures : nombre entier ou decimal sans unite (ex: "12", "35.5").
Salaire brut : nombre decimal avec point sans symbole (ex: "180.52", "2500.00")."""


_RE_NOM_CLASSIFIE = re.compile(
    r'^\[(?P<type>AEM|BP|CS|CT|STC|INCONNU)\]\s+'
    r'(?P<annee>\d{4})-(?P<mois>\d{2})-(?P<debut>\d{2})'
    r'(?:_(?P<fin>\d{2}|\d{4}-\d{2}-\d{2}))?'
    r'\s+(?P<employeur>.+?)'
    r'(?:\s+(?P<heures>\d+(?:\.\d+)?)h)?'
    r'(?:\s+(?P<salaire>\d+(?:\.\d+)?)EUR)?'
    r'\.pdf$',
    re.IGNORECASE,
)


def analyser_nom_fichier(nom_fichier: str) -> dict | None:
    """
    Si le nom de fichier correspond deja a notre convention de nommage,
    retourne directement les infos extraites sans appel IA.
    Retourne None si le nom ne correspond pas.
    """
    m = _RE_NOM_CLASSIFIE.match(nom_fichier.strip())
    if not m:
        return None
    annee_debut, mois_debut, debut = m.group("annee"), m.group("mois"), m.group("debut")
    fin_brut = m.group("fin")
    if fin_brut and len(fin_brut) == 10:
        # Contrat chevauchant deux mois : le fin fournit deja annee/mois
        # de classement (celui du dossier physique)
        date_fin = fin_brut
        annee, mois = date_fin[:4], date_fin[5:7]
    else:
        date_fin = fin_brut or debut
        annee, mois = annee_debut, mois_debut
    chevauche = (annee, mois) != (annee_debut, mois_debut)
    return {
        "type":        m.group("type").upper(),
        "annee":       annee,
        "mois":        mois,
        "date_debut":  debut,
        "date_fin":    date_fin,
        "annee_debut": annee_debut if chevauche else "",
        "mois_debut":  mois_debut if chevauche else "",
        "employeur":   m.group("employeur").strip(),
        "heures":      m.group("heures") or "",
        "salaire_brut":m.group("salaire") or "",
        "confiance":   1.0,
        "notes":       f"[Nom conforme] extrait depuis le nom de fichier",
        "erreur":      None,
    }


def extraire_info_nom_fichier(nom: str) -> dict:
    """
    Extrait les informations disponibles dans le nom de fichier.
    Retourne un dict partiel — les champs non trouves sont vides.
    Les dates ne sont JAMAIS utilisees directement : elles restent pour
    cross-validation uniquement (l IA verifie toujours dans le contenu).
    """
    from pathlib import Path as _Path
    base = _Path(nom).stem

    info = {
        "type": "", "annee": "", "mois": "",
        "date_debut": "", "date_fin": "", "employeur": "",
        "heures": "", "salaire_brut": "",
        "_source_nom": True,   # marqueur : ces infos viennent du nom
    }

    # Format IntermitDoc : [BP] 2025-03-01_31 Productions XYZ 10h 500EUR
    m = re.match(
        r'\[(\w+)\]\s+(\d{4})-(\d{2})-(\d{2})(?:_(\d{2}))?'
        r'\s+(.*?)(?:\s+(\d+(?:\.\d+)?)h)?(?:\s+(\d+(?:\.\d+)?)EUR)?$',
        base, re.IGNORECASE
    )
    if m:
        info["type"]        = m.group(1).upper()
        info["annee"]       = m.group(2)
        info["mois"]        = m.group(3)
        info["date_debut"]  = m.group(4)
        info["date_fin"]    = m.group(5) or m.group(4)
        info["employeur"]   = m.group(6).strip()
        info["heures"]      = m.group(7) or ""
        info["salaire_brut"]= m.group(8) or ""
        return info

    # Recherche generique : annee YYYY
    m = re.search(r'(20\d{2})', base)
    if m:
        info["annee"] = m.group(1)

    # Mois MM entre separateurs
    m = re.search(r'[-_\s](0[1-9]|1[0-2])[-_\s]', base)
    if m:
        info["mois"] = m.group(1)

    # Type de document dans le nom
    for t in ["AEM", "BP", "STC", "CS", "CT"]:
        if re.search(rf'\b{t}\b', base, re.IGNORECASE):
            info["type"] = t
            break

    return info


def fusionner_info_nom_analyse(info_nom: dict, analyse: dict) -> dict:
    """
    Complete l analyse IA avec les infos du nom de fichier pour les champs vides.
    Les dates de l analyse (contenu document) ont TOUJOURS priorite.
    """
    resultat = dict(analyse)
    for champ in ("type", "annee", "mois", "employeur", "heures", "salaire_brut"):
        if not resultat.get(champ) and info_nom.get(champ):
            resultat[champ] = info_nom[champ]
    # Les dates (date_debut, date_fin) viennent toujours du contenu — ne pas ecraser
    return resultat


def _normaliser_texte(s: str) -> str:
    """Supprime accents et met en minuscules pour comparaison."""
    import unicodedata
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.lower()


def chercher_employeur_connu(texte: str, employeurs: list) -> str:
    """
    Cherche si un employeur connu apparait dans le texte.
    Retourne le nom de l employeur tel que stocke dans la liste, ou "".
    """
    texte_norm = _normaliser_texte(texte)
    for emp in employeurs:
        if not emp.strip():
            continue
        emp_norm = _normaliser_texte(emp)
        if emp_norm and emp_norm in texte_norm:
            return emp
    return ""


# Regles locales prioritaires (ordre important : AEM avant CS)
_REGLES_PRIORITAIRES = [
    ("AEM", [
        "attestation employeur mensuelle",
        "attestation d'employeur mensuelle",
        "unedic",
        "aem",
    ]),
    ("CS", [
        "www.conges-spectacles.com",
        "conges-spectacles.com",
        "audiens conges spectacles",
    ]),
]


def _type_prioritaire(texte: str) -> str | None:
    texte_lower = texte.lower()
    for type_doc, mots_cles in _REGLES_PRIORITAIRES:
        if any(mot in texte_lower for mot in mots_cles):
            return type_doc
    return None


def analyser_document(texte: str, config: dict, employeurs: list | None = None) -> dict:
    """
    Envoie le texte a l API Claude pour classification.
    Retourne un dict avec les champs du document ou un dict d erreur.
    """
    api_key = config.get("api_key", "")
    if not api_key:
        return _resultat_inconnu("Cle API manquante")

    texte_tronque = texte[:4000] if len(texte) > 4000 else texte
    if not texte_tronque.strip():
        return _resultat_inconnu(
            "Texte vide -- PDF scanne sans Tesseract installe."
        )

    type_force = _type_prioritaire(texte_tronque)

    try:
        client = _get_client(api_key)
        modele = modele_claude(config)

        message = client.messages.create(
            model=modele,
            max_tokens=2048,
            system=PROMPT_SYSTEME,
            messages=[{"role": "user",
                       "content": f"Analyse ce document et reponds uniquement en JSON :\n\n{texte_tronque}"}],
            **_options_claude(modele),
        )

        resultat = _parser_reponse(_texte_reponse(message))

        if type_force and resultat["type"] != type_force:
            resultat["type"]  = type_force
            resultat["notes"] = f"[Force {type_force}] " + resultat.get("notes", "")

        # Priorite aux employeurs connus
        if employeurs:
            emp_connu = chercher_employeur_connu(texte, employeurs)
            if emp_connu:
                resultat["employeur"] = emp_connu

        return resultat

    except Exception as e:
        return _resultat_inconnu(f"Erreur API : {str(e)[:100]}")


def analyser_details_aem(texte: str, config: dict) -> dict:
    """
    Second passage pour les AEM : extrait heures travaillees et salaire brut.
    Retourne {"heures": "151", "salaire_brut": "2500.00"}
    Claude est toujours appele en priorite ; la regex locale sert de fallback.
    """
    api_key = config.get("api_key", "")
    if not texte.strip():
        return {"heures": "", "salaire_brut": ""}

    texte_tronque = texte[:4000] if len(texte) > 4000 else texte

    # Claude en priorite
    if api_key:
        try:
            client = _get_client(api_key)
            modele = modele_claude(config)

            message = client.messages.create(
                model=modele,
                max_tokens=1024,
                system=PROMPT_DETAILS_AEM,
                messages=[{"role": "user",
                           "content": f"Extrais les heures et le salaire brut de ce document AEM :\n\n{texte_tronque}"}],
                **_options_claude(modele),
            )

            contenu = _texte_reponse(message)
            match   = re.search(r'\{.*\}', contenu, re.DOTALL)
            if match:
                data         = json.loads(match.group(0))
                heures       = _nettoyer_nombre(data.get("heures", ""))
                salaire_brut = _nettoyer_nombre(data.get("salaire_brut", ""))
                if heures or salaire_brut:
                    return {"heures": heures, "salaire_brut": salaire_brut}
        except Exception:
            pass

    # Fallback regex locale (moins fiable, uniquement si Claude echoue)
    return _detecter_details_local(texte_tronque)


def _detecter_details_local(texte: str) -> dict:
    """Tentative d extraction rapide par regex sans appel API."""
    heures       = ""
    salaire_brut = ""

    # Patterns heures : "151 h", "151h", "151,50 heures", etc.
    m = re.search(
        r'(?:nb\s*)?(?:nombre\s+d.?heures?|total\s+heures?|heures?\s+travail\w*)'
        r'[\s:]*(\d+(?:[.,]\d+)?)',
        texte, re.IGNORECASE
    )
    if not m:
        m = re.search(r'(\d+(?:[.,]\d+)?)\s*h(?:eures?)?\b', texte, re.IGNORECASE)
    if m:
        heures = _nettoyer_nombre(m.group(1))

    # Patterns salaire brut
    m = re.search(
        r'(?:salaire\s+brut|remuneration\s+brute?|total\s+brut|brut\s+total)'
        r'[\s:]*(\d[\d\s.,]+)',
        texte, re.IGNORECASE
    )
    if m:
        salaire_brut = _nettoyer_nombre(m.group(1))

    return {"heures": heures, "salaire_brut": salaire_brut}


def _nettoyer_nombre(val: str) -> str:
    """Normalise un nombre : supprime espaces, remplace virgule par point."""
    if not val:
        return ""
    val = str(val).strip().replace(" ", "").replace(",", ".")
    # Garder uniquement chiffres et point
    val = re.sub(r"[^\d.]", "", val)
    # Supprimer les points en double
    parts = val.split(".")
    if len(parts) > 2:
        val = parts[0] + "." + "".join(parts[1:])
    return val.strip(".") or ""


def _parser_reponse(contenu: str) -> dict:
    match = re.search(r'\{.*\}', contenu, re.DOTALL)
    if not match:
        return _resultat_inconnu("Reponse non-JSON de Claude")

    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return _resultat_inconnu("JSON invalide")

    from config import TYPES_DOCUMENTS
    type_doc = data.get("type", "INCONNU").upper()
    if type_doc not in TYPES_DOCUMENTS:
        type_doc = "INCONNU"

    annee      = _valider_annee(data.get("annee", ""))
    mois       = _valider_mois(data.get("mois", ""))
    date_debut = _valider_jour(data.get("date_debut", ""))
    date_fin   = _valider_jour(data.get("date_fin", date_debut))
    employeur  = _nettoyer_nom_employeur(data.get("employeur", ""))
    confiance  = _valider_confiance(data.get("confiance", 0.5))
    notes      = str(data.get("notes", ""))[:200]

    # Contrat chevauchant deux mois (ex: AEM du 22/06 au 20/07) : annee/mois
    # restent le mois de classement (celui de date_fin) ; annee_debut/mois_debut
    # ne sont renseignés que s'ils diffèrent réellement, pour reconstruire la
    # vraie date de début complète dans le nom de fichier.
    annee_debut = _valider_annee(data.get("annee_debut", "")) or annee
    mois_debut  = _valider_mois(data.get("mois_debut", "")) or mois
    if annee_debut == annee and mois_debut == mois:
        annee_debut = mois_debut = ""

    return {
        "type": type_doc, "annee": annee, "mois": mois,
        "date_debut": date_debut, "date_fin": date_fin,
        "annee_debut": annee_debut, "mois_debut": mois_debut,
        "employeur": employeur, "confiance": confiance,
        "notes": notes, "erreur": None,
        "heures": "", "salaire_brut": "",
    }


def _resultat_inconnu(raison: str) -> dict:
    return {
        "type": "INCONNU", "annee": "", "mois": "", "date_debut": "", "date_fin": "",
        "annee_debut": "", "mois_debut": "",
        "employeur": "", "confiance": 0.0, "notes": "", "erreur": raison,
        "heures": "", "salaire_brut": "",
    }


def _valider_annee(val) -> str:
    val = str(val).strip()
    return val if re.fullmatch(r'20\d{2}', val) else ""

def _valider_mois(val) -> str:
    val = str(val).strip().zfill(2)
    return val if re.fullmatch(r'0[1-9]|1[0-2]', val) else ""

def _valider_jour(val) -> str:
    val = str(val).strip().zfill(2)
    return val if re.fullmatch(r'0[1-9]|[12]\d|3[01]', val) else ""

def _valider_confiance(val) -> float:
    try:
        return max(0.0, min(1.0, float(val)))
    except (TypeError, ValueError):
        return 0.5

def _nettoyer_nom_employeur(nom: str) -> str:
    import unicodedata
    if not nom:
        return ""
    nom = unicodedata.normalize("NFD", str(nom))
    nom = "".join(c for c in nom if unicodedata.category(c) != "Mn")
    nom = re.sub(r'[\\/:*?"<>|]', '', nom)
    nom = re.sub(r"['\`]", '', nom)
    nom = re.sub(r'\s+', ' ', nom).strip()
    return nom[:40]


# ---------------------------------------------------------------------------
# Adaptateurs IA externes
# ---------------------------------------------------------------------------

def _appel_http(url: str, headers: dict, body: dict) -> str:
    """Appel HTTP POST generique, retourne le texte brut de la reponse."""
    data = json.dumps(body).encode("utf-8")
    req  = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def _get_json(url: str, headers: dict | None = None) -> dict:
    req = urllib.request.Request(url, headers=headers or {}, method="GET")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


# Non-chat OpenAI models returned by /v1/models
_OPENAI_EXCLUS = ("embedding", "tts", "whisper", "dall-e", "audio", "realtime",
                  "image", "moderation", "transcribe", "search", "instruct", "codex")


def _modeles_claude(api_key: str) -> list[str]:
    # API returns newest first: keep that order
    return [m.id for m in _get_client(api_key).models.list(limit=100)]


def _modeles_openai(api_key: str) -> list[str]:
    data = _get_json("https://api.openai.com/v1/models",
                     {"Authorization": f"Bearer {api_key}"})
    ids = [m["id"] for m in data.get("data", [])]
    garder = [i for i in ids
              if i.startswith(("gpt-", "o1", "o3", "o4", "o5"))
              and not any(x in i for x in _OPENAI_EXCLUS)]
    return sorted(garder, reverse=True)


def _modeles_gemini(api_key: str) -> list[str]:
    data = _get_json(
        f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}&pageSize=1000")
    ids = [m["name"].removeprefix("models/") for m in data.get("models", [])
           if "generateContent" in m.get("supportedGenerationMethods", [])]
    return sorted(ids, reverse=True)


def _modeles_mistral(api_key: str) -> list[str]:
    data = _get_json("https://api.mistral.ai/v1/models",
                     {"Authorization": f"Bearer {api_key}"})
    ids = {m["id"] for m in data.get("data", [])
           if m.get("capabilities", {}).get("completion_chat")}
    return sorted(ids)


_LISTEURS = {
    "claude":  _modeles_claude,
    "openai":  _modeles_openai,
    "gemini":  _modeles_gemini,
    "mistral": _modeles_mistral,
}


def expliquer_erreur_ia(nom_fournisseur: str, exc: Exception) -> str:
    """Message en francais clair pour une erreur d'appel a un fournisseur IA."""
    code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    texte = str(exc)
    if code in (401, 403) or "api key" in texte.lower() or "api_key" in texte.lower():
        return (f"Cle API refusee par {nom_fournisseur}.\n"
                "Verifie-la ou cree-en une nouvelle avec le lien "
                "« 🔑 Obtenir / recreer une cle API ».")
    if isinstance(exc, urllib.error.URLError) and not isinstance(exc, urllib.error.HTTPError):
        return f"Impossible de joindre {nom_fournisseur}. Verifie ta connexion internet."
    return f"{nom_fournisseur} :\n{texte[:200]}"


def lister_modeles(provider_id: str, api_key: str) -> list[str]:
    """
    Modeles disponibles pour cette cle, interroges en direct chez le fournisseur.
    Leve une exception (message lisible) en cas d'echec.
    """
    if provider_id == "local":
        return modeles_locaux()
    listeur = _LISTEURS.get(provider_id)
    if listeur is None:
        raise ValueError("Fournisseur inconnu")
    if not api_key.strip():
        raise ValueError("Cle API manquante")
    try:
        return listeur(api_key.strip())
    except AttributeError as e:
        # Old anthropic SDK without the Models API
        raise RuntimeError("Paquet 'anthropic' trop ancien : pip install -U anthropic") from e


def _analyser_openai(texte: str, api_key: str, modele: str = "gpt-4o-mini") -> dict:
    """Appel OpenAI Chat Completions."""
    try:
        headers = {
            "Content-Type":  "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        body = {
            "model": modele,
            "max_tokens": 512,
            "messages": [
                {"role": "system",  "content": PROMPT_SYSTEME},
                {"role": "user",    "content": f"Analyse ce document et reponds uniquement en JSON :\n\n{texte[:4000]}"},
            ],
        }
        raw  = _appel_http("https://api.openai.com/v1/chat/completions", headers, body)
        data = json.loads(raw)
        contenu = data["choices"][0]["message"]["content"].strip()
        return _parser_reponse(contenu)
    except Exception as e:
        return _resultat_inconnu(f"OpenAI : {str(e)[:80]}")


def _analyser_gemini(texte: str, api_key: str, modele: str = "gemini-1.5-flash") -> dict:
    """Appel Google Gemini generateContent."""
    try:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{modele}:generateContent?key={api_key}"
        )
        headers = {"Content-Type": "application/json"}
        prompt  = f"{PROMPT_SYSTEME}\n\nAnalyse ce document et reponds uniquement en JSON :\n\n{texte[:4000]}"
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": 512},
        }
        raw     = _appel_http(url, headers, body)
        data    = json.loads(raw)
        contenu = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        return _parser_reponse(contenu)
    except Exception as e:
        return _resultat_inconnu(f"Gemini : {str(e)[:80]}")


def _analyser_mistral(texte: str, api_key: str, modele: str = "mistral-small-latest") -> dict:
    """Appel Mistral Chat Completions."""
    try:
        headers = {
            "Content-Type":  "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        body = {
            "model": modele,
            "max_tokens": 512,
            "messages": [
                {"role": "system",  "content": PROMPT_SYSTEME},
                {"role": "user",    "content": f"Analyse ce document et reponds uniquement en JSON :\n\n{texte[:4000]}"},
            ],
        }
        raw  = _appel_http("https://api.mistral.ai/v1/chat/completions", headers, body)
        data = json.loads(raw)
        contenu = data["choices"][0]["message"]["content"].strip()
        return _parser_reponse(contenu)
    except Exception as e:
        return _resultat_inconnu(f"Mistral : {str(e)[:80]}")


# ---------------------------------------------------------------------------
# IA locale (Ollama) : rien ne quitte l ordinateur
# ---------------------------------------------------------------------------

URL_OLLAMA_DEFAUT = "http://localhost:11434"
_NB_EMPLOYEURS_PROMPT = 300


def _ollama_url(config: dict | None) -> str:
    pcfg = (config or {}).get("ia_providers", {}).get("local", {})
    return (pcfg.get("url") or URL_OLLAMA_DEFAUT).rstrip("/")


def _ollama_modele(config: dict | None) -> str:
    pcfg = (config or {}).get("ia_providers", {}).get("local", {})
    return (pcfg.get("modele") or MODELE_LOCAL_DEFAUT).strip()


def _ollama_requete(url: str, body: dict | None = None, timeout: int = 300) -> dict:
    """Direct call to the local server (system proxies are bypassed on purpose)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    if body is None:
        req = urllib.request.Request(url, method="GET")
    else:
        req = urllib.request.Request(
            url, data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def local_actif(config: dict) -> bool:
    return bool(config.get("ia_providers", {}).get("local", {}).get("enabled"))


def modeles_locaux(config: dict | None = None) -> list[str]:
    """Models already downloaded in Ollama. Raises if the server is unreachable."""
    data = _ollama_requete(_ollama_url(config) + "/api/tags", timeout=10)
    return [m["name"] for m in data.get("models", [])]


def _prompt_local(employeurs: list | None) -> str:
    if not employeurs:
        return PROMPT_SYSTEME
    liste = "\n".join(f"- {e}" for e in employeurs[:_NB_EMPLOYEURS_PROMPT])
    return (
        PROMPT_SYSTEME
        + "\n\nLISTE D EMPLOYEURS CONNUS. Si l employeur du document correspond a "
          "l un d eux, recopie EXACTEMENT son nom de cette liste :\n" + liste
    )


def _chat_local(config: dict, systeme: str, consigne: str,
                image_png: bytes | None, max_tokens: int) -> str:
    message = {"role": "user", "content": consigne}
    if image_png:
        message["images"] = [base64.b64encode(image_png).decode("ascii")]
    body = {
        "model": _ollama_modele(config),
        "stream": False,
        "format": "json",
        "messages": [{"role": "system", "content": systeme}, message],
        "options": {"temperature": 0, "num_predict": max_tokens},
    }
    data = _ollama_requete(_ollama_url(config) + "/api/chat", body)
    return data["message"]["content"].strip()


def _analyser_local(texte: str, config: dict, employeurs: list | None = None,
                    image_png: bytes | None = None) -> dict:
    """Classification with the local model. Reads the page image when given."""
    try:
        consigne = "Analyse ce document et reponds uniquement en JSON."
        if not image_png:
            consigne += "\n\n" + texte[:4000]
        contenu = _chat_local(config, _prompt_local(employeurs), consigne, image_png, 512)
        resultat = _parser_reponse(contenu)
        type_force = _type_prioritaire(texte)
        if type_force and resultat["type"] != type_force:
            resultat["type"] = type_force
        resultat["notes"] = "[IA locale] " + resultat.get("notes", "")
        return resultat
    except Exception as e:
        return _resultat_inconnu(f"IA locale : {expliquer_erreur_local(e)}")


def analyser_details_aem_local(config: dict, image_png: bytes | None,
                               texte: str = "") -> dict:
    """Hours and gross salary read by the local model (image first)."""
    vide = {"heures": "", "salaire_brut": ""}
    if not image_png and not texte.strip():
        return vide
    try:
        consigne = "Extrais les heures et le salaire brut de ce document AEM."
        if not image_png:
            consigne += "\n\n" + texte[:4000]
        contenu = _chat_local(config, PROMPT_DETAILS_AEM, consigne, image_png, 128)
        match = re.search(r'\{.*\}', contenu, re.DOTALL)
        if not match:
            return vide
        data = json.loads(match.group(0))
        return {"heures": _nettoyer_nombre(data.get("heures", "")),
                "salaire_brut": _nettoyer_nombre(data.get("salaire_brut", ""))}
    except Exception:
        return vide


def expliquer_erreur_local(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError) and exc.code == 404:
        return ("modele introuvable. Telecharge-le avec le bouton "
                "« Telecharger le modele » de Boost IA.")
    if isinstance(exc, (urllib.error.URLError, ConnectionError, TimeoutError)):
        return ("Ollama ne repond pas. Lance l'application Ollama "
                "(icone pres de l'horloge) puis reessaie.")
    return str(exc)[:150]


def demarrer_ollama(config: dict | None = None, attente: int = 20) -> bool:
    """Best effort: start the Ollama server when it is installed but not running."""
    try:
        modeles_locaux(config)
        return True
    except Exception:
        pass
    import os
    import subprocess
    import time
    exe = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
    if not os.path.exists(exe):
        return False
    subprocess.Popen([exe, "serve"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(attente):
        time.sleep(1)
        try:
            modeles_locaux(config)
            return True
        except Exception:
            continue
    return False


def telecharger_modele_local(config: dict | None = None, rappel=None) -> None:
    """
    Pulls the model through the local Ollama server (resumable).
    rappel(statut: str, ratio: float | None) is called as lines arrive.
    """
    demarrer_ollama(config)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    body = {"model": _ollama_modele(config), "stream": True}
    req = urllib.request.Request(
        _ollama_url(config) + "/api/pull", data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with opener.open(req, timeout=120) as resp:
        for ligne in resp:
            if not ligne.strip():
                continue
            data = json.loads(ligne.decode("utf-8"))
            if data.get("error"):
                raise RuntimeError(data["error"])
            total, fait = data.get("total"), data.get("completed")
            ratio = (fait / total) if total and fait is not None else None
            if rappel:
                rappel(data.get("status", ""), ratio)


def tester_connexion_local(config: dict | None = None) -> tuple[bool, str]:
    try:
        modeles = modeles_locaux(config)
    except Exception as e:
        return False, expliquer_erreur_local(e)
    voulu = _ollama_modele(config)
    if voulu not in modeles and f"{voulu}:latest" not in modeles:
        return False, (f"Ollama repond, mais le modele « {voulu} » n'est pas telecharge.\n"
                       f"Dans un terminal : ollama pull {voulu}")
    return True, "Connexion reussie"


# ---------------------------------------------------------------------------
# Controles de coherence d une AEM (aide a la verification humaine)
# ---------------------------------------------------------------------------

def _nombre(val) -> float | None:
    try:
        return float(str(val).strip().replace(",", "."))
    except ValueError:
        return None


def alertes_aem(analyse: dict, seuil_confiance: float = 0.7) -> dict[str, str]:
    """
    Fields of an AEM that deserve a closer look: {field: message}.
    Heuristics only (they help the human check, they never validate anything).
    """
    alertes: dict[str, str] = dict(analyse.get("alertes") or {})

    heures = _nombre(analyse.get("heures", ""))
    brut = _nombre(analyse.get("salaire_brut", ""))
    if heures is None:
        alertes.setdefault("heures", "Heures introuvables : lis-les sur l'image.")
    elif heures <= 0 or heures > 744:
        alertes.setdefault("heures", "Heures impossibles pour un mois.")
    elif heures <= 4:
        alertes.setdefault("heures", "Nombre d'heures tres bas.")
    if brut is None:
        alertes.setdefault("salaire_brut", "Salaire brut introuvable : lis-le sur l'image.")
    elif brut <= 0:
        alertes.setdefault("salaire_brut", "Salaire brut nul ou negatif.")
    if heures and brut and heures > 0 and brut > 0:
        from are import SMIC_HORAIRE
        if brut / heures < SMIC_HORAIRE:
            alertes.setdefault(
                "salaire_brut",
                f"Moins de {SMIC_HORAIRE:.2f} EUR brut par heure (SMIC horaire) : "
                "heures ou montant mal lus ?")

    debut = _nombre(analyse.get("date_debut", ""))
    fin = _nombre(analyse.get("date_fin", ""))
    if debut is None:
        alertes.setdefault("date_debut", "Date de debut introuvable.")
    elif not analyse.get("annee_debut") and fin is not None and fin < debut:
        alertes.setdefault("date_debut", "Debut apres la fin dans le meme mois ?")

    employeur = str(analyse.get("employeur", "")).strip()
    if not employeur or employeur.upper() == "INCONNU":
        alertes.setdefault("employeur", "Employeur non identifie.")

    try:
        if float(analyse.get("confiance", 1)) < seuil_confiance:
            alertes.setdefault("confiance", "L'IA se dit peu sure de cette page.")
    except (TypeError, ValueError):
        pass
    return alertes


def tester_connexion_ia(provider_id: str, api_key: str, config: dict | None = None) -> tuple[bool, str]:
    """
    Teste la connexion a un fournisseur IA avec un texte minimal.
    Retourne (succes, message).
    """
    texte_test = "Bulletin de paie Mars 2024 Productions XYZ net a payer 1500 EUR"
    try:
        if provider_id == "claude":
            modele = modele_claude(config)
            client = _get_client(api_key)
            client.messages.create(
                model=modele, max_tokens=64,
                messages=[{"role": "user", "content": "ping"}],
                **_options_claude(modele),
            )
        elif provider_id == "openai":
            _analyser_openai(texte_test, api_key)
        elif provider_id == "gemini":
            _analyser_gemini(texte_test, api_key)
        elif provider_id == "mistral":
            _analyser_mistral(texte_test, api_key)
        elif provider_id == "local":
            return tester_connexion_local(config)
        else:
            return False, "Fournisseur inconnu"
        return True, "Connexion reussie"
    except Exception as e:
        return False, str(e)[:120]


# ---------------------------------------------------------------------------
# Analyse multi-IA avec consensus
# ---------------------------------------------------------------------------

def analyser_document_multi(texte: str, config: dict, employeurs: list | None = None,
                            image_png: bytes | None = None) -> dict:
    """
    Analyse le document avec toutes les IA activees.
    Si une seule IA est activee : retourne son resultat directement.
    Si plusieurs : vote majoritaire sur le type, meilleure confiance pour les champs.
    """
    providers = config.get("ia_providers", {})
    actifs = [pid for pid, cfg in providers.items()
              if cfg.get("enabled") and (cfg.get("api_key") or pid == "local")]

    if not actifs:
        return _resultat_inconnu("Aucune IA activee avec une cle API.")

    # Si Claude seul (cas par defaut) : chemin rapide
    if actifs == ["claude"]:
        return analyser_document(texte, config, employeurs)

    resultats = {}
    erreurs = []
    for pid in actifs:
        cle = providers[pid].get("api_key", "")
        modele = providers[pid].get("modele", "")
        if pid == "claude":
            r = analyser_document(texte, config, employeurs)
        elif pid == "openai":
            r = _analyser_openai(texte, cle, modele or "gpt-4o-mini")
        elif pid == "gemini":
            r = _analyser_gemini(texte, cle, modele or "gemini-1.5-flash")
        elif pid == "mistral":
            r = _analyser_mistral(texte, cle, modele or "mistral-small-latest")
        elif pid == "local":
            r = _analyser_local(texte, config, employeurs, image_png)
        else:
            continue
        if not r.get("erreur"):
            # Apply known employers on every individual result
            if employeurs and pid != "claude":
                emp = chercher_employeur_connu(texte, employeurs)
                if emp:
                    r = dict(r)
                    r["employeur"] = emp
            resultats[pid] = r
        else:
            erreurs.append(r["erreur"])

    if not resultats:
        if len(erreurs) == 1:
            return _resultat_inconnu(erreurs[0])
        return _resultat_inconnu("Toutes les IA ont echoue.")

    if len(resultats) == 1:
        return next(iter(resultats.values()))

    # Vote majoritaire sur le type
    from collections import Counter
    votes_type = Counter(r["type"] for r in resultats.values())
    type_gagnant, nb_votes = votes_type.most_common(1)[0]
    nb_total = len(resultats)

    # Resultat de base : prendre celui avec la meilleure confiance
    meilleur = max(resultats.values(), key=lambda r: r.get("confiance", 0))
    meilleur = dict(meilleur)
    meilleur["type"] = type_gagnant

    # Confiance ajustee selon le consensus
    ratio_accord = nb_votes / nb_total
    confiance_base = meilleur.get("confiance", 0.5)
    meilleur["confiance"] = round(confiance_base * ratio_accord, 2)

    # Note de consensus
    detail = ", ".join(f"{pid}={r['type']}" for pid, r in resultats.items())
    meilleur["notes"] = f"[Consensus {nb_votes}/{nb_total}] {detail}"

    # Recherche employeur connu
    if employeurs:
        emp = chercher_employeur_connu(texte, employeurs)
        if emp:
            meilleur["employeur"] = emp

    return meilleur
