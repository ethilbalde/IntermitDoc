# -*- coding: utf-8 -*-
"""Tests for config.py — hash calculation and config loading."""
import json
import pytest
from pathlib import Path
from unittest.mock import patch
import config as cfg_module
from config import calculer_empreinte, charger_config


class TestCalculerEmpreinte:

    def test_hash_coherent(self, tmp_path):
        f = tmp_path / "test.pdf"
        f.write_bytes(b"contenu test")
        h1 = calculer_empreinte(str(f))
        h2 = calculer_empreinte(str(f))
        assert h1 == h2
        assert len(h1) == 64  # SHA-256 hex

    def test_contenu_different_hash_different(self, tmp_path):
        f1 = tmp_path / "a.pdf"
        f2 = tmp_path / "b.pdf"
        f1.write_bytes(b"contenu A")
        f2.write_bytes(b"contenu B")
        assert calculer_empreinte(str(f1)) != calculer_empreinte(str(f2))

    def test_fichier_absent_leve_exception(self, tmp_path):
        # calculer_empreinte raises on missing file — callers must handle this
        with pytest.raises((FileNotFoundError, OSError)):
            calculer_empreinte(str(tmp_path / "inexistant.pdf"))


class TestChargerConfig:

    def test_charge_config_depuis_fichier(self, tmp_path, monkeypatch):
        chemin = tmp_path / "config.json"
        chemin.write_text(
            json.dumps({"dossier_base": "D:/documents", "annexe": "8"}),
            encoding="utf-8",
        )
        monkeypatch.setattr(cfg_module, "CONFIG_FILE", chemin)
        result = charger_config()
        assert result["dossier_base"] == "D:/documents"
        assert result["annexe"] == "8"

    def test_config_absente_retourne_defauts(self, tmp_path, monkeypatch):
        chemin = tmp_path / "config.json"
        monkeypatch.setattr(cfg_module, "CONFIG_FILE", chemin)
        result = charger_config()
        assert isinstance(result, dict)
        assert "dossier_base" in result

    def test_config_invalide_retourne_defauts(self, tmp_path, monkeypatch):
        chemin = tmp_path / "config.json"
        chemin.write_text("not valid json", encoding="utf-8")
        monkeypatch.setattr(cfg_module, "CONFIG_FILE", chemin)
        result = charger_config()
        assert isinstance(result, dict)
        # Should still have default keys
        assert "dossier_base" in result


class TestModeleClaude:

    def test_defaut_si_rien(self):
        assert cfg_module.modele_claude({}) == cfg_module.MODELE_CLAUDE_DEFAUT
        assert cfg_module.modele_claude(None) == cfg_module.MODELE_CLAUDE_DEFAUT

    def test_champ_fenetre_ia_prioritaire(self):
        config = {
            "modele_claude": "claude-opus-5-5",
            "ia_providers": {"claude": {"modele": "claude-haiku-5-5"}},
        }
        assert cfg_module.modele_claude(config) == "claude-haiku-5-5"

    def test_cle_historique_si_champ_vide(self):
        config = {
            "modele_claude": "claude-opus-5-5",
            "ia_providers": {"claude": {"modele": "  "}},
        }
        assert cfg_module.modele_claude(config) == "claude-opus-5-5"

    def test_migration_modeles_obsoletes(self, tmp_path):
        fichier = tmp_path / "config.json"
        fichier.write_text(json.dumps({
            "modele_claude": "claude-sonnet-4-6",
            "ia_providers": {"claude": {"enabled": True, "api_key": "",
                                        "modele": "claude-haiku-4-5-20251001"}},
        }), encoding="utf-8")
        with patch.object(cfg_module, "CONFIG_FILE", fichier):
            config = charger_config()
        assert config["modele_claude"] == cfg_module.MODELE_CLAUDE_DEFAUT
        assert config["ia_providers"]["claude"]["modele"] == cfg_module.MODELE_CLAUDE_DEFAUT

    def test_modele_personnalise_conserve(self, tmp_path):
        fichier = tmp_path / "config.json"
        fichier.write_text(json.dumps({"modele_claude": "claude-opus-5-5"}),
                           encoding="utf-8")
        with patch.object(cfg_module, "CONFIG_FILE", fichier):
            config = charger_config()
        assert config["modele_claude"] == "claude-opus-5-5"


class TestSauvegarderDonnees:

    def _sources(self, tmp_path):
        data = tmp_path / "data"
        data.mkdir()
        files = []
        for name in ("employeurs.json", "traites.json", "previsionnels.json"):
            f = data / name
            f.write_text('{"x": 1}', encoding="utf-8")
            files.append(f)
        return files

    def test_copie_les_fichiers(self, tmp_path):
        sources = self._sources(tmp_path)
        dest = tmp_path / "sauvegardes"
        cible = cfg_module.sauvegarder_donnees(sources, dest)
        assert cible is not None and cible.parent == dest
        assert sorted(p.name for p in cible.iterdir()) == [
            "employeurs.json", "previsionnels.json", "traites.json"]
        assert (cible / "traites.json").read_text(encoding="utf-8") == '{"x": 1}'

    def test_fichier_absent_ignore(self, tmp_path):
        sources = self._sources(tmp_path)
        sources[0].unlink()
        cible = cfg_module.sauvegarder_donnees(sources, tmp_path / "s")
        assert sorted(p.name for p in cible.iterdir()) == [
            "previsionnels.json", "traites.json"]

    def test_rien_a_copier(self, tmp_path):
        dest = tmp_path / "s"
        assert cfg_module.sauvegarder_donnees([tmp_path / "absent.json"], dest) is None
        assert not dest.exists()

    def test_garde_les_10_plus_recentes(self, tmp_path):
        sources = self._sources(tmp_path)
        dest = tmp_path / "s"
        dest.mkdir()
        for jour in range(1, 13):
            (dest / f"2026-01-{jour:02d}_120000").mkdir()
        autre = dest / "notes perso"
        autre.mkdir()
        cible = cfg_module.sauvegarder_donnees(sources, dest, garder=10)
        restants = sorted(p.name for p in dest.iterdir() if p != autre)
        assert len(restants) == 10
        assert cible.name in restants
        assert "2026-01-01_120000" not in restants
        assert autre.exists()  # folders not created by the backup are left alone

    def test_meme_seconde_pas_d_ecrasement(self, tmp_path):
        sources = self._sources(tmp_path)
        dest = tmp_path / "s"
        a = cfg_module.sauvegarder_donnees(sources, dest)
        b = cfg_module.sauvegarder_donnees(sources, dest)
        assert a != b and a.exists() and b.exists()

    def test_jamais_config_ni_agenda(self):
        noms = {Path(p).name for p in cfg_module.fichiers_a_sauvegarder()}
        assert noms == {"employeurs.json", "traites.json", "previsionnels.json"}

    def test_erreur_ne_leve_pas(self, tmp_path):
        sources = self._sources(tmp_path)
        bloquant = tmp_path / "fichier"
        bloquant.write_text("x")
        # destination is a file, so mkdir fails: must be swallowed
        assert cfg_module.sauvegarder_donnees(sources, bloquant / "s") is None
