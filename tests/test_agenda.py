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


def test_heures_type_employeur_insensible_a_la_casse():
    from agenda import heures_type_employeur
    table = {"LR GROUP": "7", "APT MUSIQUE & DEVELOPPEMENT": 10}
    assert heures_type_employeur("lr group", table) == "7"
    assert heures_type_employeur("APT MUSIQUE & DEVELOPPEMENT", table) == "10"
    assert heures_type_employeur("AUTRE", table) == ""
    assert heures_type_employeur("LR GROUP", None) == ""


def test_import_priorite_liaison_puis_employeur_puis_duree(monkeypatch):
    import agenda
    ics = """BEGIN:VCALENDAR
BEGIN:VEVENT
UID:1
SUMMARY:[taff] LR Group concert
DTSTART:20991020T140000
DTEND:20991020T160000
END:VEVENT
BEGIN:VEVENT
UID:2
SUMMARY:[TAFA] orchestre
DTSTART:20991021T140000
DTEND:20991021T160000
END:VEVENT
END:VCALENDAR"""
    ajoutes = []
    monkeypatch.setattr(agenda, "telecharger_ics", lambda url: ics)
    monkeypatch.setattr(agenda, "charger_previsionnels", lambda: [])
    monkeypatch.setattr(agenda, "ajouter_previsionnel",
                        lambda c: ajoutes.append(c) or [])
    cfg = {"url_ics": "x", "tags_travail": ["[taff]"],
           "liaisons": [
               {"mot_cle": "lr group", "employeur": "LR GROUP", "type": "AEM"},
               {"mot_cle": "orchestre", "employeur": "MUZIK EVENT", "type": "AEM"}],
           "heures_employeurs": {"LR GROUP": "7"}}
    agenda.importer_evenements(cfg)
    par_emp = {c["employeur"]: c["heures"] for c in ajoutes}
    assert par_emp["LR GROUP"] == "7"          # heures type de l'employeur
    assert par_emp["MUZIK EVENT"] == "2.0"     # durée de l'évènement (repli)
