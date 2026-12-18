"""Build-time helper: turn README.md into a self-contained README.html for the installer.

Usage (before compiling installer.iss):  python installer_assets/generer_readme_html.py
Needs the 'markdown' package (build-time only, not shipped with the app).
"""
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
CSS = (
    "body{font-family:Segoe UI,Arial,sans-serif;max-width:860px;margin:2em auto;"
    "padding:0 1em;line-height:1.55;color:#2b2622}"
    "table{border-collapse:collapse}th,td{border:1px solid #cfc6bb;padding:4px 8px}"
    "code,pre{background:#f3eee8;border-radius:4px}code{padding:1px 4px}pre{padding:8px;overflow:auto}"
    "h1,h2{font-family:Georgia,serif}a{color:#a4492b}"
)

texte = (ROOT / "README.md").read_text(encoding="utf-8")
corps = markdown.markdown(texte, extensions=["tables", "fenced_code", "sane_lists"])
page = (
    '<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">'
    f"<title>IntermitDoc - Guide</title><style>{CSS}</style></head><body>{corps}</body></html>"
)
(ROOT / "installer_assets" / "README.html").write_text(page, encoding="utf-8")
print("OK: installer_assets/README.html")
