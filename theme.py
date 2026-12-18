# -*- coding: utf-8 -*-
"""
IntermitDoc — Design tokens + warm light/dark theme.

Usage:
    import theme as TH
    TH.apply_theme(root, "sombre")      # first-run init (before widgets)
    TH.appliquer_theme(root, "clair")   # switch at runtime

Every color constant below is theme-dependent: read it as TH.NAME at
widget-creation time, never copy it into a module-level variable.
"""
import sys
import tkinter as tk
from tkinter import ttk

THEMES = ("clair", "sombre")
THEME_DEFAUT = "clair"

# ---------------------------------------------------------------------------
# Palettes — the only place to add/change color values.
# Warm style: cream surfaces, gold accent, serif titles (validated 2026-12-18).
# sv_ttk still draws inputs/tables (Windows 11 shapes) underneath.
# ---------------------------------------------------------------------------

_PALETTES: dict[str, dict] = {
    "clair": {
        "SV_TTK_THEME":   "light",
        # Surfaces & text
        "SURFACE":        "#F8F5EF",
        "SURFACE_SUBTLE": "#F1ECE2",
        "CARD":           "#FFFDF9",
        "BORDER":         "#E6DED0",
        "TEXT_PRIMARY":   "#23211C",
        "TEXT_SECONDARY": "#6B655A",
        "TEXT_MUTED":     "#9A9384",
        "TEXT_DISABLED":  "#B5AE9F",
        "BTN_SURFACE":    "#FFFDF9",
        "BTN_HOVER":      "#F1ECE2",
        "BTN_FG":         "#23211C",
        "TRACK":          "#ECE6DA",
        "SIDEBAR":        "#EFE8DC",
        "SIDEBAR_HOVER":  "#E9E1D3",
        "SIDEBAR_SEL":    "#E4DCCD",
        # Accent (gold) + strong neutral button
        "PRIMARY":        "#B08A2E",
        "PRIMARY_DARK":   "#8C6D1F",
        "PRIMARY_DARKER": "#6B5316",
        "PRIMARY_LIGHT":  "#F5EDD8",
        "ON_PRIMARY":     "#FFFFFF",
        "STRONG":         "#1F1D1A",
        "ON_STRONG":      "#FFFFFF",
        # Semantic
        "SUCCESS":        "#2F6B4A",
        "SUCCESS_LIGHT":  "#E2EEE5",
        "SUCCESS_MED":    "#C9E0CF",
        "WARNING":        "#9A5B12",
        "WARNING_MED":    "#C07A22",
        "WARNING_LIGHT":  "#FBF0DC",
        "WARNING_PALE":   "#F6E2BE",
        "DANGER":         "#B0402E",
        "DANGER_DARK":    "#8E3022",
        "DANGER_BRIGHT":  "#C8553D",
        "DANGER_LIGHT":   "#F8E4DF",
        "DANGER_MED":     "#F0CBC2",
        "PURPLE":         "#6A4FB0",
        "PURPLE_MED":     "#7A5BC7",
        "PURPLE_LIGHT":   "#EEE8F8",
        "ON_SEMANTIC":    "#FFFFFF",
        # Row tints
        "CONF_MED":       "#FBF0DC",
        "ROW_AEM":        "#F5EDD8",
        "ROW_STC":        "#F8E4EA",
        "ROW_TOTAL":      "#E9E1D3",
        "ROW_SEP":        "#F1ECE2",
        "ROW_IGNORE":     "#E6E1D8",
    },
    "sombre": {
        "SV_TTK_THEME":   "dark",
        "SURFACE":        "#1E1B17",
        "SURFACE_SUBTLE": "#2B2721",
        "CARD":           "#2B2721",
        "BORDER":         "#3A342B",
        "TEXT_PRIMARY":   "#F1EBE0",
        "TEXT_SECONDARY": "#B9B0A2",
        "TEXT_MUTED":     "#8A8273",
        "TEXT_DISABLED":  "#6A6357",
        "BTN_SURFACE":    "#2B2721",
        "BTN_HOVER":      "#3A342B",
        "BTN_FG":         "#F1EBE0",
        "TRACK":          "#3E382E",
        "SIDEBAR":        "#27231D",
        "SIDEBAR_HOVER":  "#312C25",
        "SIDEBAR_SEL":    "#3A342B",
        "PRIMARY":        "#D4AF4F",
        "PRIMARY_DARK":   "#E3C677",
        "PRIMARY_DARKER": "#EED9A0",
        "PRIMARY_LIGHT":  "#3D3420",
        "ON_PRIMARY":     "#1E1B17",
        "STRONG":         "#F1EBE0",
        "ON_STRONG":      "#1E1B17",
        "SUCCESS":        "#7FC79A",
        "SUCCESS_LIGHT":  "#24392C",
        "SUCCESS_MED":    "#2E4A38",
        "WARNING":        "#E8A85A",
        "WARNING_MED":    "#E09A48",
        "WARNING_LIGHT":  "#3E3120",
        "WARNING_PALE":   "#4A3A22",
        "DANGER":         "#F08A73",
        "DANGER_DARK":    "#F5A894",
        "DANGER_BRIGHT":  "#E0705A",
        "DANGER_LIGHT":   "#432A24",
        "DANGER_MED":     "#55332B",
        "PURPLE":         "#B9A6E8",
        "PURPLE_MED":     "#C7B7EE",
        "PURPLE_LIGHT":   "#312A42",
        "ON_SEMANTIC":    "#1E1B17",
        "CONF_MED":       "#3E3120",
        "ROW_AEM":        "#3D3420",
        "ROW_STC":        "#42283A",
        "ROW_TOTAL":      "#3A342B",
        "ROW_SEP":        "#2B2721",
        "ROW_IGNORE":     "#33302A",
    },
}

