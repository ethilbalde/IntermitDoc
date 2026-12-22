# Composants tiers / Third-party notices

IntermitDoc est distribué sous licence **GNU AGPL-3.0** (voir `LICENSE`).
Il s'appuie sur les composants ci-dessous, qui gardent chacun leur propre licence.
Licences relevées sur PyPI (versions du 18/12/2026) ; en cas de doute, le texte
de licence fourni par chaque projet fait foi.

| Composant | Usage | Licence |
|---|---|---|
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) (Artifex) | lecture du texte des PDF | AGPL-3.0 (ou licence commerciale Artifex) |
| [tkcalendar](https://github.com/j4321/tkcalendar) | calendrier | GPL-3.0 |
| [Pillow](https://github.com/python-pillow/Pillow) | images, aperçus | MIT-CMU (HPND) |
| [anthropic](https://github.com/anthropics/anthropic-sdk-python) | client de l'API Claude | Apache-2.0 |
| [pytesseract](https://github.com/madmaze/pytesseract) | interface vers Tesseract | Apache-2.0 |
| [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) | OCR des PDF scannés (installé à part, optionnel) | Apache-2.0 |
| [tkinterdnd2](https://github.com/pmgagne/tkinterdnd2) | glisser-déposer | MIT |
| [sv_ttk](https://github.com/rdbende/Sun-Valley-ttk-theme) | thème des widgets ttk | MIT |
| [Babel](https://github.com/python-babel/babel) | dépendance de tkcalendar | BSD-3-Clause |
| [Instrument Serif](https://github.com/Instrument/instrument-serif) | police des titres (`assets/fonts/`, texte dans `assets/fonts/OFL.txt`) | SIL OFL 1.1 |
| [Python](https://www.python.org/) / Tkinter | langage et interface | PSF License |
| [PyInstaller](https://pyinstaller.org/) | création de l'exécutable (outil de build) | GPL-2.0+ avec exception pour les programmes générés |
| [Inno Setup](https://jrsoftware.org/isinfo.php) | création de l'installeur (outil de build) | licence Inno Setup |

## Compatibilité

PyMuPDF (AGPL-3.0) est la raison pour laquelle IntermitDoc est lui-même sous AGPL-3.0.
tkcalendar (GPL-3.0) est compatible avec l'AGPL-3.0 (section 13 des deux licences).
Les autres composants (MIT, BSD, Apache-2.0, HPND) sont compatibles avec l'AGPL-3.0.

## Services externes

L'analyse par IA envoie le texte extrait des PDF au fournisseur choisi par l'utilisateur
(Anthropic, OpenAI, Google, Mistral) avec **sa propre clé API**. Ces services ont leurs
propres conditions d'utilisation et leurs propres tarifs ; ils ne font pas partie d'IntermitDoc.

Les textes complets des licences des composants se trouvent dans leurs dépôts ou dans
les paquets installés (dossier `dist-info` de chaque paquet Python).

## IA locale (facultative, non distribuée avec IntermitDoc)

Si l'utilisateur coche « IA locale » à l'installation, l'installeur télécharge **Ollama**
depuis ollama.com (installation séparée, licence propre) et l'application télécharge ensuite
un modèle (par défaut `qwen3-vl:4b-instruct`, publié par Alibaba Cloud/Qwen) via Ollama.
Ni Ollama ni le modèle ne sont inclus dans IntermitDoc ; leurs licences et conditions
d'utilisation s'appliquent. Dans ce mode, le contenu des PDF reste sur l'ordinateur.
