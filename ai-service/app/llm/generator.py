"""Generate a playable scenario from the corpus: plan first, then one call per phase."""

import logging
import re

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import HYBRID_RRF_K, RETRIEVAL_K
from app.llm.client import LLMError, chat, chat_stream, generate, generate_stream
from app.rag import textes_cadm
from app.rag.store import a_des_depots, search
from app.schemas.scenario import (
    DemandeQuestion,
    PassageRetrouve,
    Phase,
    PlanScenario,
    ReponseQuestion,
    ScenarioJeu,
)

log = logging.getLogger("cadm.assistant")

PLAN_PROMPT = """Tu es formateur en gestion de crise ORSEC. Tu conçois le plan d'un scénario \
pédagogique interactif sur le thème : « {theme} ».

Extraits des documents de référence :
{contexte}

Règles :
- le scénario comporte 4 à 6 phases, dans un ordre logique de crise (alerte, évaluation, décision, action, retour d'expérience) ;
- chaque phase fait progresser la situation ;
- reste strictement fidèle aux extraits, n'invente pas de procédure ;
- écris en français.

Réponds uniquement par un objet JSON de cette forme :
{{"titre": "...", "objectif_pedagogique": "...", "contexte": "...", "roles": ["..."], "titres_phases": ["..."]}}"""

PHASE_PROMPT = """Tu es formateur en gestion de crise ORSEC. Scénario : « {titre} ».
Objectif pédagogique : {objectif}
Rôles : {roles}

Tu écris la phase {numero}/{total} : « {titre_phase} ».
Ce qui s'est déjà passé :
{historique}

Extraits des documents de référence :
{contexte}

Règles :
- 3 ou 4 choix, dont exactement un correct ;
- "consequence" explique pédagogiquement pourquoi le choix est bon ou mauvais ;
- "source" doit recopier EXACTEMENT une étiquette d'extrait, sans crochets ni préfixe, parmi : {autorisees}
- reste fidèle aux extraits, écris en français.

Réponds uniquement par un objet JSON de cette forme :
{{"titre": "...", "situation": "...", "question": "...", "choix": [{{"texte": "...", "correct": true, "consequence": "...", "source": "..."}}]}}"""

QA_SYSTEM_PROMPT = """Tu es l'assistant officiel de gestion de crise ORSEC de la plateforme CADM.
Règles strictes :
1. Réponds en utilisant uniquement les informations contenues dans les extraits fournis (français, arabe ou anglais). N'invente jamais de chiffres, de délais, de procédures ou de noms absents des textes.
2. Les extraits sont la seule source de vérité. Si un extrait contient un nom, une fonction, un numéro de téléphone, une unité ou une mesure, recopie-le exactement, dans sa langue d'origine, sans le traduire ni le reformuler, et sans ajouter de titre (M., Mme, السيد). N'écris jamais « information non fournie » quand l'information figure dans un extrait.
3. Pour le responsable ou le suppléant d'une mesure : un nom, une fonction ou un numéro ne peut être donné que s'il figure dans le même extrait que le titre de la mesure demandée, ou que la ligne/le champ qui désigne explicitement cette mesure (par exemple « المقياس: ... » ou « مقاييس التدخل: ... »). Ne déduis jamais un nom, une fonction ou un numéro depuis un autre extrait, même s'il appartient au même document ou à une mesure voisine. Si le même extrait ne contient pas cette information, réponds exactement : « Je n'ai pas trouvé le responsable de cette mesure » (en arabe : « لم أجد مسؤول هذا الإجراء »).
4. Privilégie la section qui correspond à la mesure demandée ; « مسؤول فرع ... », « المسؤول العملي », « أمانة ... » et « المداوم ... » désignent des fonctions secondaires et ne remplacent pas le responsable principal.
5. Rédige une réponse claire, structurée (avec des points si utile), naturelle et sans fautes d'orthographe.
6. Ne cite jamais de numéros techniques internes (comme « extrait 0 » ou « § ») dans ta réponse.
7. Réponds dans la langue de la question, sauf demande explicite d'une autre langue.
8. Si et seulement si aucun extrait n'est pertinent pour répondre, réponds exactement : REFUS (ou رَفْض si la question est en arabe). N'utilise REFUS que lorsque les extraits ne contiennent réellement pas l'information demandée."""

