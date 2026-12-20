"""Phase 1 — tests automatisés hors ligne de l'assistant IA (Sprint 5).

Périmètre couvert :
- exactitude : intégrité du jeu de référence et restitution fidèle de la
  réponse attendue avec les sources retrouvées ;
- sources : traçabilité obligatoire, unicité, tri et absence de source sur un
  refus ;
- hors documents : refus strict RG05, quelle que soit la formulation produite
  par le modèle ;
- aucune requête vers Internet : analyse statique, configuration locale et
  absence de repli vers un service cloud ;
- temps de réponse : instrument de mesure P95 et budget de latence.

Ces tests ne sollicitent ni Ollama, ni PostgreSQL/pgvector, ni Internet. La
recette sur le service réellement déployé est dans
``test_ia_sprint5_recette.py`` (phase 2).
"""

import importlib.util
import json
from pathlib import Path
from urllib.parse import urlparse
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import LLM_CONCURRENCY, LLM_TIMEOUT, OLLAMA_HOST
from app.core.db import get_db
from app.llm.client import LLMError, generate
from app.llm.generator import MESSAGE_REFUS_DOCUMENTS, _message_refus, repondre_question
from app.schemas.scenario import (
    DemandeQuestion,
    PassageRetrouve,
    ReponseQuestion,
)

RACINE_PROJET = Path(__file__).resolve().parents[2]
RACINE_AI = Path(__file__).resolve().parents[1]

with open(RACINE_PROJET / "questions_benchmark.json", encoding="utf-8") as _f:
    QUESTIONS = json.load(_f)["questions"]

QUESTIONS_IN_CORPUS = [q for q in QUESTIONS if q["type"] == "in_corpus"]
QUESTIONS_HORS_CORPUS = [q for q in QUESTIONS if q["type"] == "out_of_corpus"]


def _charger_eval_ia():
    """Charge le script de benchmark racine sans l'exécuter."""
    chemin = RACINE_PROJET / "eval_ia.py"
    spec = importlib.util.spec_from_file_location("eval_ia", chemin)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _extraits(source: str = "plan_inondation.pdf", nombre: int = 2) -> list[dict]:
    return [
        {
            "source": source,
            "chunk_index": i,
            "section": f"Section {i}",
            "content": f"Consigne ORSEC numéro {i}.",
            "distance": 0.10 + i / 100,
        }
        for i in range(nombre)
    ]


def _demande(question: str = "Que faire en cas de crue soudaine ?") -> DemandeQuestion:
    return DemandeQuestion(question=question)


# ---------------------------------------------------------------------------
# Exactitude
# ---------------------------------------------------------------------------


@pytest.mark.phase1
class TestExactitude:
    def test_jeu_de_reference_complet_et_etiquete(self):
        assert len(QUESTIONS) == 43
        assert len(QUESTIONS_IN_CORPUS) == 30
        assert len(QUESTIONS_HORS_CORPUS) == 13
        assert len({q["id"] for q in QUESTIONS}) == 43

        for question in QUESTIONS_IN_CORPUS:
            assert question["reponse_attendue"].strip()
            assert question["sources_attendues"], question["id"]

        for question in QUESTIONS_HORS_CORPUS:
            assert (
                question["reponse_attendue"].startswith("Refus strict")
                or "pas trouvé" in question["reponse_attendue"]
                or "لم أجد" in question["reponse_attendue"]
            ), question["id"]
            assert question["sources_attendues"] == []

    @pytest.mark.parametrize("question_id", [1, 2, 3, 4, 5, 6])
    def test_reponse_attendue_restituee_avec_ses_sources(self, question_id):
        """La chaîne RAG ne doit ni tronquer ni réécrire la réponse du modèle."""
        question = next(q for q in QUESTIONS_IN_CORPUS if q["id"] == question_id)
        source = question["sources_attendues"][0]
        extraits = _extraits(source=source, nombre=1)

        with (
            patch("app.llm.generator._retrieve", return_value=extraits),
            patch(
                "app.llm.generator.generate",
                return_value=question["reponse_attendue"],
            ),
        ):
            resultat = repondre_question(MagicMock(), _demande(question["question"]))

        assert resultat.reponse == question["reponse_attendue"]
        assert resultat.sources == [f"{source} §0"]

    def test_reponse_vide_du_modele_n_est_pas_consideree_comme_valide(self):
        """Une réponse vide doit être transformée en refus explicite."""
        with (
            patch("app.llm.generator._retrieve", return_value=_extraits()),
            patch("app.llm.generator.generate", return_value=""),
        ):
            resultat = repondre_question(MagicMock(), _demande())

        assert resultat.reponse == MESSAGE_REFUS_DOCUMENTS
        assert resultat.sources == []


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------


