from unittest.mock import MagicMock, patch

from app.llm.generator import (
    _demande_langue_seule,
    _fusionner_extraits,
    _nettoyer_historique,
    _question_ambigue,
    _reformuler,
    repondre_question,
)
from app.schemas.scenario import DemandeQuestion, MessageHistorique


def _chunk(index: int, content: str = "contenu") -> dict:
    return {
        "source": "plan.docx",
        "chunk_index": index,
        "section": "Mesure",
        "content": content,
        "distance": 0.3,
    }


def test_question_ambigue_courte_ou_pronoms():
    assert _question_ambigue("Et son suppléant ?")
    assert _question_ambigue("Il est joignable ?")
    assert _question_ambigue("Qui est-il ?")
    assert not _question_ambigue(
        "Quel est le numéro du responsable de la mesure des travaux publics ?"
    )


def test_historique_limite_a_six_messages_et_contenu_tronque():
    history = [
        MessageHistorique(role="user", content=f"message {index} " + "x" * 500)
        for index in range(10)
    ]
    cleaned = _nettoyer_historique(history)

    assert len(cleaned) <= 6
    assert cleaned[-1]["content"].startswith("message 9")
    assert all(len(item["content"]) <= 400 for item in cleaned)


def test_reformulation_retombe_sur_la_question_originale_si_echec():
    history = [{"role": "user", "content": "Qui est le responsable de la santé ?"}]

    with patch("app.llm.generator.generate", side_effect=RuntimeError("ollama down")):
        assert _reformuler("Et son suppléant ?", history) == "Et son suppléant ?"

    with patch("app.llm.generator.generate", return_value=""):
        assert _reformuler("Et son suppléant ?", history) == "Et son suppléant ?"


def test_fusion_originale_et_reformulee_dedoublonne():
    merged = _fusionner_extraits(
        [[_chunk(0), _chunk(1)], [_chunk(1), _chunk(2)]],
        k=3,
    )

    assert [item["chunk_index"] for item in merged] == [1, 0, 2]


def test_repondre_question_passe_l_historique_au_chat():
    chunks = [_chunk(0, "Nom : اسم تجريبي ثالث | Mob : 0500000003")]
    demande = DemandeQuestion(
        question="Et son suppléant ?",
        history=[
            MessageHistorique(role="user", content="Qui est le responsable de la santé ?"),
            MessageHistorique(role="assistant", content="اسم تجريبي ثالث."),
        ],
    )

    with (
        patch("app.llm.generator._retrieve", return_value=chunks) as retrieve,
        patch(
            "app.llm.generator.generate",
            return_value="Qui est le suppléant du responsable de la mesure santé ?",
        ),
        patch("app.llm.generator.chat", return_value="Le suppléant est ...") as chat,
    ):
        resultat = repondre_question(MagicMock(), demande)

    assert resultat.reponse == "Le suppléant est ..."
    assert retrieve.call_count == 2  # question originale + question reformulée
    messages = chat.call_args.args[0]
    assert messages[0]["content"] == "Qui est le responsable de la santé ?"
    assert messages[-1]["role"] == "user"
    assert "Question : Et son suppléant ?" in messages[-1]["content"]


def test_demande_de_langue_ne_lance_pas_de_recherche():
    demande = DemandeQuestion(question="Réponds en arabe", history=[])

    with (
        patch("app.llm.generator._retrieve") as retrieve,
        patch("app.llm.generator.generate") as generate,
    ):
        resultat = repondre_question(MagicMock(), demande)

    retrieve.assert_not_called()
    generate.assert_not_called()
    assert resultat.reponse == "حسناً، سأجيب باللغة العربية."
    assert resultat.sources == []


def test_detection_demande_langue_seule():
    assert _demande_langue_seule("Réponds en arabe")
    assert _demande_langue_seule("Et en français ?")
    assert _demande_langue_seule("Peux-tu répondre en anglais ?")
    assert _demande_langue_seule("أجب بالعربية")
    assert not _demande_langue_seule(
        "Qui est le responsable de la santé ? Réponds en arabe."
    )