QA_USER_PROMPT = """Extraits :
{contexte}

Question : {question}
{consigne_langue}
Réponse :"""



def _label(chunk: dict) -> str:
    return f"{chunk['source']} §{chunk['chunk_index']}"


def _contexte(chunks: list[dict]) -> str:
    return "\n\n".join(
        f"Étiquette : {_label(chunk)}\nSection : {chunk['section'] or 'sans section'}\n{chunk['content']}"
        for chunk in chunks
    )


QA_LONGUEUR = 400  # longueur d'une réponse, comme dans la mesure du 25/12


# --- Conversation memory -------------------------------------------------
# The browser only sends the last few turns. The server truncates them again
# so a long pasted answer cannot dominate the context or the latency.
HISTORY_MAX_MESSAGES = 6
HISTORY_MAX_CHARS = 400
HISTORY_TOTAL_CHARS = 1600

REFORMULATION_PROMPT = """Tu reformules une question de suivi en une question autonome, \
dans la même langue que cette question. Tu ne réponds jamais à la question et tu n'ajoutes \
aucune information absente de l'historique.

Historique :
{historique}

Question de suivi : {question}

Question autonome :"""

_LANG_WORDS = {
    "ar": ("arabe", "arabic", "العربية", "بالعربية", "عربي", "عربية"),
    "fr": ("français", "francais", "french", "الفرنسية", "بالفرنسية", "فرنسية"),
    "en": ("anglais", "english", "الإنجليزية", "بالإنجليزية", "انجليزي", "إنجليزي"),
}
_LANG_LABEL = {"ar": "arabe", "fr": "français", "en": "anglais"}
_LANG_ACK = {
    "ar": "حسناً، سأجيب باللغة العربية.",
    "fr": "D'accord, je répondrai en français.",
    "en": "Okay, I will answer in English.",
}
_LANG_NOISE = {
    "fr": {
        "peux", "tu", "pouvez", "vous", "me", "moi", "merci", "de", "s", "il", "te",
        "plait", "plaît", "réponds", "reponds", "répondre", "repondre", "répondez",
        "repondez", "réponse", "reponse", "en", "in", "le", "la", "les", "et", "langue",
        "language", "please", "can", "could", "you", "answer", "respond", "the", "svp",
    },
    "ar": {
        "من", "فضلك", "لو", "سمحت", "باللغة", "ب", "اللغة", "أجب", "جاوب", "رجاء", "هل",
        "يمكنك", "أن", "تجيب", "اجيب",
    },
}
_AMBIGUOUS_STARTS = (
    "et ", "et-", "ou ", "mais ", "alors ", "puis ", "donc ",
    "il ", "elle ", "ils ", "elles ", "ce ", "c'", "cela ", "ça ",
    "celui ", "celle ", "ceux ", "celles ", "y ", "en ", "le ", "la ", "les ",
    "lui ", "leur ", "leurs ", "son ", "sa ", "ses ",
    "هو ", "هي ", "هم ", "هن ", "هذا ", "هذه ", "ذلك ", "تلك ", "هؤلاء ",
    "و ", "ثم ", "لكن ", "أيضا ", "ايضا ",
)


def _nettoyer_historique(history) -> list[dict]:
    """Keep at most 6 turns, 400 chars each and a bounded total size."""
    items: list[dict] = []
    for message in list(history or [])[-HISTORY_MAX_MESSAGES:]:
        if isinstance(message, dict):
            role, content = message.get("role"), message.get("content")
        else:
            role, content = getattr(message, "role", None), getattr(message, "content", "")
        if role not in ("user", "assistant"):
            continue
        content = " ".join(str(content or "").split())
        if not content:
            continue
        items.append({"role": role, "content": content[:HISTORY_MAX_CHARS]})

    while len(items) > 1 and sum(len(item["content"]) for item in items) > HISTORY_TOTAL_CHARS:
        items.pop(0)
    return items


