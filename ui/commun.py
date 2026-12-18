# -*- coding: utf-8 -*-
"""Shared UI helpers: Treeview sorting, PDF preview, filename parsers, ARE periods, forecast dedup."""
import io
import os
import re
import tkinter as tk
from tkinter import ttk, scrolledtext
from pathlib import Path

from PIL import Image, ImageTk

import theme as TH

COULEURS_CONFIANCE = {
    "haute":   TH.CONF_HIGH,
    "moyenne": TH.CONF_MED,
    "basse":   TH.CONF_LOW,
}
COULEUR_OK  = TH.ROW_OK
COULEUR_ERR = TH.ROW_ERR


# ---------------------------------------------------------------------------
# Utilitaire tri Treeview générique
# ---------------------------------------------------------------------------
def _trier_colonne(tree: ttk.Treeview, col: str, etat: dict):
    """
    Trie un Treeview par la colonne col en basculant asc/desc.
    etat = dict mutable partagé par tous les en-têtes du même tableau :
           {"col": str|None, "asc": bool, "originals": dict}
    Les lignes de séparateur (valeur vide sur toutes les colonnes) sont
    ignorées du tri et laissées en place.
    """
    if etat.get("col") == col:
        etat["asc"] = not etat["asc"]
    else:
        etat["col"] = col
        etat["asc"] = True

    def _num(v: str) -> tuple:
        v = v.strip().rstrip("hH").rstrip("€").replace("EUR", "").replace(",", ".").strip()
        try:
            return (0, float(v))
        except (ValueError, TypeError):
            return (1, v.lower())

    items = [(tree.set(k, col), k) for k in tree.get_children("")]
    items.sort(key=lambda x: _num(x[0]), reverse=not etat["asc"])
    for i, (_, k) in enumerate(items):
        tree.move(k, "", i)

    # Flèche visuelle sur l'en-tête actif, texte original sur les autres
    originals = etat.setdefault("originals", {})
    for c in tree["columns"]:
        orig = originals.get(c)
        if orig is None:
            orig = tree.heading(c)["text"].rstrip(" ▲▼")
            originals[c] = orig
        arrow = (" ▲" if etat["asc"] else " ▼") if c == col else ""
        tree.heading(c, text=orig + arrow)


def _installer_tri(tree: ttk.Treeview, colonnes: list[str]) -> dict:
    """
    Branche le tri sur les en-têtes listés.
    Retourne le dict d'état (à conserver dans l'instance).
    """
    etat: dict = {"col": None, "asc": True, "originals": {}}
    for c in colonnes:
        orig = tree.heading(c)["text"]
        etat["originals"][c] = orig
        tree.heading(c, command=lambda col=c: _trier_colonne(tree, col, etat))
    return etat