@pytest.mark.phase1
class TestSources:
    def test_sources_triees_uniques_et_limitees_aux_extraits(self):
        extraits = [
            {"source": "plan.pdf", "chunk_index": 2, "section": None,
             "content": "C2", "distance": 0.2},
            {"source": "plan.pdf", "chunk_index": 1, "section": None,
             "content": "C1", "distance": 0.1},
            {"source": "decret.pdf", "chunk_index": 0, "section": None,
             "content": "D0", "distance": 0.3},
        ]
        with (
            patch("app.llm.generator._retrieve", return_value=extraits),
            patch("app.llm.generator.generate", return_value="Réponse fondée."),
        ):
            resultat = repondre_question(MagicMock(), _demande())

        assert resultat.sources == ["decret.pdf §0", "plan.pdf §1", "plan.pdf §2"]
        assert len(resultat.passages) == 3
        assert all(
            p.source in {"plan.pdf", "decret.pdf"} for p in resultat.passages
        )

    def test_chaque_passage_conserve_section_texte_et_distance(self):
        extraits = _extraits(nombre=1)
        with (
            patch("app.llm.generator._retrieve", return_value=extraits),
            patch("app.llm.generator.generate", return_value="Réponse."),
        ):
            resultat = repondre_question(MagicMock(), _demande())

        passage = resultat.passages[0]
        assert isinstance(passage, PassageRetrouve)
        assert passage.source == "plan_inondation.pdf"
        assert passage.section == "Section 0"
        assert passage.texte == "Consigne ORSEC numéro 0."
        assert passage.distance == 0.10

    def test_refus_ne_conserve_aucune_source(self):
        with (
            patch("app.llm.generator._retrieve", return_value=_extraits()),
            patch("app.llm.generator.generate", return_value="REFUS"),
        ):
            resultat = repondre_question(MagicMock(), _demande("Quelle est la météo sur Mars ?"))

        assert resultat.reponse == MESSAGE_REFUS_DOCUMENTS
        assert resultat.sources == []
        assert resultat.passages == []

    def test_contrat_http_expose_sources_et_passages(self):
        app = FastAPI()
        from app.api import assistant as api_assistant

        app.include_router(api_assistant.router)
        app.dependency_overrides[get_db] = lambda: MagicMock()
        client = TestClient(app)

        reponse = ReponseQuestion(
            reponse="Montez sur les hauteurs.",
            sources=["plan.pdf §0"],
            passages=[
                PassageRetrouve(
                    source="plan.pdf", section="Sécurité", texte="Évacuez.", distance=0.1
                )
            ],
        )
        with patch("app.api.assistant.repondre_question", return_value=reponse):
            res = client.post("/ask", json={"question": "Que faire en cas de crue ?"})

        assert res.status_code == 200
        data = res.json()
        assert data["sources"] == ["plan.pdf §0"]
        assert data["passages"][0]["section"] == "Sécurité"


# ---------------------------------------------------------------------------
# Hors documents — règle RG05
# ---------------------------------------------------------------------------


@pytest.mark.phase1
class TestHorsDocuments:
    def test_aucun_extrait_pertinent_renvoie_le_refus_exact(self):
        with patch("app.llm.generator._retrieve", return_value=[]):
            resultat = repondre_question(
                MagicMock(), _demande("Quelle est la recette du couscous ?")
            )

        assert resultat.reponse == MESSAGE_REFUS_DOCUMENTS
        assert resultat.sources == []
        assert resultat.passages == []

    @pytest.mark.parametrize(
        "sortie_modele",
        [
            "REFUS",
            "refus",
            "Je n'ai pas trouvé d'information sur ce sujet.",
            "Les extraits ne permettent pas de répondre à cette question.",
            "Cette information n'est pas mentionnée dans les documents.",
            "Je ne peux pas répondre avec les documents fournis.",
            "Désolé, aucun élément du corpus ne traite ce point.",
            "La météo sur Mars est ensoleillée aujourd'hui.",
        ],
    )
    def test_refus_strict_quelle_que_soit_la_formulation(self, sortie_modele):
        with (
            patch("app.llm.generator._retrieve", return_value=_extraits()),
            patch("app.llm.generator.generate", return_value=sortie_modele),
        ):
            resultat = repondre_question(
                MagicMock(), _demande("Quelle est la météo sur Mars ?")
            )

        assert resultat.reponse == MESSAGE_REFUS_DOCUMENTS
        assert resultat.sources == []
        assert resultat.passages == []

    def test_les_questions_hors_corpus_ne_produisent_jamais_de_source(self):
        """Toutes les questions hors corpus aboutissent à un refus vide de source."""
        for question in QUESTIONS_HORS_CORPUS:
            with (
                patch("app.llm.generator._retrieve", return_value=_extraits()),
                patch(
                    "app.llm.generator.generate",
                    return_value="Je ne peux pas répondre : sujet absent des documents.",
                ),
            ):
                resultat = repondre_question(MagicMock(), _demande(question["question"]))

            assert resultat.reponse == _message_refus(question["question"]), question["id"]
            assert resultat.sources == [], question["id"]

    def test_le_prompt_systeme_impose_le_refus_et_l_usage_des_extraits(self):
        with (
            patch("app.llm.generator._retrieve", return_value=_extraits()),
            patch("app.llm.generator.generate", return_value="Réponse.") as generation,
        ):
            repondre_question(MagicMock(), _demande())

        kwargs = generation.call_args.kwargs
        assert "uniquement les informations contenues dans les extraits" in kwargs["system"]
        assert "REFUS" in kwargs["system"]
        assert kwargs["temperature"] == 0.0