_THEME_COURANT = THEME_DEFAUT


def _palette() -> dict:
    return _PALETTES[_THEME_COURANT]


def nom_valide(nom) -> str:
    """Map any stored theme name (incl. removed ones like 'medium') to a valid one."""
    return nom if nom in _PALETTES else THEME_DEFAUT


# ---------------------------------------------------------------------------
# Module-level color constants — refreshed by _update_globals()
# (initial values = light palette, so imports before apply_theme still work)
# ---------------------------------------------------------------------------

SURFACE = SURFACE_SUBTLE = CARD = BORDER = ""
TEXT_PRIMARY = TEXT_SECONDARY = TEXT_MUTED = TEXT_DISABLED = ""
BTN_SURFACE = BTN_HOVER = BTN_FG = ""
SIDEBAR = SIDEBAR_HOVER = SIDEBAR_SEL = TRACK = ""
PRIMARY = PRIMARY_DARK = PRIMARY_DARKER = PRIMARY_LIGHT = ON_PRIMARY = ""
STRONG = ON_STRONG = ""
SUCCESS = SUCCESS_LIGHT = SUCCESS_MED = ""
WARNING = WARNING_MED = WARNING_LIGHT = WARNING_PALE = ORANGE_DARK = ""
DANGER = DANGER_DARK = DANGER_BRIGHT = DANGER_LIGHT = DANGER_MED = ""
PURPLE = PURPLE_MED = PURPLE_LIGHT = ON_SEMANTIC = ""
CONF_HIGH = CONF_MED = CONF_LOW = ""
ROW_AEM = ROW_BP = ROW_CS = ROW_CT = ROW_STC = ROW_TOTAL = ROW_SEP = ""
ROW_PREV = ROW_OK = ROW_ERR = ROW_FALLBACK = ROW_IGNORE = ""
BTN_PRIMARY = BTN_SUCCESS = BTN_SUCCESS_DK = BTN_DANGER = ("", "")
BTN_WARNING = BTN_PURPLE = BTN_NEUTRAL = ("", "")