_FOLLOWUP_PRONOUNS = {
    "il", "elle", "ils", "elles", "lui", "leur", "leurs", "son", "sa", "ses",
    "celui", "celle", "ceux", "celles", "cela", "ça", "aussi", "même", "meme",
    "هو", "هي", "هم", "هن", "ذلك", "تلك", "هؤلاء", "أيضا", "ايضا",
}


def _question_ambigue(question: str) -> bool:
    """Only short/pronoun/conjunction follow-ups trigger a second LLM rewrite."""
    text = question.strip()
    words = text.split()
    if len(words) <= 3:
        return True
    low = text.lower().lstrip("«\"' ")
    if any(low.startswith(start) for start in _AMBIGUOUS_STARTS):
        return True
    tokens = re.findall(r"[\w\u0600-\u06FF]+", low)
    if any(tok in _FOLLOWUP_PRONOUNS for tok in tokens):
        return True
    return False


_PHONE_RE = re.compile(r"(?:0|\+213)[\s.-]?(?:\d[\s.-]?){8,9}")


def _verifier_numeros_dans_extraits(reponse: str, chunks: list[dict]) -> str:
    """Prevent hallucinated phone numbers not present anywhere in retrieved chunks."""
    if not reponse or not chunks:
        return reponse
    corpus_digits = re.sub(r"\D+", "", " ".join(c.get("content", "") for c in chunks))

    def _check(match: re.Match) -> str:
        raw = match.group(0)
        digits = re.sub(r"\D+", "", raw)
        if digits.startswith("213") and len(digits) >= 11:
            local = "0" + digits[3:]
            if digits in corpus_digits or local in corpus_digits:
                return raw
        elif digits in corpus_digits:
            return raw
        return "[numéro non vérifié]"

    return _PHONE_RE.sub(_check, reponse)


def _reformuler(question: str, history: list[dict]) -> str:
    """Rewrite a follow-up as a standalone question, same language, no answer."""
    historique = "\n".join(
        f"{'Utilisateur' if item['role'] == 'user' else 'Assistant'} : {item['content']}"
        for item in history
    )
    try:
        candidate = generate(
            REFORMULATION_PROMPT.format(historique=historique, question=question),
            temperature=0.0,
            num_predict=100,
        )
    except Exception:
        return question

    candidate = (candidate or "").strip().strip("\"'«»")
    lines = candidate.splitlines()
    candidate = lines[0].strip() if lines else ""
    for prefix in ("Question autonome :", "Question :", "السؤال :", "السؤال:"):
        if candidate.lower().startswith(prefix.lower()):
            candidate = candidate[len(prefix):].strip()
    if (
        not candidate
        or len(candidate) < 2
        or len(candidate) > 300
        or candidate.strip() == question.strip()
        or "refus" in candidate.lower()
        or "رفض" in candidate
    ):
        return question
    return candidate


def _langue_demandee(text: str) -> str | None:
    low = text.lower()
    for lang, words in _LANG_WORDS.items():
        if any(word in low for word in words):
            return lang
    return None


def _consigne_langue(question: str) -> str:
    lang = _langue_demandee(question)
    if lang == "ar":
        return "\nأجب باللغة العربية الفصحى بوضوح ودقة.\n"
    if lang == "fr":
        return "\nRéponds en français de manière claire et structurée.\n"
    if lang == "en":
        return "\nAnswer clearly and accurately in English.\n"
    if re.search(r"[\u0600-\u06FF]", question):
        return "\nأجب باللغة العربية الفصحى بوضوح ودقة.\n"
    return "\nRéponds en français de manière claire et structurée.\n"


