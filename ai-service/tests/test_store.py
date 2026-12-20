from types import SimpleNamespace

import pytest

from app.rag import store
from app.rag.chunker import Chunk
from app.rag.store import _rrf_merge, replace_document


def test_refuse_un_nombre_incoherent_de_vecteurs():
    with pytest.raises(ValueError):
        replace_document(None, "doc.pdf", [Chunk(None, "a"), Chunk(None, "b")], [[0.1]])


def _row(index: int, distance: float) -> SimpleNamespace:
    return SimpleNamespace(
        source="doc.docx",
        owner_role="system",
        chunk_index=index,
        section=None,
        content=f"chunk {index}",
        distance=distance,
    )


def test_rrf_favorise_les_chunks_presents_dans_plusieurs_listes():
    fused = _rrf_merge(
        [
            ("vector", 1.0, [_row(0, 0.30), _row(1, 0.35)]),
            ("lexical", 1.0, [_row(1, 0.35), _row(2, 0.40)]),
            ("trigram", 1.0, [_row(2, 0.40)]),
        ],
        limit=10,
    )

    # Le chunk 1 est 2e en vecteur et 1er en lexical : il passe devant le 0.
    assert [item["chunk_index"] for item in fused[:3]] == [1, 2, 0]
    assert fused[0]["lexical"] is True


def test_fusion_desactivable_revient_a_une_recherche_vectorielle(monkeypatch):
    appels = []

    class FausseSession:
        def execute(self, stmt):
            appels.append(stmt)
            return [_row(0, 0.20), _row(1, 0.95)]

    monkeypatch.setattr(store, "HYBRID_ENABLED", False)
    monkeypatch.setattr(store, "embed", lambda texte: [0.0] * 8)

    resultats = store.search(FausseSession(), "mesure des travaux publics", k=2)

    assert len(appels) == 1  # une seule requête : les vecteurs
    assert [item["chunk_index"] for item in resultats] == [0]  # 0.95 filtre