# ---------------------------------------------------------------------------
# Aucune requête vers Internet
# ---------------------------------------------------------------------------


@pytest.mark.phase1
class TestAucuneRequeteInternet:
    MOTIFS_INTERDITS = (
        "import openai",
        "from openai",
        "import anthropic",
        "from anthropic",
        "google.generativeai",
        "api.openai.com",
        "api.anthropic.com",
        "generativelanguage.googleapis.com",
        "huggingface.co",
        "api.cohere.ai",
        "api.mistral.ai",
    )

    def test_aucun_sdk_ni_domaine_cloud_dans_le_code(self):
        fichiers = list((RACINE_AI / "app").rglob("*.py")) + list(
            (RACINE_AI / "scripts").rglob("*.py")
        )
        for fichier in fichiers:
            contenu = fichier.read_text(encoding="utf-8").lower()
            for motif in self.MOTIFS_INTERDITS:
                assert motif not in contenu, f"{motif} trouvé dans {fichier}"

    def test_requirements_sans_sdk_cloud(self):
        contenu = (RACINE_AI / "requirements.txt").read_text(encoding="utf-8").lower()
        for paquet in (
            "openai",
            "anthropic",
            "google-generativeai",
            "cohere",
            "mistralai",
            "huggingface",
        ):
            assert paquet not in contenu, f"SDK cloud déclaré : {paquet}"

    def test_ollama_est_configure_sur_un_hote_local(self):
        hote = urlparse(OLLAMA_HOST).hostname
        assert hote in {"localhost", "127.0.0.1", "::1", "ollama"}

    def test_cycle_de_question_sans_connexion_externe(self, reseau_local_uniquement):
        with (
            patch("app.llm.generator._retrieve", return_value=_extraits()),
            patch("app.llm.generator.generate", return_value="Réponse locale."),
        ):
            repondre_question(MagicMock(), _demande())

        assert all(
            h in {"localhost", "127.0.0.1", "::1", "ollama"}
            or h.startswith("127.")
            for h in reseau_local_uniquement
        )

    def test_panne_ollama_ne_declenche_aucun_repli_cloud(self):
        with patch("app.llm.client._client") as client_ollama:
            client_ollama.generate.side_effect = ConnectionError("connexion refusée")
            with pytest.raises(LLMError):
                generate("Question ORSEC")
            client_ollama.generate.assert_called_once()

    def test_api_renvoie_503_si_le_service_local_est_indisponible(self):
        app = FastAPI()
        from app.api import assistant as api_assistant

        app.include_router(api_assistant.router)
        app.dependency_overrides[get_db] = lambda: MagicMock()
        client = TestClient(app)

        with patch(
            "app.api.assistant.repondre_question",
            side_effect=LLMError("Ollama injoignable"),
        ):
            res = client.post("/ask", json={"question": "Que faire en cas de crue ?"})

        assert res.status_code == 503
        assert "Ollama injoignable" in res.json()["detail"]


# ---------------------------------------------------------------------------
# Temps de réponse
# ---------------------------------------------------------------------------


@pytest.mark.phase1
class TestTempsDeReponse:
    def test_instrument_p95_de_l_evaluation_est_fiable(self):
        eval_ia = _charger_eval_ia()
        assert eval_ia._percentile([], 95) == 0.0
        assert eval_ia._percentile([100.0], 95) == 100.0
        assert eval_ia._percentile([i for i in range(1, 101)], 95) == pytest.approx(95.05)

    def test_cible_p95_est_bien_de_20_secondes(self):
        # La cible est écrite dans le rapport produit par run_benchmark_assistant.
        source = (RACINE_PROJET / "eval_ia.py").read_text(encoding="utf-8")
        assert '"cible_p95_ms": 20000.0' in source
        assert "p95 <= 20000.0" in source

    def test_budget_de_temps_et_de_concurrence_borne(self):
        assert 0 < LLM_TIMEOUT <= 300
        assert 1 <= LLM_CONCURRENCY <= 4

    def test_surcout_de_la_chaine_hors_modele_reste_faible(self):
        """Hors inférence, l'assemblage des passages doit rester négligeable."""
        import time

        debut = time.perf_counter()
        with (
            patch("app.llm.generator._retrieve", return_value=_extraits(nombre=6)),
            patch("app.llm.generator.generate", return_value="Réponse locale."),
        ):
            repondre_question(MagicMock(), _demande())
        duree = time.perf_counter() - debut

        assert duree < 1.0
