from unittest.mock import MagicMock, patch

from app.llm.generator import MESSAGE_REFUS_DOCUMENTS, repondre_question
from app.schemas.scenario import DemandeQuestion, PassageRetrouve, ReponseQuestion


def test_schema_reponse_question_avec_passages():
    passage = PassageRetrouve(
        source="plan_inondation.pdf",
        section="Section 1",
        texte="Consignes de sécurité en cas de montée des eaux.",
        distance=0.15,
    )
    reponse = ReponseQuestion(
        reponse="Voici la consigne.",
        sources=["plan_inondation.pdf"],
        passages=[passage],
    )
    assert len(reponse.passages) == 1
    assert reponse.passages[0].source == "plan_inondation.pdf"
    assert reponse.passages[0].distance == 0.15


def test_repondre_question_refus_si_aucun_extrait():
    session = MagicMock()
    with patch("app.llm.generator._retrieve", return_value=[]):
        demande = DemandeQuestion(question="Quelle est la météo sur Mars ?")
        resultat = repondre_question(session, demande)
        assert resultat.reponse == MESSAGE_REFUS_DOCUMENTS
        assert resultat.sources == []
        assert resultat.passages == []


def test_repondre_question_avec_extraits():
    session = MagicMock()
    faux_chunks = [
        {
            "source": "doc1.pdf",
            "chunk_index": 0,
            "section": "Alerte",
            "content": "Contenu important d'alerte",
            "distance": 0.12,
        }
    ]
    with (
        patch("app.llm.generator._retrieve", return_value=faux_chunks),
        patch("app.llm.generator.generate", return_value="Réponse officielle basée sur doc1."),
    ):
        demande = DemandeQuestion(question="Comment lancer l'alerte ?")
        resultat = repondre_question(session, demande)
        assert resultat.reponse == "Réponse officielle basée sur doc1."
        assert len(resultat.passages) == 1
        assert resultat.passages[0].texte == "Contenu important d'alerte"
        assert resultat.passages[0].distance == 0.12


def test_prompt_systeme_interdit_information_non_fournie_si_extrait_la_contient():
    session = MagicMock()
    faux_chunks = [{"source": "doc1.pdf", "chunk_index": 0, "section": "A", "content": "C", "distance": 0.2}]
    with (
        patch("app.llm.generator._retrieve", return_value=faux_chunks),
        patch("app.llm.generator.generate", return_value="Réponse.") as generation,
    ):
        repondre_question(session, DemandeQuestion(question="Qui est le responsable ?"))

    system = generation.call_args.kwargs["system"].lower()
    assert "uniquement les informations contenues dans les extraits" in system
    assert "recopie-le exactement" in system
    assert "information non fournie" in system
    assert "seulement si aucun extrait" in system
    # Règle « même extrait » : aucun nom déduit d'une autre ligne/mesure.
    assert "même extrait que le titre de la mesure" in system
    assert "je n'ai pas trouvé le responsable de cette mesure" in system
    assert "dans la langue de la question" in system


def test_refus_responsable_introuvable_conserve_la_formulation_dediee():
    session = MagicMock()
    faux_chunks = [{"source": "doc1.pdf", "chunk_index": 0, "section": "A", "content": "C", "distance": 0.2}]
    with (
        patch("app.llm.generator._retrieve", return_value=faux_chunks),
        patch(
            "app.llm.generator.generate",
            return_value="Je n'ai pas trouvé le responsable de cette mesure.",
        ),
    ):
        resultat = repondre_question(
            session,
            DemandeQuestion(question="Qui est le responsable de la mesure des récifs coralliens ?"),
        )

    assert resultat.reponse == "Je n'ai pas trouvé le responsable de cette mesure."
    assert resultat.sources == []
    assert resultat.passages == []


def test_question_avec_demande_de_langue_ajoute_une_consigne_sans_recherche_speciale():
    session = MagicMock()
    faux_chunks = [{"source": "doc1.pdf", "chunk_index": 0, "section": "A", "content": "C", "distance": 0.2}]
    with (
        patch("app.llm.generator._retrieve", return_value=faux_chunks),
        patch("app.llm.generator.generate", return_value="Réponse.") as generation,
    ):
        repondre_question(
            session,
            DemandeQuestion(question="Qui est le responsable de la santé ? Réponds en arabe."),
        )

    prompt = generation.call_args.args[0]
    assert "Réponds en arabe." in prompt


def test_repondre_question_normalise_refus_si_ia_ne_trouve_pas():
    session = MagicMock()
    faux_chunks = [{"source": "doc1.pdf", "chunk_index": 0, "section": "A", "content": "C", "distance": 0.35}]
    with (
        patch("app.llm.generator._retrieve", return_value=faux_chunks),
        patch("app.llm.generator.generate", return_value="Je n'ai pas trouvé d'information sur ce sujet."),
    ):
        demande = DemandeQuestion(question="Quelle est la météo sur Mars ?")
        resultat = repondre_question(session, demande)
        assert resultat.reponse == MESSAGE_REFUS_DOCUMENTS
        assert resultat.sources == []
        assert resultat.passages == []

