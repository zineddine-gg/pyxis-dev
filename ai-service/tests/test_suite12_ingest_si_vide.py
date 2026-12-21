"""Suite 12, tâche 94 : ``python -m scripts.ingest --si-vide`` (service « ia-textes » de docker-compose.yml) n'indexe
les textes officiels qu'une fois ; sans l'option, l'indexation se fait comme avant. Hors ligne : base et modèle
remplacés par des doublures."""

import pytest

import scripts.ingest as ingest

pytestmark = pytest.mark.phase1


@pytest.fixture
def doublures(monkeypatch, tmp_path):
    (tmp_path / "Loi_essai.txt").write_text("Article 1. Texte d'essai.", encoding="utf-8")
    appels = []
    monkeypatch.setattr(ingest, "CORPUS_DIR", tmp_path)
    monkeypatch.setattr(ingest, "init_db", lambda: None)
    monkeypatch.setattr(ingest, "ingest_file", lambda path, **k: appels.append(path.name) or {"chunks_count": 1})

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(ingest, "SessionLocal", Session)
    monkeypatch.setattr(ingest, "prune_missing", lambda session, seen: 0)
    return appels


def test_si_vide_ne_refait_rien_quand_les_textes_sont_la(doublures, monkeypatch, capsys):
    monkeypatch.setattr(ingest, "textes_officiels_indexes", lambda: 42)
    assert ingest.main(["--si-vide"]) == 0
    assert doublures == []
    assert "déjà indexés (42 morceaux)" in capsys.readouterr().out


def test_si_vide_indexe_une_base_vide(doublures, monkeypatch):
    monkeypatch.setattr(ingest, "textes_officiels_indexes", lambda: 0)
    assert ingest.main(["--si-vide"]) == 0
    assert doublures == ["Loi_essai.txt"]


def test_sans_option_indexe_toujours(doublures, monkeypatch):
    monkeypatch.setattr(ingest, "textes_officiels_indexes", lambda: pytest.fail("ne doit pas être appelé"))
    assert ingest.main([]) == 0
    assert doublures == ["Loi_essai.txt"]