# ---------------------------------------------------------------------------
# Apercu pleine page — rendu haute resolution via PyMuPDF
# ---------------------------------------------------------------------------
class FenetreApercu(tk.Toplevel):
    DPI_BASE  = 150
    DPI_MAX   = 300
    ZOOM_STEP = 0.20

    def __init__(self, parent, chemin_source: str, numero_page: int, titre: str = "Apercu"):
        super().__init__(parent)
        self.title(titre)
        self.geometry("760x960")
        self.minsize(400, 500)
        self.resizable(True, True)

        self._chemin   = chemin_source
        self._page_num = numero_page
        self._zoom     = 1.0
        self._photo    = None
        self._img_base = None

        self._construire()
        self._rendre_page()
        self.focus_set()

    def _construire(self):
        bar = tk.Frame(self, pady=3, relief=tk.RAISED, bd=1)
        bar.pack(fill=tk.X)

        tk.Button(bar, text="  +  ", command=self._zoom_in,
                  font=("", 12, "bold"), width=3).pack(side=tk.LEFT, padx=2, pady=2)
        tk.Button(bar, text="  -  ", command=self._zoom_out,
                  font=("", 12, "bold"), width=3).pack(side=tk.LEFT, padx=2)
        tk.Button(bar, text="Ajuster", command=self._zoom_fit).pack(side=tk.LEFT, padx=6)
        tk.Button(bar, text="100%",    command=self._zoom_reset).pack(side=tk.LEFT, padx=2)

        self.lbl_zoom = tk.Label(bar, text="100%", width=6, font=("", 9))
        self.lbl_zoom.pack(side=tk.LEFT, padx=8)

        frame = tk.Frame(self)
        frame.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(frame, bg="#555555", cursor="crosshair")
        sv = tk.Scrollbar(frame, orient=tk.VERTICAL,   command=self.canvas.yview)
        sh = tk.Scrollbar(frame, orient=tk.HORIZONTAL, command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=sv.set, xscrollcommand=sh.set)

        sv.pack(side=tk.RIGHT,  fill=tk.Y)
        sh.pack(side=tk.BOTTOM, fill=tk.X)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind("<Button-4>",   self._on_mousewheel)
        self.canvas.bind("<Button-5>",   self._on_mousewheel)
        self.canvas.bind("<Configure>",  lambda e: self._afficher())

    def _rendre_page(self):
        try:
            import fitz
            doc  = fitz.open(self._chemin)
            page = doc[self._page_num]
            mat  = fitz.Matrix(self.DPI_BASE / 72, self.DPI_BASE / 72)
            pix  = page.get_pixmap(matrix=mat, alpha=False)
            data = pix.tobytes("png")
            doc.close()
            self._img_base = Image.open(io.BytesIO(data))
            self._zoom_fit()
        except Exception as e:
            self.canvas.create_text(10, 10, anchor="nw",
                                    text=f"Erreur rendu : {e}", fill="red")

    def _afficher(self):
        if self._img_base is None:
            return
        w = int(self._img_base.width  * self._zoom)
        h = int(self._img_base.height * self._zoom)
        img = self._img_base.resize((w, h), Image.LANCZOS)
        self._photo = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo)
        self.canvas.configure(scrollregion=(0, 0, w, h))
        self.lbl_zoom.config(text=f"{int(self._zoom * 100)}%")

    def _zoom_fit(self):
        if self._img_base is None:
            return
        self.update_idletasks()
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        if cw < 10 or ch < 10:
            cw, ch = 700, 880
        zx = cw / self._img_base.width
        zy = ch / self._img_base.height
        self._zoom = min(zx, zy) * 0.97
        self._afficher()

    def _zoom_in(self):
        self._zoom = min(self._zoom + self.ZOOM_STEP, 6.0)
        self._afficher()

    def _zoom_out(self):
        self._zoom = max(self._zoom - self.ZOOM_STEP, 0.15)
        self._afficher()

    def _zoom_reset(self):
        self._zoom = 1.0
        self._afficher()

    def _on_mousewheel(self, event):
        if event.num == 4 or event.delta > 0:
            self._zoom_in()
        else:
            self._zoom_out()


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Suivi intermittent — parseurs et calculs
# ---------------------------------------------------------------------------
_RE_TOUT_DOC = re.compile(
    r'^\[([A-Z]+)\]\s+'
    r'(\d{4}-\d{2}-\d{2})(?:_(\d{2}|\d{4}-\d{2}-\d{2}))?'   # date_debut + optional _fin (jour, ou date complete si chevauche 2 mois)
    r'\s+(.*?)'                              # employeur
    r'(?:\s+(\d+(?:\.\d+)?)h)?'             # heures (optionnel)
    r'(?:\s+(\d+(?:\.\d+)?)EUR)?'           # salaire (optionnel)
    r'\.pdf$',
    re.IGNORECASE
)