def _demande_langue_seule(question: str) -> bool:
    """True for « réponds en arabe », « et en français ? »... (no real question)."""
    lang = _langue_demandee(question)
    if lang is None:
        return False
    residual = question.lower()
    for words in _LANG_WORDS.values():
        for word in words:
            residual = residual.replace(word, " ")
    tokens = re.findall(r"[\w\u0600-\u06FF]+", residual)
    noise = _LANG_NOISE["fr"] | _LANG_NOISE["ar"]
    return not [token for token in tokens if token not in noise]


def _repondre_demande_langue(history: list[dict], question: str) -> str:
    """Honour a language switch without running a useless retrieval."""
    lang = _langue_demandee(question) or "fr"
    previous = next(
        (item["content"] for item in reversed(history) if item["role"] == "assistant"),
        "",
    )
    if previous:
        try:
            translated = generate(
                "Traduis uniquement la réponse suivante en "
                f"{_LANG_LABEL[lang]}, sans ajouter d'information ni de commentaire :\n\n"
                f"{previous}",
                temperature=0.0,
                num_predict=500,
            )
        except Exception:
            translated = ""
        if translated:
            return translated
    return _LANG_ACK[lang]


def _fusionner_extraits(listes: list[list[dict]], k: int) -> list[dict]:
    """Merge the original and reformulated searches with RRF, then dedupe."""
    scores: dict[tuple[str, int], float] = {}
    contenus: dict[tuple[str, int], dict] = {}
    for rows in listes:
        for rank, chunk in enumerate(rows, start=1):
            key = (chunk["source"], chunk["chunk_index"])
            scores[key] = scores.get(key, 0.0) + 1.0 / (HYBRID_RRF_K + rank)
            contenus.setdefault(key, chunk)
    ordered = sorted(contenus, key=lambda key: scores[key], reverse=True)
    return textes_cadm.limiter([contenus[key] for key in ordered[:k]])


def _retrieve(
    session: Session,
    query: str,
    k: int,
    source: str | None,
    sources: list[str] | None = None,
    allow_empty: bool = False,
    owner_role: str | None = None,
) -> list[dict]:
    chunks = search(session, query, k=k, source=source, sources=sources, owner_role=owner_role)
    if not chunks and source is not None:
        raise LLMError(
            f"Aucun extrait pour document_source={source!r}. Utilisez un chemin relatif à "
            "docs/ (ex. « Docs PF/user-guide.md ») ou retirez le filtre."
        )
    if not chunks and not allow_empty:
        raise LLMError(
            "Aucun extrait pertinent dans le corpus. Vérifiez l'ingestion : "
            "docker compose run --rm ingest"
        )
    return chunks


def _parse(prompt: str, model):
    """Parse the JSON answer, giving the model one chance to fix its own output."""
    error = "réponse vide"
    for _ in range(2):
        # A JSON schema in `format` makes Ollama constrain the decoding itself,
        # which is what makes a 3B model usable for structured output.
        raw = generate(prompt, schema=model.model_json_schema())
        try:
            return model.model_validate_json(raw)
        except ValidationError as exc:
            error = str(exc)
            prompt += f"\n\nTa réponse précédente était invalide :\n{exc}\nRenvoie uniquement le JSON corrigé."
    raise LLMError(f"Le modèle n'a pas produit un JSON valide : {error}")


def _plan(theme: str, contexte: str) -> PlanScenario:
    return _parse(PLAN_PROMPT.format(theme=theme, contexte=contexte), PlanScenario)


def _canonical(value: str, autorisees: set[str]) -> str | None:
    """Small models copy the label with brackets, quotes or a prefix. Recover it."""
    candidate = value.strip().strip("[](){}<>\"'").strip()
    if candidate in autorisees:
        return candidate
    for label in autorisees:
        if label in candidate:
            return label
    return None