def _update_globals(p: dict) -> None:
    """Refresh every module-level color constant from palette p."""
    g = globals()
    for key, value in p.items():
        if key != "SV_TTK_THEME":
            g[key] = value
    g["ORANGE_DARK"]  = p["WARNING"]
    g["CONF_HIGH"]    = p["SUCCESS_MED"]
    g["CONF_LOW"]     = p["DANGER_MED"]
    g["ROW_BP"]       = p["SUCCESS_LIGHT"]
    g["ROW_CS"]       = p["WARNING_LIGHT"]
    g["ROW_CT"]       = p["WARNING_LIGHT"]
    g["ROW_PREV"]     = p["PURPLE_LIGHT"]
    g["ROW_OK"]       = p["SUCCESS_MED"]
    g["ROW_ERR"]      = p["DANGER_MED"]
    g["ROW_FALLBACK"] = p["WARNING_PALE"]
    on = p["ON_SEMANTIC"]
    g["BTN_PRIMARY"]    = (p["PRIMARY"], p["ON_PRIMARY"])
    g["BTN_SUCCESS"]    = (p["SUCCESS"], on)
    g["BTN_SUCCESS_DK"] = (p["SUCCESS"], on)
    g["BTN_DANGER"]     = (p["DANGER_BRIGHT"], on)
    g["BTN_WARNING"]    = (p["WARNING_MED"], on)
    g["BTN_PURPLE"]     = (p["PURPLE"], on)
    g["BTN_NEUTRAL"]    = (p["BTN_SURFACE"], p["BTN_FG"])


_update_globals(_palette())

# ---------------------------------------------------------------------------
# Typography / spacing — static. Segoe UI is the Windows 11 system font.
# ---------------------------------------------------------------------------

FONT_FAMILY     = "Segoe UI"
FONT_SERIF      = "Georgia"          # replaced by Instrument Serif once loaded
FONT_BASE       = (FONT_FAMILY, 10)
FONT_SMALL      = (FONT_FAMILY, 9)
FONT_BODY       = (FONT_FAMILY, 10)
FONT_LABEL      = (FONT_FAMILY, 10, "bold")
FONT_HEADING    = (FONT_FAMILY, 12, "bold")
FONT_HEADING_LIGHT = (FONT_FAMILY, 12)
FONT_TITLE      = (FONT_SERIF, 28)
FONT_KPI_VALUE  = (FONT_FAMILY, 20, "bold")
FONT_KPI_LABEL  = (FONT_FAMILY, 9)
FONT_DISPLAY    = (FONT_FAMILY, 30, "bold")
FONT_NAV        = (FONT_FAMILY, 10)
FONT_NAV_ACTIVE = (FONT_FAMILY, 10, "bold")
FONT_BRAND      = (FONT_SERIF, 24)
FONT_SECTION    = (FONT_SERIF, 18)
FONT_MONO       = ("Consolas", 9)
FONT_MONO_MED   = ("Consolas", 10)

PAD_XS  = 2
PAD_SM  = 4
PAD_MD  = 8
PAD_LG  = 12
PAD_XL  = 16
PAD_2XL = 24


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _sv_ttk():
    try:
        import sv_ttk
        return sv_ttk
    except Exception:
        return None