def _parser_nom_doc(nom: str) -> dict | None:
    """Parse un nom de fichier IntermitDoc de n'importe quel type."""
    m = _RE_TOUT_DOC.match(nom)
    if not m:
        return None
    type_doc   = m.group(1).upper()
    date_debut = m.group(2)
    fin_brut   = m.group(3)
    employeur  = m.group(4).strip()
    heures     = m.group(5) or ""
    salaire    = m.group(6) or ""
    if fin_brut and len(fin_brut) == 10:
        # Contrat chevauchant deux mois (ex: AEM) : date complete deja fournie
        date_fin = fin_brut
    else:
        date_fin = f"{date_debut[:7]}-{fin_brut.zfill(2)}" if fin_brut else date_debut
    # annee/mois = mois de classement = celui de date_fin (coincide toujours
    # avec le dossier physique, meme si date_debut est dans le mois d'avant)
    return {
        "nom":        nom,
        "type":       type_doc,
        "annee":      date_fin[:4],
        "mois":       date_fin[5:7],
        "date_debut": date_debut,
        "date_fin":   date_fin,
        "employeur":  employeur,
        "heures":     heures,
        "salaire":    salaire,
    }


# Cache of the last full scan, shared by every tab. Adding, removing or renaming
# a file updates its parent folder's mtime, so checking the mtime of each known
# folder (a few hundred stats) is enough to detect any change, including changes
# made outside the app, without listing every PDF again.
_cache_scan: dict = {"base": None, "dossiers": {}, "docs": []}


def _parcourir_dossier(base: Path) -> tuple[dict, list]:
    """Walk base; return ({folder: mtime_ns}, [pdf paths])."""
    dossiers, pdfs = {}, []
    a_voir = [base]
    while a_voir:
        dossier = a_voir.pop()
        try:
            # Stat before listing so a change made during the walk is seen next time
            dossiers[str(dossier)] = dossier.stat().st_mtime_ns
            entrees = list(os.scandir(dossier))
        except OSError:
            continue
        for e in entrees:
            try:
                if e.is_dir():
                    a_voir.append(Path(e.path))
                elif e.name.lower().endswith(".pdf"):
                    pdfs.append(Path(e.path))
            except OSError:
                continue
    return dossiers, pdfs


def _cache_scan_valide(base: Path) -> bool:
    if _cache_scan["base"] != str(base) or not _cache_scan["dossiers"]:
        return False
    for chemin, mtime in _cache_scan["dossiers"].items():
        try:
            if os.stat(chemin).st_mtime_ns != mtime:
                return False
        except OSError:
            return False
    return True


def _scanner_tous_docs(dossier_base: str) -> list:
    """Scanne récursivement le dossier et retourne tous les docs classifiés."""
    base = Path(dossier_base)
    if not base.is_dir():
        return []
    if not _cache_scan_valide(base):
        dossiers, pdfs = _parcourir_dossier(base)
        vus = {}
        for f in sorted(pdfs):
            if f.name in vus:
                continue
            info = _parser_nom_doc(f.name)
            if info:
                info["chemin"] = str(f)
                vus[f.name] = info
        docs = sorted(vus.values(), key=lambda x: x["date_debut"])
        _cache_scan.update(base=str(base), dossiers=dossiers, docs=docs)
    # Copies: tabs may annotate the dicts they receive
    return [dict(d) for d in _cache_scan["docs"]]


# Au-delà de ce montant brut (réel + prévisionnel) sur la période, l'utilisateur
# considère que déclarer en intermittent n'est plus rentable pour lui.
SEUIL_SALAIRE_RENTABLE = 14400


# ---------------------------------------------------------------------------
# Déduplication prévisionnels vs AEM classifiés
# ---------------------------------------------------------------------------
# Guard to prevent _deduplication_previsionnels from running twice per cycle
# (OngletSuivi and OngletRecap can both trigger it on the same refresh).
_dedup_en_cours = False

def _employeurs_correspondent(a: str, b: str) -> bool:
    """
    Compare deux noms d'employeur (déjà normalisés en minuscules) en
    tolérant la troncature héritée d'un ancien bug de métadonnées PDF
    (ex: "muzik" au lieu de "muzik event") — préfixe dans un sens ou
    l'autre, en plus de l'égalité stricte.
    """
    if not a or not b:
        return False
    return a == b or a.startswith(b) or b.startswith(a)