def _phase(
    plan: PlanScenario,
    titre: str,
    numero: int,
    total: int,
    contexte: str,
    autorisees: set[str],
    historique: list[str],
) -> Phase:
    prompt = PHASE_PROMPT.format(
        titre=plan.titre,
        objectif=plan.objectif_pedagogique,
        roles=", ".join(plan.roles),
        numero=numero,
        total=total,
        titre_phase=titre,
        historique="\n".join(historique) or "Rien, c'est la première phase.",
        contexte=contexte,
        autorisees=", ".join(sorted(autorisees)),
    )

    error = "réponse vide"
    for _ in range(2):
        raw = generate(prompt, schema=Phase.model_json_schema())
        try:
            phase = Phase.model_validate_json(raw)
        except ValidationError as exc:
            error = str(exc)
            prompt += f"\n\nTa réponse précédente était invalide :\n{exc}\nRenvoie uniquement le JSON corrigé."
            continue

        inconnues = [c.source for c in phase.choix if _canonical(c.source, autorisees) is None]
        if not inconnues:
            propres = [
                choix.model_copy(update={"source": _canonical(choix.source, autorisees)})
                for choix in phase.choix
            ]
            return phase.model_copy(update={"titre": titre, "choix": propres})

        error = f"sources inconnues : {', '.join(inconnues)}"
        prompt += (
            f"\n\nErreur : ces sources n'existent pas : {', '.join(inconnues)}. "
            f"Utilise uniquement : {', '.join(sorted(autorisees))}. Renvoie le JSON corrigé."
        )

    raise LLMError(f"La phase « {titre} » n'a pas pu être générée ({error}).")


def generer_scenario(
    session: Session,
    theme: str,
    document_source: str | None = None,
    k: int = RETRIEVAL_K,
) -> ScenarioJeu:
    chunks = _retrieve(session, theme, k, document_source)
    contexte = _contexte(chunks)
    autorisees = {_label(chunk) for chunk in chunks}

    plan = _plan(theme, contexte)

    phases: list[Phase] = []
    historique: list[str] = []
    for numero, titre in enumerate(plan.titres_phases, start=1):
        phase = _phase(plan, titre, numero, len(plan.titres_phases), contexte, autorisees, historique)
        phases.append(phase)
        correct = next(choix for choix in phase.choix if choix.correct)
        historique.append(f"- {phase.question} → {correct.consequence}")

    return ScenarioJeu(
        titre=plan.titre,
        objectif_pedagogique=plan.objectif_pedagogique,
        contexte=plan.contexte,
        roles=plan.roles,
        phases=phases,
    )


MESSAGE_REFUS_DOCUMENTS_FR = (
    "Désolé, aucun élément des documents du plan ORSEC ou des guides de référence "
    "ne permet de répondre à cette question."
)
MESSAGE_REFUS_DOCUMENTS_AR = (
    "عذراً، لا توجد أي معلومات في وثائق مخطط تنظيم الإسعافات (ORSEC) أو الأدلة المرجعية تسمح بالإجابة على هذا السؤال."
)
MESSAGE_REFUS_DOCUMENTS = MESSAGE_REFUS_DOCUMENTS_FR

MESSAGE_RESPONSABLE_INTROUVABLE_FR = (
    "Je n'ai pas trouvé le responsable de cette mesure."
)
MESSAGE_RESPONSABLE_INTROUVABLE_AR = "لم أجد مسؤول هذا الإجراء."


def _message_refus(question: str) -> str:
    if any("\u0600" <= c <= "\u06FF" for c in question):
        return MESSAGE_REFUS_DOCUMENTS_AR
    return MESSAGE_REFUS_DOCUMENTS_FR


def _message_responsable_introuvable(question: str) -> str:
    if any("\u0600" <= c <= "\u06FF" for c in question):
        return MESSAGE_RESPONSABLE_INTROUVABLE_AR
    return MESSAGE_RESPONSABLE_INTROUVABLE_FR


