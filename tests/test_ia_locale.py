# -*- coding: utf-8 -*-
"""Local AI provider (Ollama) and AEM sanity alerts — no server, no API."""
import json
import sys
from unittest.mock import MagicMock

for _mod in ("anthropic", "fitz", "pymupdf"):
    sys.modules.setdefault(_mod, MagicMock())

import analyzer
from analyzer import alertes_aem, analyser_document_multi, _type_prioritaire
from config import _autre_ia_utilisable


def _aem(**kw):
    base = {"heures": "12", "salaire_brut": "180.52", "date_debut": "05",
            "date_fin": "05", "employeur": "La Vouivre", "confiance": 0.9}
    base.update(kw)
    return base


class TestAlertesAem:
    def test_aem_normale_sans_alerte(self):
        assert alertes_aem(_aem()) == {}

    def test_heures_ou_brut_vides(self):
        a = alertes_aem(_aem(heures="", salaire_brut=""))
        assert "heures" in a and "salaire_brut" in a

    def test_salaire_horaire_sous_le_smic(self):
        assert "salaire_brut" in alertes_aem(_aem(heures="100", salaire_brut="500"))

    def test_heures_impossibles(self):
        assert "heures" in alertes_aem(_aem(heures="900"))

    def test_debut_apres_fin_meme_mois(self):
        assert "date_debut" in alertes_aem(_aem(date_debut="20", date_fin="05"))

    def test_debut_apres_fin_ok_si_contrat_sur_deux_mois(self):
        assert "date_debut" not in alertes_aem(_aem(date_debut="22", date_fin="20", annee_debut="2026"))

    def test_employeur_inconnu_et_confiance_basse(self):
        a = alertes_aem(_aem(employeur="INCONNU", confiance=0.3))
        assert "employeur" in a and "confiance" in a

    def test_alertes_du_pipeline_conservees(self):
        a = alertes_aem(_aem(alertes={"heures": "Deux lectures différentes"}))
        assert a["heures"] == "Deux lectures différentes"


class TestIaLocale:
    def _cfg(self):
        return {"ia_providers": {"local": {"enabled": True, "api_key": "",
                                           "modele": "qwen3-vl:4b-instruct"}}}

    def test_type_prioritaire(self):
        assert _type_prioritaire("Attestation employeur mensuelle") == "AEM"
        assert _type_prioritaire("rien") is None

    def test_local_seul_sans_cle_appelle_ollama_avec_image_et_employeurs(self, monkeypatch):
        appels = []

        def faux(url, body=None, timeout=300):
            appels.append((url, body))
            rep = {"type": "BP", "annee": "2026", "mois": "03", "date_debut": "01",
                   "date_fin": "31", "employeur": "la vouivre", "confiance": 0.9}
            return {"message": {"content": json.dumps(rep)}}

        monkeypatch.setattr(analyzer, "_ollama_requete", faux)
        r = analyser_document_multi("bulletin La Vouivre", self._cfg(), ["La Vouivre"], b"PNG")
        assert r["type"] == "BP" and r["employeur"] == "La Vouivre"
        url, body = appels[0]
        assert url.endswith("/api/chat")
        assert body["messages"][1]["images"]
        assert "La Vouivre" in body["messages"][0]["content"]

    def test_details_aem_local(self, monkeypatch):
        monkeypatch.setattr(analyzer, "_ollama_requete", lambda *a, **k: {
            "message": {"content": '{"heures": "12", "salaire_brut": "180,52"}'}})
        d = analyzer.analyser_details_aem_local(self._cfg(), b"PNG")
        assert d["heures"] == "12" and d["salaire_brut"].startswith("180")

    def test_ollama_eteint_donne_un_message_clair(self, monkeypatch):
        import urllib.error

        def boom(*a, **k):
            raise urllib.error.URLError("refused")

        monkeypatch.setattr(analyzer, "_ollama_requete", boom)
        r = analyser_document_multi("x", self._cfg(), None, b"PNG")
        assert "Ollama" in r["erreur"]

    def test_local_compte_comme_ia_utilisable_sans_cle_claude(self):
        assert _autre_ia_utilisable(self._cfg())
        assert not _autre_ia_utilisable({"ia_providers": {"openai": {"enabled": True, "api_key": ""}}})


class TestChoixModele:
    def test_catalogue_deux_modeles_dont_le_defaut(self):
        import config
        assert set(config.MODELES_LOCAUX) == {"qwen3-vl:8b-instruct", "qwen3-vl:4b-instruct"}
        assert config.MODELE_LOCAL_DEFAUT in config.MODELES_LOCAUX

    def test_tableau_contient_les_deux_colonnes_et_les_chiffres(self):
        import config
        t = config.texte_tableau_modeles_local()
        assert "8b" in t and "4b" in t
        assert "12 % (24/200)" in t and "22 % (44/200)" in t
        assert "estimée" in t  # minimums are never presented as measured

    def test_choix_de_l_installeur_active_le_modele_puis_le_fichier_disparait(self, tmp_path, monkeypatch):
        import config
        sauves = []
        monkeypatch.setattr(config, "sauvegarder_config", lambda c: sauves.append(dict(c)))
        fichier = tmp_path / "ia_locale_choix.txt"
        fichier.write_text("qwen3-vl:4b-instruct\r\n", encoding="utf-8")
        cfg = {}
        assert config.appliquer_choix_ia_locale(cfg, fichier) == "qwen3-vl:4b-instruct"
        assert cfg["ia_providers"]["local"]["enabled"] is True
        assert cfg["ia_providers"]["local"]["modele"] == "qwen3-vl:4b-instruct"
        assert not fichier.exists() and len(sauves) == 1
        assert config.appliquer_choix_ia_locale(cfg, fichier) is None

    def test_choix_inconnu_ignore_sans_toucher_la_config(self, tmp_path, monkeypatch):
        import config
        monkeypatch.setattr(config, "sauvegarder_config", lambda c: (_ for _ in ()).throw(AssertionError))
        fichier = tmp_path / "ia_locale_choix.txt"
        fichier.write_text("autre-modele", encoding="utf-8")
        cfg = {}
        assert config.appliquer_choix_ia_locale(cfg, fichier) is None
        assert cfg == {} and not fichier.exists()