def _deduplication_previsionnels(docs_reels: list) -> dict:
    """
    Compare les prévisionnels avec les AEM réels.

    Niveau 1 (match fort) : annee + mois + employeur + date_debut identiques
      → supprimé automatiquement de previsionnels.json
    Niveau 2 (chevauchement) : meme annee + mois + employeur, dates qui se
      chevauchent mais date_debut différente (ex: un AEM multi-jours couvrant
      plusieurs prévisionnels saisis un par un) → supprimé automatiquement
      aussi, mais listé séparément dans le rapport pour rester traçable

    Retourne un dict :
      {
        "supprimes":      [prev, ...],   # supprimés — match exact
        "conflits":       [(prev, reel), ...],  # supprimés — chevauchement
        "en_attente":     [prev, ...],   # prévisionnels non touchés
      }
    """
    from previsionnel import (charger_previsionnels, supprimer_previsionnel,
                              _periodes_se_chevauchent)

    prevs = charger_previsionnels()
    aems  = [d for d in docs_reels if d.get("type") == "AEM"]

    supprimes = []
    conflits  = []
    restes    = []

    for prev in prevs:
        pa = prev.get("annee", "")
        pm = prev.get("mois",  "")
        pe = (prev.get("employeur") or "").strip().lower()
        pd = prev.get("date_debut", "")
        # Le prévisionnel ne stocke que le jour ("22") ; les docs réels ont la
        # date ISO complète ("2026-06-22") — reconstruire pour comparer juste.
        pd_full = f"{pa}-{pm}-{pd}" if pd and len(pd) == 2 else pd

        match_fort = False
        for reel in aems:
            ra = reel.get("annee", "")
            rm = reel.get("mois",  "")
            re_emp = (reel.get("employeur") or "").strip().lower()
            rd = reel.get("date_debut", "")

            if pa == ra and pm == rm and _employeurs_correspondent(pe, re_emp) and pd_full == rd:
                match_fort = True
                break

        if match_fort:
            supprimer_previsionnel(prev.get("id", ""))
            supprimes.append(prev)
            continue

        # Niveau 2 : chercher chevauchement
        conflit_trouve = None
        for reel in aems:
            ra = reel.get("annee", "")
            rm = reel.get("mois",  "")
            re_emp = (reel.get("employeur") or "").strip().lower()

            if pa != ra or pm != rm or not _employeurs_correspondent(pe, re_emp):
                continue

            # Construire des dicts avec des dates complètes pour la comparaison
            prev_c = {
                "date_debut": f"{pa}-{pm}-{pd}" if pd and len(pd) == 2 else prev.get("date_debut", ""),
                "date_fin":   f"{pa}-{pm}-{prev.get('date_fin', pd)}" if prev.get("date_fin") else f"{pa}-{pm}-{pd}",
            }
            reel_c = {
                "date_debut": reel.get("date_debut", ""),
                "date_fin":   reel.get("date_fin", reel.get("date_debut", "")),
            }
            if _periodes_se_chevauchent(prev_c, reel_c):
                conflit_trouve = reel
                break

        if conflit_trouve:
            supprimer_previsionnel(prev.get("id", ""))
            conflits.append((prev, conflit_trouve))
        else:
            restes.append(prev)

    return {"supprimes": supprimes, "conflits": conflits, "en_attente": restes}


def _prevs_mois_courant_et_precedent(en_attente: list) -> list:
    """Filtre les prévisionnels du mois courant et du mois précédent."""
    from datetime import date
    today = date.today()
    # Mois courant
    ac, mc = str(today.year), f"{today.month:02d}"
    # Mois précédent
    if today.month == 1:
        ap, mp = str(today.year - 1), "12"
    else:
        ap, mp = str(today.year), f"{today.month - 1:02d}"

    return [
        p for p in en_attente
        if (p.get("annee") == ac and p.get("mois") == mc)
        or (p.get("annee") == ap and p.get("mois") == mp)
    ]


