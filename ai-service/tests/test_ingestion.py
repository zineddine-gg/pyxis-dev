"""Découpage et pipeline d'ingestion (points 3 et 4 du cahier des charges)."""

from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from app.rag import ingestion

pytestmark = pytest.mark.phase1


def _bloc_texte(n: int) -> str:
    return " ".join(f"Phrase {n}-{i}." for i in range(40))


def test_un_bloc_row_devient_un_seul_chunk_jamais_coupe():
    section = "بطاقة رقم 09-08 : الموارد المسخرة من طرف مقياس الأشغال العمومية"
    ligne = (
        f"{section} | الاسم و اللقب: اسم تجريبي أول | "
        "المنصب في المقياس: مسؤول المقياس | الهاتف النقال: 0700000001"
    )
    chunks = ingestion.chunks_from_blocks(
        [{"type": "row", "text": ligne, "section": section, "source": "plan.docx"}],
        "plan.docx",
    )

    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.chunk_type == "row"
    assert chunk.measure_number == "09-08"
    # Le titre de la mesure est répété en tête du chunk.
    assert chunk.text.startswith(section)
    assert "مسؤول المقياس" in chunk.text
    assert "Synonymes bilingues" in chunk.text


def test_un_titre_de_mesure_sans_style_word_reste_attache_a_la_ligne():
    titre = "بطاقة رقم 09-08 : الموارد المسخرة من طرف مقياس الأشغال العمومية"
    blocs = [
        # Le convertisseur n'a pas reconnu le titre comme un style « Titre » :
        # la section du bloc row est encore l'ancienne section du document.
        {"type": "text", "text": titre, "section": "Ancienne section", "source": "plan.docx"},
        {
            "type": "row",
            "text": "الاسم و اللقب: اسم تجريبي أول | المنصب في المقياس: مسؤول المقياس",
            "section": "Ancienne section",
            "source": "plan.docx",
        },
    ]

    chunks = ingestion.chunks_from_blocks(blocs, "plan.docx")

    ligne = next(chunk for chunk in chunks if chunk.chunk_type == "row")
    assert ligne.section == titre
    assert ligne.text.startswith(titre)
    assert ligne.measure_number == "09-08"


def test_les_blocs_identiques_ne_sont_indexes_qu_une_fois():
    bloc = {
        "type": "row",
        "text": "الاسم و اللقب: اسم تجريبي أول | الهاتف النقال: 0700000001",
        "section": "بطاقة رقم 09-08 : الموارد المسخرة من طرف مقياس الأشغال العمومية",
        "source": "plan.docx",
    }

    chunks = ingestion.chunks_from_blocks([bloc, dict(bloc), dict(bloc)], "plan.docx")

    assert len(chunks) == 1


def test_le_texte_libre_est_decoupe_en_900_caracteres_avec_recouvrement():
    texte = "\n\n".join(_bloc_texte(n) for n in range(6))
    chunks = ingestion.chunks_from_blocks(
        [{"type": "text", "text": texte, "section": "Introduction", "source": "note.txt"}],
        "note.txt",
    )

    assert len(chunks) > 1
    assert all(chunk.chunk_type == "text" for chunk in chunks)
    assert all(len(chunk.text) <= 900 for chunk in chunks)
    assert all(chunk.section == "Introduction" for chunk in chunks)


def test_ingest_file_enchaine_normalisation_embeddings_et_sauvegarde(
    tmp_path, monkeypatch
):
    document = tmp_path / "plan.txt"
    document.write_text("Texte de test", encoding="utf-8")

    statuts = []
    sauvegardes = {}
    vecteurs = []

    monkeypatch.setattr(
        ingestion,
        "convert",
        lambda path: [
            {
                "type": "text",
                "text": "التكفـــل الطبي والنفسي",
                "section": "Santé",
                "source": "plan.txt",
            }
        ],
    )

    def faux_embeddings(textes):
        vecteurs.extend(textes)
        return [[0.1] * 1024 for _ in textes]

    monkeypatch.setattr(ingestion, "embed_many", faux_embeddings)

    @contextmanager
    def fausse_session():
        yield None

    monkeypatch.setattr(ingestion, "SessionLocal", fausse_session)
    monkeypatch.setattr(
        ingestion,
        "get_or_create_document",
        lambda *args, **kwargs: SimpleNamespace(id=42),
    )
    monkeypatch.setattr(
        ingestion,
        "set_document_status",
        lambda session, document_id, status, **kwargs: statuts.append(
            (document_id, status, kwargs)
        ),
    )
    monkeypatch.setattr(
        ingestion,
        "replace_document",
        lambda session, **kwargs: sauvegardes.update(kwargs),
    )

    resultat = ingestion.ingest_file(document, source="plan.txt", owner_role="citoyen")

    assert resultat["document_id"] == 42
    assert resultat["status"] == "pret"
    assert resultat["chunks_count"] == 1
    assert statuts[0][1] == "en_cours"
    assert statuts[-1][1] == "pret"
    # L'embedding reçoit le texte normalisé, le texte original reste sauvegardé.
    assert vecteurs == ["التكفل الطبي والنفسي"]
    assert sauvegardes["chunks"][0].text == "التكفـــل الطبي والنفسي"


def test_ingest_file_marque_le_document_en_erreur(tmp_path, monkeypatch):
    document = tmp_path / "illisible.pdf"
    document.write_bytes(b"pas un pdf")

    statuts = []

    @contextmanager
    def fausse_session():
        yield None

    monkeypatch.setattr(ingestion, "SessionLocal", fausse_session)
    monkeypatch.setattr(
        ingestion,
        "get_or_create_document",
        lambda *args, **kwargs: SimpleNamespace(id=7),
    )
    monkeypatch.setattr(
        ingestion,
        "set_document_status",
        lambda session, document_id, status, **kwargs: statuts.append(
            (document_id, status, kwargs)
        ),
    )
    monkeypatch.setattr(
        ingestion,
        "convert",
        lambda path: (_ for _ in ()).throw(RuntimeError("PDF illisible")),
    )

    with pytest.raises(RuntimeError, match="PDF illisible"):
        ingestion.ingest_file(document, source="illisible.pdf", owner_role="citoyen")

    assert statuts[-1][1] == "erreur"
    assert statuts[-1][2]["error"] == "PDF illisible"
