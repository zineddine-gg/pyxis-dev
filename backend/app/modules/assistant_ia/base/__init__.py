"""Suite 6, tâche 38 : l'assistant répond depuis la base de l'application, sans modèle et sans Ollama.

Point d'entrée unique, appelé au début de `poser_question` et `poser_question_stream` :
`repondre_depuis_base(db, user, demande)` renvoie la réponse tirée de la base, ou None quand la question porte sur
les textes (ou le conseil) et doit suivre le chemin habituel de l'assistant. Il passe avant le cache : aucune réponse
tirée de la base n'entre dans le cache par rôle ni n'en sort.

Fonctionne même quand l'IA est éteinte : rien ici n'appelle le service d'IA.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.modules.assistant_ia.base.analyse import formes_communes
from app.modules.assistant_ia.base.dialogue import traiter
from app.modules.assistant_ia.base.droits import contexte
from app.modules.assistant_ia.base.lecteurs import lire
from app.modules.assistant_ia.base.models import AssistantDialogue, AssistantRequeteBase
from app.modules.assistant_ia.base.normalisation import contient_arabe, masquer_telephones
from app.modules.assistant_ia.base.reponse import Reponse, heure_locale
from app.modules.assistant_ia.base.textes import t
from app.modules.assistant_ia.models import AssistantConversation, AssistantMessage
from app.modules.assistant_ia.schemas import DemandeAssistantIn, ReponseAssistantOut
from app.modules.auth.models import User
from app.modules.territoires.models import Territoire

SOURCE_BASE = "Données de l'application"
MESSAGE_INTROUVABLE = "Réponse introuvable."


def _langue(demande: DemandeAssistantIn) -> str:
    if demande.langue in ("fr", "ar"):
        return demande.langue
    return "ar" if contient_arabe(demande.question) else "fr"


def _communes(db: Session) -> dict:
    rows = db.execute(select(Territoire.id, Territoire.nom, Territoire.type)
                      .where(Territoire.type == "commune", Territoire.actif.is_(True))).all()
    return formes_communes([(r[0], r[1], r[2]) for r in rows])


def _sortie(user: User, reponse: Reponse, langue: str, conversation_id: int | None,
            message_id: int | None) -> ReponseAssistantOut:
    # La source et l'heure accompagnent les réponses qui montrent des données (pas un refus ni une question).
    avec_donnees = not reponse.refuse and reponse.requete is not None
    source = t("source", langue, heure=heure_locale(langue=langue)) if avec_donnees else None
    texte = reponse.texte
    if reponse.exercice:
        texte = f"{t('exercice', langue)}\n{texte}"
    return ReponseAssistantOut(
        reponse=f"{texte}\n{source}" if source else texte,
        sources=[SOURCE_BASE],
        passages=[],
        demande_par=user.email,
        role=user.role_code,
        conversation_id=conversation_id,
        origine="base",
        blocs=reponse.blocs,
        source_donnees=source,
        exercice=reponse.exercice,
        message_id=message_id,
        langue=langue,
    )


def repondre_depuis_base(db: Session | None, user: User, demande: DemandeAssistantIn) -> ReponseAssistantOut | None:
    if db is None:
        return None
    if demande.reafficher is not None:
        return reafficher(db, user, demande.reafficher, demande.langue)

    conv = None
    dialogue = None
    if demande.conversation_id is not None:
        conv = db.scalar(select(AssistantConversation).where(AssistantConversation.id == demande.conversation_id,
                                                              AssistantConversation.utilisateur_id == user.id))
        if conv is None:
            return None  # le chemin habituel répond 404, comme avant
        dialogue = db.scalar(select(AssistantDialogue).where(AssistantDialogue.conversation_id == conv.id))
    etat = dict(dialogue.etat) if dialogue is not None else {}
    langue = _langue(demande)
    ctx = contexte(db, user)
    sortie = traiter(db, ctx, demande.question, demande.choix, etat, langue, _communes(db))

    if sortie.reponse is None:
        if dialogue is not None:
            dialogue.etat = sortie.etat
            db.flush()
        if sortie.question_textes:
            demande.question = sortie.question_textes
            demande.choix = None
        return None

    reponse = sortie.reponse
    maintenant = datetime.now(UTC)
    question = masquer_telephones(demande.question, t("numero_masque", langue))
    if conv is None:
        from app.modules.assistant_ia.service import AssistantIAService

        conv = AssistantConversation(utilisateur_id=user.id, titre=AssistantIAService._build_title(question),
                                     cree_le=maintenant, modifie_le=maintenant)
        db.add(conv)
        db.flush()
    else:
        conv.modifie_le = maintenant
    db.add(AssistantMessage(conversation_id=conv.id, role="user", contenu=question, sources=[], cree_le=maintenant))
    message = AssistantMessage(conversation_id=conv.id, role="assistant", contenu=reponse.texte_historique(langue),
                               sources=[SOURCE_BASE], cree_le=maintenant)
    db.add(message)
    db.flush()
    if reponse.requete is not None:
        db.add(AssistantRequeteBase(message_id=message.id, utilisateur_id=user.id, requete=reponse.requete,
                                    langue=langue))
    if dialogue is None:
        db.add(AssistantDialogue(conversation_id=conv.id, utilisateur_id=user.id, etat=sortie.etat))
    else:
        dialogue.etat = sortie.etat
    db.commit()
    return _sortie(user, reponse, langue, conv.id, message.id)


def reafficher(db: Session, user: User, message_id: int, langue: str | None = None) -> ReponseAssistantOut:
    """« Afficher à nouveau » : relit la base avec les droits du moment ; rien n'est enregistré."""
    requete = db.scalar(select(AssistantRequeteBase).where(AssistantRequeteBase.message_id == message_id,
                                                           AssistantRequeteBase.utilisateur_id == user.id))
    if requete is None:
        raise NotFoundError(MESSAGE_INTROUVABLE)
    message = db.get(AssistantMessage, message_id)
    langue = langue if langue in ("fr", "ar") else requete.langue
    reponse = lire(db, contexte(db, user), requete.requete.get("lecteur", ""), requete.requete.get("sujet", {}),
                   langue)
    return _sortie(user, reponse, langue, message.conversation_id if message else None, message_id)


def evenements_sse(reponse: ReponseAssistantOut):
    """Même flux que l'assistant habituel : un événement `token` (le texte entier), puis `done`."""
    yield f"data: {json.dumps({'type': 'token', 'text': reponse.reponse}, ensure_ascii=False)}\n\n"
    fin = {"type": "done", **reponse.model_dump(mode="json", exclude={"passages", "demande_par"})}
    yield f"data: {json.dumps(fin, ensure_ascii=False)}\n\n"


__all__ = ["SOURCE_BASE", "evenements_sse", "reafficher", "repondre_depuis_base"]