def _appliquer_options_tk(root: tk.Misc, p: dict) -> None:
    """Set option_add defaults — specific widget classes only (no '*' wildcard)."""
    surf = p["SURFACE"]
    text = p["TEXT_PRIMARY"]
    bord = p["BORDER"]

    # tk.LabelFrame widgets report the class name "Labelframe"
    for cls in ("Frame", "Label", "Canvas", "Toplevel", "LabelFrame", "Labelframe"):
        root.option_add(f"*{cls}.background",  surf,  "interactive")
        root.option_add(f"*{cls}.foreground",  text,  "interactive")

    for cls in ("Entry", "Text", "Listbox", "Spinbox"):
        root.option_add(f"*{cls}.background",          p["CARD"], "interactive")
        root.option_add(f"*{cls}.foreground",          text,  "interactive")
        root.option_add(f"*{cls}.insertBackground",    text,  "interactive")
        root.option_add(f"*{cls}.relief",              "flat", "interactive")
        root.option_add(f"*{cls}.borderWidth",         "0",   "interactive")
        root.option_add(f"*{cls}.highlightThickness",  "1",   "interactive")
        root.option_add(f"*{cls}.highlightColor",      p["PRIMARY"], "interactive")
        root.option_add(f"*{cls}.highlightBackground", bord,  "interactive")

    root.option_add("*Button.relief",           "flat", "interactive")
    root.option_add("*Button.background",       p["BTN_SURFACE"], "interactive")
    root.option_add("*Button.foreground",       p["BTN_FG"], "interactive")
    root.option_add("*Button.activeBackground", p["BTN_HOVER"], "interactive")
    root.option_add("*Button.activeForeground", p["BTN_FG"], "interactive")
    root.option_add("*Button.highlightThickness", "1", "interactive")
    root.option_add("*Button.highlightBackground", bord, "interactive")
    root.option_add("*Button.padX",             "12",  "interactive")
    root.option_add("*Button.padY",             "5",   "interactive")
    root.option_add("*Button.cursor",           "hand2", "interactive")
    root.option_add("*Button.borderWidth",      "0",   "interactive")

    for cls in ("Checkbutton", "Radiobutton"):
        root.option_add(f"*{cls}.background",       surf, "interactive")
        root.option_add(f"*{cls}.foreground",       text, "interactive")
        root.option_add(f"*{cls}.activeBackground", surf, "interactive")
        root.option_add(f"*{cls}.selectColor",      p["CARD"], "interactive")

    root.option_add("*Menu.background",       p["CARD"], "interactive")
    root.option_add("*Menu.foreground",       text, "interactive")
    root.option_add("*Menu.activeBackground", p["PRIMARY"], "interactive")
    root.option_add("*Menu.activeForeground", p["ON_PRIMARY"], "interactive")
    root.option_add("*Menu.relief",           "flat", "interactive")

    root.option_add("*selectBackground", p["PRIMARY"], "interactive")
    root.option_add("*selectForeground", p["ON_PRIMARY"], "interactive")


def _patch_ttk_style(p: dict, sv_actif: bool) -> None:
    """Align ttk styles with the palette, without overriding sv_ttk's Fluent images."""
    surf = p["SURFACE"]
    text = p["TEXT_PRIMARY"]

    style = ttk.Style()
    style.configure(".", font=FONT_BASE)
    style.configure("TFrame",      background=surf)
    style.configure("Card.TFrame", background=p["CARD"])
    style.configure("TLabel",      background=surf, foreground=text)
    style.configure("TLabelframe", background=surf)
    style.configure("TLabelframe.Label", background=surf, foreground=text, font=FONT_LABEL)
    style.configure("TCheckbutton", background=surf, foreground=text)
    style.configure("TRadiobutton", background=surf, foreground=text)
    style.configure("Switch.TCheckbutton", background=surf, foreground=text)
    style.configure("Accent.TButton", font=FONT_LABEL)
    style.configure("Treeview", rowheight=30, font=FONT_BASE, background=p["CARD"],
                    fieldbackground=p["CARD"], foreground=text)
    style.configure("Treeview.Heading", font=FONT_LABEL)
    style.configure("TNotebook", background=surf)
    style.configure("TNotebook.Tab", font=FONT_BASE)

    if sv_actif:
        return

    # Fallback when sv_ttk is missing: flat, palette-colored ttk widgets
    style.configure("TButton", background=p["BTN_SURFACE"], foreground=p["BTN_FG"],
                    relief="flat", padding=(10, 5))
    style.map("TButton", background=[("active", p["BTN_HOVER"])],
              foreground=[("disabled", p["TEXT_DISABLED"])])
    style.configure("Accent.TButton", background=p["PRIMARY"], foreground=p["ON_PRIMARY"])
    style.configure("Treeview", background=p["CARD"], fieldbackground=p["CARD"], foreground=text)
    style.configure("Treeview.Heading", background=p["SURFACE_SUBTLE"], foreground=text,
                    relief="flat", padding=(4, 4))
    style.map("Treeview", background=[("selected", p["PRIMARY"])],
              foreground=[("selected", p["ON_PRIMARY"])])
    style.configure("TNotebook.Tab", padding=(14, 6), background=p["SURFACE_SUBTLE"], foreground=text)
    style.map("TNotebook.Tab", background=[("selected", surf)])


