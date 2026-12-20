"""Propositions de mesures ORSEC pour un signalement (EQ02-385, D33).

Le prompt est dédié : il ne réutilise pas l'assistant question/réponse, dont la
règle sur les responsables peut produire un refus hors sujet. Chaque mesure
proposée doit citer un extrait réellement retrouvé.
"""

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.llm.client import generate
from app.rag.store import search
from app.schemas.scenario import (
    DemandeActions,
    MesureGeneree,
    MesureProposee,
    MesuresGenerees,
    ReponseActions,
)

ACTIONS_SYSTEM_PROMPT = """Tu es l'assistant ORSEC de la plateforme CADM. Tu aides un PCO à préparer \
des mesures face à un signalement. Tu ne décides rien et tu n'exécutes aucune action.

Règles strictes :
1. Utilise uniquement les extraits fournis. N'invente ni procédure, ni délai, ni nom, ni numéro, ni responsable.
2. Propose au maximum 3 mesures concrètes, classées par priorité.
3. Pour chaque mesure, donne une justification brève (pertinence) et l'index de l'extrait qui la porte (source_index).
4. Si les extraits ne permettent pas de proposer une mesure étayée, renvoie une liste vide.
5. Ne présente jamais une proposition comme une décision déjà prise ou un plan déclenché.
Réponds uniquement par un objet JSON conforme au schéma demandé."""

ACTIONS_USER_PROMPT = """Situation signalée :
- Type de catastrophe : {type_catastrophe}
- Importance : {gravite}/4
- Lieu : {lieu}
- Description : {description}
- Dégâts : {degats}
- Personnes concernées : {nombre_personnes}

Extraits ORSEC disponibles :
{contexte}

Propose au maximum 3 mesures concrètes. Pour chacune : mesure, pertinence, source_index."""

def _label(chunk: dict) -> str:
    return f"{chunk['source']} §{chunk['chunk_index']}"


def _contexte(chunks: list[dict]) -> str:
    return "\n\n".join(
        f"[{index}] {_label(chunk)}\nSection : {chunk.get('section') or 'sans section'}\n{chunk['content']}"
        for index, chunk in enumerate(chunks)
    )


def _query(demande: DemandeActions) -> str:
    return " ".join(
        part for part in (demande.type_catastrophe, demande.lieu or "", demande.description) if part
    ).strip()


def _generer(prompt: str) -> MesuresGenerees:
    for _ in range(2):
        raw = generate(
            prompt,
            system=ACTIONS_SYSTEM_PROMPT,
            schema=MesuresGenerees.model_json_schema(),
            temperature=0.0,
            num_ctx=4096,
            num_predict=800,
        )
        try:
            return MesuresGenerees.model_validate_json(raw)
        except ValidationError as exc:
            prompt += f"\n\nTa réponse précédente était invalide :\n{exc}\nRenvoie uniquement le JSON corrigé."
    # Deux réponses illisibles valent une abstention, jamais une invention.
    return MesuresGenerees()


def _source_de(mesure: MesureGeneree, chunks: list[dict]) -> str | None:
    if 0 <= mesure.source_index < len(chunks):
        return _label(chunks[mesure.source_index])
    return None


def _verifier(mesures: list[MesureGeneree], chunks: list[dict]) -> list[MesureProposee]:
    retenues: list[MesureProposee] = []
    vues: set[str] = set()
    for mesure in mesures:
        texte = " ".join(mesure.mesure.split())
        if not texte or texte.casefold() in vues:
            continue
        source = _source_de(mesure, chunks)
        if source is None:
            # Une mesure sans extrait vérifiable ne doit pas être présentée comme officielle.
            continue
        vues.add(texte.casefold())
        retenues.append(
            MesureProposee(
                mesure=texte,
                pertinence=" ".join(mesure.pertinence.split()),
                source=source,
            )
        )
        if len(retenues) == 3:
            break
    return retenues


def proposer_actions(session: Session, demande: DemandeActions) -> ReponseActions:
    """Retrouve les extraits ORSEC utiles et ne renvoie que des mesures sourcées."""
    chunks = search(session, _query(demande), k=demande.k)
    if not chunks and demande.type_catastrophe:
        # Repli sur le type : une description pauvre ne doit pas empêcher de trouver le plan adapté.
        chunks = search(session, f"mesures ORSEC {demande.type_catastrophe}", k=demande.k)
    if not chunks:
        return ReponseActions(abstention=True)

    prompt = ACTIONS_USER_PROMPT.format(
        type_catastrophe=demande.type_catastrophe,
        gravite=demande.gravite,
        lieu=demande.lieu or "non précisé",
        description=demande.description,
        degats=", ".join(demande.degats) if demande.degats else "non précisés",
        nombre_personnes=demande.nombre_personnes,
        contexte=_contexte(chunks),
    )
    generees = _generer(prompt)
    mesures = _verifier(generees.mesures, chunks)
    if not mesures:
        return ReponseActions(abstention=True)

    sources = sorted({mesure.source for mesure in mesures if mesure.source})
    return ReponseActions(mesures=mesures, sources=sources, abstention=False)