def _depots(session: Session, demande: DemandeQuestion, question: str) -> list[dict]:
    """Documents déposés par le compte (tous, ou ceux qu'il a cochés) qui parlent de la question."""
    if demande.owner_role is None or demande.sources == []:
        return []
    try:
        if not a_des_depots(session, demande.owner_role):
            return []
        return search(session, question, k=textes_cadm.MAX_DEPOTS, sources=demande.sources,
                      owner_role=demande.owner_role, depots_seuls=True)
    except SQLAlchemyError as exc:  # base arrêtée : les lois et le guide répondent quand même
        log.warning("Documents déposés illisibles : %s", exc)
        session.rollback()
        return []


def _rechercher(session: Session, demande: DemandeQuestion, question: str) -> list[dict]:
    """Lois, guide et consignes (textes_cadm), plus les documents du compte. Tant que l'index n'est pas prêt :
    recherche d'avant, dans la base."""
    textes = textes_cadm.chercher(question, demande.k, demande.owner_role, demande.module, demande.representant)
    if textes is not None:
        return textes_cadm.reunir(textes, _depots(session, demande, question), demande.k)
    kwargs: dict = {"sources": demande.sources, "allow_empty": True}
    if demande.owner_role is not None:
        kwargs["owner_role"] = demande.owner_role
    return _retrieve(session, question, demande.k, None, **kwargs)


def _extraits(session: Session, demande: DemandeQuestion, history: list[dict]) -> list[dict]:
    """Conditional reformulation: only a short/ambiguous follow-up with history is rewritten. The original question
    is always searched too."""
    chunks = _rechercher(session, demande, demande.question)
    if history and _question_ambigue(demande.question):
        reformulee = _reformuler(demande.question, history)
        if reformulee.strip() and reformulee.strip() != demande.question.strip():
            return _fusionner_extraits([chunks, _rechercher(session, demande, reformulee)], demande.k)
    return chunks


def _prompt(demande: DemandeQuestion, chunks: list[dict]) -> str:
    return QA_USER_PROMPT.format(
        question=textes_cadm.avec_compte(
            demande.question, demande.owner_role, demande.module, demande.representant),
        contexte=_contexte(chunks),
        consigne_langue=_consigne_langue(demande.question),
    )


def repondre_question(session: Session, demande: DemandeQuestion) -> ReponseQuestion:
    history = _nettoyer_historique(demande.history)

    # « Réponds en arabe », « et en français ? » : no retrieval, just switch
    # language (or translate the previous answer when history is available).
    if _demande_langue_seule(demande.question):
        return ReponseQuestion(
            reponse=_repondre_demande_langue(history, demande.question),
            sources=[],
            passages=[],
        )

    chunks = _extraits(session, demande, history)
    if not chunks:
        return ReponseQuestion(
            reponse=_message_refus(demande.question),
            sources=[],
            passages=[],
        )

    passages = [
        PassageRetrouve(
            source=c["source"],
            section=c.get("section"),
            texte=c["content"],
            distance=c.get("distance"),
        )
        for c in chunks
    ]

    prompt = _prompt(demande, chunks)
    if history:
        reponse = chat(
            [*history, {"role": "user", "content": prompt}],
            system=QA_SYSTEM_PROMPT,
            temperature=0.0,
            num_predict=QA_LONGUEUR,
        )
    else:
        reponse = generate(
            prompt,
            system=QA_SYSTEM_PROMPT,
            temperature=0.0,
            num_predict=QA_LONGUEUR,
        )

    return _finaliser_reponse(reponse, chunks, passages, demande.question)


