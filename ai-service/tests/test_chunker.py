from app.rag.chunker import split_text


def bloc(n: int) -> str:
    return " ".join(f"Phrase {n}-{i}." for i in range(30))


def test_respecte_la_taille_maximale():
    text = "\n\n".join(bloc(n) for n in range(8))
    chunks = split_text(text, max_chars=500, overlap=50)
    assert len(chunks) > 1
    assert all(len(chunk.text) <= 500 for chunk in chunks)


def test_conserve_le_titre_de_section():
    text = "# Procédure d'alerte\n\n" + bloc(1)
    chunks = split_text(text)
    assert chunks[0].section == "Procédure d'alerte"
    assert "Phrase 1-0." in chunks[0].text


def test_texte_vide():
    assert split_text("   \n\n  ") == []
