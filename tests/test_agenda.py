import pytest

from agenda import _a_tag_travail

TAGS = ["[taff]", "[Flo]"]


@pytest.mark.parametrize("titre", [
    "[taff] orchestre", "[Flo] regie antirouille",
    "[TAFF] orchestre", "[FLO] regie", "[Taff] vouivre",
    "[tafa] orchestre", "[tafff] orchestre", "[taf] orchestre", "[tfaf] orchestre",
    "[fol] regie", "[lfo] regie", "[fo] regie", "[floo] regie",
    "regie [flo]",
])
def test_tags_tolerants(titre):
    assert _a_tag_travail(titre, TAGS)


@pytest.mark.parametrize("titre", [
    "dentiste", "[perso] anniversaire", "florent chez le medecin",
    "[taxi] aeroport", "orchestre sans tag",
])
def test_evenements_perso_ignores(titre):
    assert not _a_tag_travail(titre, TAGS)


def test_sans_tags_configures_tout_passe():
    assert _a_tag_travail("dentiste", [])