# Background colors sv_ttk forces through tk_setPalette (light, dark)
_FONDS_SV_TTK = {"#fafafa", "#1c1c1c"}


def _jetons(cle: str) -> set:
    jetons = {pal[cle].lower() for pal in _PALETTES.values()}
    if cle == "SURFACE":
        jetons |= _FONDS_SV_TTK
    if cle == "TEXT_PRIMARY":
        jetons |= _FONDS_SV_TTK | {"#000000", "black", "systemwindowtext"}
    return jetons


_SURVEILLE: set = set()


def _surveiller_theme_sv(root: tk.Misc) -> None:
    """sv_ttk repaints every widget with its own grey on <<ThemeChanged>>,
    which fires later from the event loop. Re-apply our palette right after."""
    classe = root.winfo_class()
    if classe in _SURVEILLE:
        return
    _SURVEILLE.add(classe)

    def _reappliquer(_event=None):
        p = _palette()
        _appliquer_options_tk(root, p)
        _patch_ttk_style(p, True)
        root.configure(bg=p["SURFACE"])
        _recolorer_widgets(root, p)

    root.bind_class(classe, "<<ThemeChanged>>", _reappliquer, add="+")


def _recolorer_widgets(widget: tk.Misc, p: dict) -> None:
    """Recursively recolor plain tk widgets that still use a palette color."""
    if isinstance(widget, (Bouton, Carte)):
        widget.recolorer()
    cls = widget.winfo_class()
    try:
        if cls in ("Frame", "Toplevel", "Canvas", "Label", "LabelFrame", "Labelframe",
                   "Checkbutton", "Radiobutton"):
            if widget.cget("bg").lower() in _jetons("SURFACE"):
                widget.configure(bg=p["SURFACE"])
            elif widget.cget("bg").lower() in _jetons("CARD"):
                widget.configure(bg=p["CARD"])
            if cls in ("Label", "Checkbutton", "Radiobutton", "LabelFrame", "Labelframe"):
                for cle in ("TEXT_PRIMARY", "TEXT_SECONDARY", "TEXT_MUTED"):
                    if widget.cget("fg").lower() in _jetons(cle):
                        widget.configure(fg=p[cle])
                        break
        elif cls == "Button":
            if widget.cget("bg").lower() in _jetons("BTN_SURFACE") | _jetons("SURFACE"):
                widget.configure(bg=p["BTN_SURFACE"], fg=p["BTN_FG"],
                                 activebackground=p["BTN_HOVER"], activeforeground=p["BTN_FG"],
                                 highlightbackground=p["BORDER"])
        elif cls in ("Entry", "Text", "Listbox", "Spinbox"):
            widget.configure(bg=p["CARD"], fg=p["TEXT_PRIMARY"],
                             insertbackground=p["TEXT_PRIMARY"],
                             highlightbackground=p["BORDER"])
    except tk.TclError:
        pass

    for child in widget.winfo_children():
        _recolorer_widgets(child, p)


_SERIF_BUNDLED = "Instrument Serif"


def _charger_police_serif(root: tk.Misc) -> None:
    """Load the bundled serif font (Windows, private to the process); fall back to Georgia."""
    import tkinter.font as tkfont
    global FONT_SERIF, FONT_TITLE, FONT_BRAND, FONT_SECTION
    if sys.platform == "win32":
        try:
            import ctypes
            from pathlib import Path
            base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
            ttf = base / "assets" / "fonts" / "InstrumentSerif-Regular.ttf"
            if ttf.exists():
                FR_PRIVATE = 0x10
                ctypes.windll.gdi32.AddFontResourceExW(str(ttf), FR_PRIVATE, 0)
        except Exception:
            pass
    try:
        familles = set(tkfont.families(root))
    except tk.TclError:
        familles = set()
    FONT_SERIF = _SERIF_BUNDLED if _SERIF_BUNDLED in familles else "Georgia"
    FONT_TITLE = (FONT_SERIF, 28)
    FONT_BRAND = (FONT_SERIF, 24)
    FONT_SECTION = (FONT_SERIF, 18)