def _finaliser_reponse(reponse: str, chunks: list[dict], passages: list[PassageRetrouve], question: str) -> ReponseQuestion:
    if not reponse or not reponse.strip():
        return ReponseQuestion(reponse=_message_refus(question), sources=[], passages=[])

    lower_rep = reponse.lower().strip()
    responsable_introuvable = (
        ("pas trouvé" in lower_rep or "pas trouve" in lower_rep or "لم أجد" in reponse)
        and (
            "responsable de cette mesure" in lower_rep
            or "مسؤول هذا الإجراء" in reponse
        )
    )
    if responsable_introuvable:
        return ReponseQuestion(
            reponse=_message_responsable_introuvable(question),
            sources=[],
            passages=[],
        )

    explicit_refus = (
        lower_rep in {"refus", "refus.", "refusal"}
        or lower_rep.startswith(("refus", "رفض", "رَفْض"))
        or reponse.strip() in {"رفض", "رَفْض"}
    )
    refus_signaux = [
        "ne permet de répondre", "ne permettent pas de répondre",
        "ne peux pas répondre", "ne peut pas répondre", "impossible de répondre",
        "ne contient pas", "ne contiennent pas", "ne fournit pas", "ne fournissent pas",
        "pas d'indication", "pas d'information", "aucune information", "pas trouvé",
        "aucun élément", "n'est pas mentionné", "n'est pas mentionnée", "ne sont pas mentionn",
        "n'est pas documenté", "n'est pas documentée", "ne sont pas document",
        "hors sujet", "non documenté", "planète lointaine", "sur mars",
        # « لا يمكن » seul effaçait de vraies réponses : « لا يمكنك رفع المخطط… » (vous ne pouvez pas lever le plan…).
        "لا يمكن الإجابة", "لا يمكنني الإجابة", "غير مذكور", "لا توجد معلومات", "غير متوفر", "لا يحتوي", "خارج الموضوع",
    ]
    is_short_refusal = len(reponse.strip()) < 220 and any(signal in lower_rep for signal in refus_signaux)
    if explicit_refus or is_short_refusal:
        return ReponseQuestion(reponse=_message_refus(question), sources=[], passages=[])

    reponse = _verifier_numeros_dans_extraits(reponse, chunks)
    return ReponseQuestion(
        reponse=reponse,
        # Nom lisible pour nos textes ; « fichier §n » pour un document déposé.
        sources=sorted({chunk.get("nom") or _label(chunk) for chunk in chunks}),
        passages=passages,
    )


def repondre_question_stream(session: Session, demande: DemandeQuestion):
    """Yield streaming token events and a final validated 'done' event."""
    history = _nettoyer_historique(demande.history)

    if _demande_langue_seule(demande.question):
        res = ReponseQuestion(
            reponse=_repondre_demande_langue(history, demande.question),
            sources=[],
            passages=[],
        )
        yield {"type": "token", "text": res.reponse}
        yield {"type": "done", "reponse": res.reponse, "sources": [], "passages": []}
        return

    chunks = _extraits(session, demande, history)
    if not chunks:
        msg = _message_refus(demande.question)
        yield {"type": "token", "text": msg}
        yield {"type": "done", "reponse": msg, "sources": [], "passages": []}
        return

    passages = [
        PassageRetrouve(
            source=c["source"],
            section=c.get("section"),
            texte=c["content"],
            distance=c.get("distance"),
        )
        for c in chunks
    ]

    prompt = _prompt(demande, chunks)

    tokens = (
        chat_stream(
            [*history, {"role": "user", "content": prompt}],
            system=QA_SYSTEM_PROMPT,
            temperature=0.0,
            num_predict=QA_LONGUEUR,
        )
        if history
        else generate_stream(
            prompt,
            system=QA_SYSTEM_PROMPT,
            temperature=0.0,
            num_predict=QA_LONGUEUR,
        )
    )

    collected: list[str] = []
    for piece in tokens:
        collected.append(piece)
        yield {"type": "token", "text": piece}

    final = _finaliser_reponse("".join(collected).strip(), chunks, passages, demande.question)
    yield {
        "type": "done",
        "reponse": final.reponse,
        "sources": final.sources,
        "passages": [p.model_dump() for p in final.passages],
    }