class _DialogueRapportDedup(tk.Toplevel):
    """Rapport après déduplication prévisionnels vs AEM classifiés."""

    def __init__(self, parent, supprimes: list, conflits: list,
                 en_attente_visibles: list):
        super().__init__(parent)
        self.title("Rapport — Prévisionnels & Contrats classifiés")
        self.resizable(True, True)
        self.geometry("560x480")
        self.grab_set()
        self._construire(supprimes, conflits, en_attente_visibles)
        self.transient(parent)

    def _construire(self, supprimes, conflits, en_attente):
        txt = scrolledtext.ScrolledText(self, wrap=tk.WORD, font=("Consolas", 9),
                                        padx=8, pady=8)
        txt.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        MOIS_NOMS = {
            "01":"Janvier","02":"Février","03":"Mars","04":"Avril",
            "05":"Mai","06":"Juin","07":"Juillet","08":"Août",
            "09":"Septembre","10":"Octobre","11":"Novembre","12":"Décembre",
        }

        def _fmt(p):
            a = p.get("annee","?")
            m = MOIS_NOMS.get(p.get("mois",""),"?")
            e = p.get("employeur","?")
            d = p.get("date_debut","")
            h = p.get("heures","")
            return f"  • {a}/{m} — {e}{' le '+d if d else ''}{' — '+h+'h' if h else ''}"

        if supprimes:
            txt.insert(tk.END, f"✓ {len(supprimes)} prévisionnel(s) supprimé(s) automatiquement\n")
            txt.insert(tk.END, "  (contrat réel trouvé avec même employeur, même date)\n\n")
            for p in supprimes:
                txt.insert(tk.END, _fmt(p) + "\n")
            txt.insert(tk.END, "\n")
        else:
            txt.insert(tk.END, "✓ Aucun doublon exact détecté.\n\n")

        if conflits:
            txt.insert(tk.END, f"✓ {len(conflits)} prévisionnel(s) supprimé(s) par chevauchement\n")
            txt.insert(tk.END, "  (couverts par un contrat réel du même mois/employeur, "
                                "sans correspondance exacte — ex: AEM multi-jours)\n\n")
            for prev, reel in conflits:
                txt.insert(tk.END, f"  Prévisionnel :\n{_fmt(prev)}\n")
                txt.insert(tk.END, f"  Contrat réel  :\n{_fmt(reel)}\n\n")

        if en_attente:
            txt.insert(tk.END,
                       f"⏳ {len(en_attente)} prévisionnel(s) en attente "
                       f"(mois courant / mois précédent)\n\n")
            for p in en_attente:
                txt.insert(tk.END, _fmt(p) + "\n")
        elif not conflits and not supprimes:
            txt.insert(tk.END,
                       "Aucun prévisionnel en attente pour le mois courant "
                       "et le mois précédent.\n")

        txt.config(state=tk.DISABLED)

        tk.Button(self, text="Fermer", command=self.destroy,
                  width=12, pady=4).pack(pady=(0, 8))