def _set_fonts(root: tk.Misc) -> None:
    """Set Segoe UI as the default font globally."""
    import tkinter.font as tkfont
    for fname in ("TkDefaultFont", "TkTextFont", "TkMenuFont",
                  "TkHeadingFont", "TkCaptionFont"):
        try:
            tkfont.nametofont(fname).configure(family=FONT_FAMILY, size=10)
        except Exception:
            pass
    try:
        tkfont.nametofont("TkFixedFont").configure(family="Consolas", size=9)
    except Exception:
        pass


def _barre_titre(root: tk.Misc, sombre: bool) -> None:
    """Dark/light native title bar on Windows 10 (20H1+) and 11. No-op elsewhere."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        valeur = ctypes.c_int(1 if sombre else 0)
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (19 on pre-20H1 builds)
        for attr in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attr, ctypes.byref(valeur), ctypes.sizeof(valeur)) == 0:
                break
        # Force a non-client repaint so the change shows immediately
        root.wm_attributes("-alpha", 0.99)
        root.wm_attributes("-alpha", 1.0)
    except Exception:
        pass


def _appliquer(root: tk.Misc, nom: str, initial: bool) -> None:
    global _THEME_COURANT
    _THEME_COURANT = nom_valide(nom)
    p = _palette()
    _update_globals(p)

    sv = _sv_ttk()
    sv_actif = False
    if sv is not None:
        try:
            sv.set_theme(p["SV_TTK_THEME"])
            sv_actif = True
            _surveiller_theme_sv(root)
        except Exception:
            pass
    if not sv_actif and initial:
        style = ttk.Style(root)
        for nom_style in ("vista", "clam"):
            try:
                style.theme_use(nom_style)
                break
            except tk.TclError:
                continue

    root.configure(bg=p["SURFACE"])
    _appliquer_options_tk(root, p)
    if initial:
        _set_fonts(root)
        _charger_police_serif(root)
    _patch_ttk_style(p, sv_actif)
    if not initial:
        _recolorer_widgets(root, p)
    _barre_titre(root, p["SV_TTK_THEME"] == "dark")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def apply_theme(root: tk.Tk, nom: str = THEME_DEFAUT) -> None:
    """Initialize the theme (call once, BEFORE any widget is created)."""
    _appliquer(root, nom, initial=True)


def appliquer_theme(root: tk.Tk, nom: str) -> None:
    """Switch theme at runtime. Widgets with hard-coded colors keep them until rebuilt."""
    _appliquer(root, nom, initial=False)


def theme_courant() -> str:
    return _THEME_COURANT


# ---------------------------------------------------------------------------
# Widget helpers (Windows 11 look)
# ---------------------------------------------------------------------------

def _arrondi(cv: tk.Canvas, x0, y0, x1, y1, rayon, **kw) -> int:
    r = rayon
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
           x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return cv.create_polygon(pts, smooth=True, splinesteps=24, **kw)


def _fond_parent(parent) -> str:
    try:
        return parent.cget("bg")
    except tk.TclError:
        return SURFACE


class Bouton(tk.Canvas):
    """Rounded button drawn on a Canvas.

    variante: "principal" (gold), "fort" (dark/neutral strong) or "secondaire" (outlined).
    """

    def __init__(self, parent, text: str, command=None, variante: str = "secondaire",
                 largeur: int | None = None, hauteur: int = 34, state: str = "normal"):
        super().__init__(parent, highlightthickness=0, bd=0, cursor="hand2",
                         height=hauteur, bg=_fond_parent(parent))
        import tkinter.font as tkfont
        self._texte, self._command, self._variante = text, command, variante
        self._hauteur, self._etat, self._survol = hauteur, str(state), False
        police = FONT_LABEL if variante != "secondaire" else FONT_BASE
        self._police = police
        mesure = tkfont.Font(family=police[0], size=police[1],
                             weight=police[2] if len(police) > 2 else "normal").measure(text)
        tk.Canvas.configure(self, width=largeur or mesure + 32)
        self.bind("<Configure>", lambda _e: self._dessiner())
        self.bind("<Enter>", lambda _e: self._set_survol(True))
        self.bind("<Leave>", lambda _e: self._set_survol(False))
        self.bind("<ButtonRelease-1>", self._clic)
        self._dessiner()

    def _couleurs(self) -> tuple[str, str, str]:
        if self._etat == "disabled":
            return SURFACE_SUBTLE, TEXT_DISABLED, BORDER
        if self._variante == "principal":
            fond = PRIMARY_DARK if self._survol else PRIMARY
            return fond, ON_PRIMARY, fond
        if self._variante == "fort":
            fond = _darken(STRONG, 25) if self._survol else STRONG
            return fond, ON_STRONG, fond
        return (BTN_HOVER if self._survol else BTN_SURFACE), BTN_FG, BORDER

    def _dessiner(self) -> None:
        self.delete("all")
        fond, texte, bord = self._couleurs()
        w = int(tk.Canvas.cget(self, "width")) if self.winfo_width() <= 1 else self.winfo_width()
        h = self._hauteur
        _arrondi(self, 1, 1, w - 2, h - 2, 9, fill=fond, outline=bord)
        self.create_text(w / 2, h / 2, text=self._texte, fill=texte, font=self._police)

    def _set_survol(self, dedans: bool) -> None:
        self._survol = dedans and self._etat != "disabled"
        self._dessiner()

    def _clic(self, event) -> None:
        if self._etat == "disabled" or not self._command:
            return
        if 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
            self._command()

    def configure_etat(self, state: str) -> None:
        self._etat = state
        tk.Canvas.configure(self, cursor="" if state == "disabled" else "hand2")
        self._dessiner()

    def configure(self, cnf=None, **kw):
        """Accept tk.Button-style options (state, text, command) as a drop-in."""
        if isinstance(cnf, dict):
            kw = {**cnf, **kw}
            cnf = None
        redessiner = False
        if "text" in kw:
            self._texte = kw.pop("text")
            redessiner = True
        if "command" in kw:
            self._command = kw.pop("command")
        if "state" in kw:
            self.configure_etat(str(kw.pop("state")))
        if kw or cnf:
            resultat = tk.Canvas.configure(self, cnf, **kw)
        else:
            resultat = None
        if redessiner:
            self._dessiner()
        return resultat

    config = configure

    def cget(self, key):
        if key == "state":
            return self._etat
        if key == "text":
            return self._texte
        return tk.Canvas.cget(self, key)

    def invoke(self) -> None:
        if self._etat != "disabled" and self._command:
            self._command()

    def recolorer(self) -> None:
        tk.Canvas.configure(self, bg=_fond_parent(self.master))
        self._dessiner()


def bouton(parent, text: str, command=None, principal: bool = False, **kwargs) -> "Bouton":
    """Rounded button. principal=True gives the gold accent — one per screen."""
    return Bouton(parent, text, command, variante="principal" if principal else "secondaire",
                  **kwargs)


class Carte(tk.Canvas):
    """Rounded card. Put content in .inner (a Frame with bg=TH.CARD)."""

    def __init__(self, parent, padding: int = 20, rayon: int = 14, largeur: int = 1):
        super().__init__(parent, highlightthickness=0, bd=0, height=10, width=largeur,
                         bg=_fond_parent(parent))
        self._pad, self._rayon = padding, rayon
        self.inner = tk.Frame(self, bg=CARD)
        self._win = self.create_window(padding, padding, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _e: self._dessiner())
        self.bind("<Configure>", lambda _e: self._dessiner())

    def _dessiner(self) -> None:
        w = self.winfo_width()
        h = self.inner.winfo_reqheight() + 2 * self._pad
        if int(self.cget("height")) != h:
            self.configure(height=h)
        self.delete("fond")
        _arrondi(self, 1, 1, w - 2, h - 2, self._rayon, fill=CARD, outline=BORDER, tags="fond")
        self.tag_lower("fond")
        self.itemconfigure(self._win, width=max(1, w - 2 * self._pad))

    def recolorer(self) -> None:
        self.configure(bg=_fond_parent(self.master))
        self.inner.configure(bg=CARD)
        self._dessiner()


def carte(parent, padding: int = 20, largeur: int = 1) -> "Carte":
    return Carte(parent, padding=padding, largeur=largeur)


def entete_page(parent, titre: str, sous_titre: str = "") -> tuple:
    """Page header: serif title + secondary line on the left, actions frame on the right.

    Returns (header_frame, subtitle_label, actions_frame)."""
    entete = tk.Frame(parent, bg=SURFACE)
    gauche = tk.Frame(entete, bg=SURFACE)
    gauche.pack(side=tk.LEFT, fill=tk.X, expand=True)
    tk.Label(gauche, text=titre, font=FONT_TITLE, bg=SURFACE, fg=TEXT_PRIMARY,
             anchor="w").pack(anchor="w")
    sous = tk.Label(gauche, text=sous_titre, font=FONT_BASE, bg=SURFACE,
                    fg=TEXT_SECONDARY, anchor="w", justify=tk.LEFT)
    sous.pack(anchor="w")
    actions = tk.Frame(entete, bg=SURFACE)
    actions.pack(side=tk.RIGHT, anchor="n", pady=(8, 0))
    return entete, sous, actions


def libelle(parent, texte: str, style: str = "corps", **kwargs) -> tk.Label:
    """Label on the parent's background. style: corps | petit | secondaire | gras | section."""
    polices = {"corps": FONT_BASE, "petit": FONT_SMALL, "secondaire": FONT_BASE,
               "gras": FONT_LABEL, "section": FONT_SECTION}
    couleurs = {"petit": TEXT_MUTED, "secondaire": TEXT_SECONDARY}
    kwargs.setdefault("bg", _fond_parent(parent))
    kwargs.setdefault("fg", couleurs.get(style, TEXT_PRIMARY))
    return tk.Label(parent, text=texte, font=polices[style], **kwargs)