def _calculer_periodes_anniversaire(docs: list, cfg: dict) -> list:
    """
    Retourne la liste de périodes [(label, date_debut, date_fin), ...]
    basées sur la date anniversaire configurée (JJ/MM) — les "périodes ARE".
    Si non configurée, retourne des périodes par année calendaire.
    Partagée par Bilan par période et Revenus pour rester cohérente.
    """
    from datetime import date, timedelta
    anniv_str = cfg.get("date_anniversaire", "").strip()

    if not anniv_str or "/" not in anniv_str:
        annees = sorted({d.get("annee", "") for d in docs if d.get("annee")}, reverse=True)
        periodes = []
        for a in annees:
            debut = date(int(a), 1, 1)
            fin   = date(int(a), 12, 31)
            periodes.append((a, debut, fin))
        return periodes

    try:
        jour, mois = int(anniv_str.split("/")[0]), int(anniv_str.split("/")[1])
    except (ValueError, IndexError):
        return []

    dates_doc = []
    for d in docs:
        for cle in ("date_debut", "date_fin"):
            v = d.get(cle, "")
            if v and len(v) >= 10:
                try:
                    dates_doc.append(date.fromisoformat(v[:10]))
                except ValueError:
                    pass
    if not dates_doc:
        return []

    date_min = min(dates_doc)
    today    = date.today()

    anniv_annee = date_min.year
    try:
        anniv_test = date(anniv_annee, mois, jour)
    except ValueError:
        anniv_test = date(anniv_annee, mois, 28)
    if anniv_test > date_min:
        anniv_annee -= 1

    periodes = []
    while True:
        try:
            anniv_debut = date(anniv_annee, mois, jour)
            anniv_fin   = date(anniv_annee + 1, mois, jour)
        except ValueError:
            anniv_debut = date(anniv_annee, mois, 28)
            anniv_fin   = date(anniv_annee + 1, mois, 28)

        debut_periode = anniv_debut + timedelta(days=1)
        fin_periode   = anniv_fin

        if debut_periode > today:
            break

        label = f"{debut_periode.strftime('%d/%m/%Y')} → {fin_periode.strftime('%d/%m/%Y')}"
        if fin_periode >= today:
            label += "  (en cours)"
        periodes.append((label, debut_periode, fin_periode))
        anniv_annee += 1
        if debut_periode > today:
            break

    return list(reversed(periodes))


def _periode_de_doc_globale(doc: dict, periodes: list):
    """Retourne le label de la période à laquelle appartient un document."""
    from datetime import date
    v = doc.get("date_debut", "") or doc.get("date_fin", "")
    if not v or len(v) < 10:
        return None
    try:
        d = date.fromisoformat(v[:10])
    except ValueError:
        return None
    for label, debut, fin in periodes:
        if debut <= d <= fin:
            return label
    return None


# ---------------------------------------------------------------------------
# Dialogue rapport d'erreur copiable
# ---------------------------------------------------------------------------
class DialogueRapport(tk.Toplevel):
    """
    Affiche un message avec un bouton 📋 Copier pour envoyer le rapport.
    Utiliser DialogueRapport.afficher(parent, titre, message).
    """
    def __init__(self, parent, titre: str, message: str):
        super().__init__(parent)
        self.title(titre)
        self.resizable(True, True)
        self.grab_set()

        tk.Label(self, text=titre, font=("", 11, "bold"), fg="#B71C1C",
                 wraplength=480).pack(padx=16, pady=(14, 6))

        frame_txt = tk.Frame(self)
        frame_txt.pack(fill=tk.BOTH, expand=True, padx=16, pady=4)
        sb = tk.Scrollbar(frame_txt)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self._txt = tk.Text(frame_txt, wrap=tk.WORD, height=14, width=64,
                            yscrollcommand=sb.set, font=("Courier", 9))
        self._txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.config(command=self._txt.yview)
        self._txt.insert("1.0", message)
        self._txt.config(state=tk.DISABLED)

        self._copie_label = tk.StringVar(value="📋 Copier le rapport")
        frame_btn = tk.Frame(self)
        frame_btn.pack(pady=10)
        tk.Button(frame_btn, textvariable=self._copie_label,
                  command=self._copier, bg="#1565C0", fg="white",
                  padx=10).pack(side=tk.LEFT, padx=6)
        tk.Button(frame_btn, text="Fermer",
                  command=self.destroy, padx=10).pack(side=tk.LEFT, padx=6)

        self.update_idletasks()
        w, h = max(500, self.winfo_reqwidth()), max(380, self.winfo_reqheight())
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _copier(self):
        self.clipboard_clear()
        self.clipboard_append(self._txt.get("1.0", tk.END))
        self._copie_label.set("✅ Copié !")
        self.after(2000, lambda: self._copie_label.set("📋 Copier le rapport"))

    @classmethod
    def afficher(cls, parent, titre: str, message: str):
        cls(parent, titre, message)