def titre_page(parent, titre: str, sous_titre: str = "") -> tk.Frame:
    """Page title block: large title + optional secondary line."""
    bloc = tk.Frame(parent, bg=SURFACE)
    tk.Label(bloc, text=titre, font=FONT_TITLE, fg=TEXT_PRIMARY, bg=SURFACE,
             anchor="w").pack(anchor="w")
    if sous_titre:
        tk.Label(bloc, text=sous_titre, font=FONT_BASE, fg=TEXT_SECONDARY, bg=SURFACE,
                 anchor="w").pack(anchor="w")
    return bloc


def btn(parent, text: str, command=None, preset=None, **kwargs) -> tk.Button:
    """Legacy flat tk.Button. preset = (bg, fg). Prefer bouton() for new code."""
    if preset is None:
        preset = BTN_NEUTRAL
    bg, fg = preset
    return tk.Button(
        parent,
        text=text,
        command=command,
        bg=bg,
        fg=fg,
        relief=tk.FLAT,
        padx=kwargs.pop("padx", PAD_LG),
        pady=kwargs.pop("pady", PAD_SM),
        cursor="hand2",
        activebackground=_darken(bg),
        activeforeground=fg,
        font=kwargs.pop("font", FONT_BASE),
        **kwargs,
    )


def _darken(hex_color: str, amount: int = 20) -> str:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return "#" + h
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"#{max(0,r-amount):02x}{max(0,g-amount):02x}{max(0,b-amount):02x}"


def section_title(parent, text: str, color: str | None = None) -> tk.Label:
    return tk.Label(parent, text=text, font=FONT_HEADING,
                    fg=color or TEXT_PRIMARY, anchor="w")


def kpi_card(parent, label: str, value: str = "—", value_color: str | None = None) -> tuple:
    frame = tk.Frame(parent, padx=PAD_MD, pady=PAD_SM)
    lbl_val = tk.Label(frame, text=value, font=FONT_KPI_VALUE,
                       fg=value_color or TEXT_PRIMARY, anchor="center")
    lbl_val.pack()
    lbl_name = tk.Label(frame, text=label, font=FONT_KPI_LABEL,
                        fg=TEXT_MUTED, anchor="center")
    lbl_name.pack()
    return frame, lbl_val
