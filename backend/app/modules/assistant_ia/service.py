import hashlib
import json
import logging
import urllib.parse
from datetime import UTC, datetime

import httpx
import redis
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.assistant_ia.base import evenements_sse, repondre_depuis_base
from app.modules.assistant_ia.base.normalisation import contient_arabe
from app.modules.assistant_ia.base.secours import rappel_public
from app.modules.assistant_ia.models import AssistantConversation, AssistantMessage
from app.modules.assistant_ia.schemas import (
    AssistantDocumentOut,
    AssistantDocumentStatusOut,
    AssistantDocumentUploadOut,
    ConversationDetailOut,
    ConversationMessageOut,
    ConversationOut,
    DemandeAssistantIn,
    PassageOut,
    ReponseAssistantOut,
)
from app.modules.auth.models import User
from app.modules.plans.destinataires import delegation_de

log = logging.getLogger("cadm.assistant_ia")


class AssistantIAService:
    def __init__(self, settings=None):
        self.settings = settings or get_settings()
        self.base_url = self.settings.ai_service_url.rstrip("/")

    def _handle_response(self, resp: httpx.Response) -> dict | list:
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except Exception:
                detail = resp.text
            log.warning("Erreur HTTP reçue du service IA (%s): %s", resp.status_code, detail)
            mapped_status = (
                resp.status_code
                if resp.status_code in (400, 404)
                else status.HTTP_503_SERVICE_UNAVAILABLE
            )
            raise HTTPException(status_code=mapped_status, detail=detail)
        return resp.json()

    @staticmethod
    def _build_title(question: str) -> str:
        cleaned = " ".join(question.strip().split())
        if len(cleaned) <= 72:
            return cleaned
        return cleaned[:69].rstrip() + "…"

    def _get_owned_conversation(self, db: Session, user: User, conversation_id: int) -> AssistantConversation:
        conv = db.get(AssistantConversation, conversation_id)
        if conv is None or conv.utilisateur_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation introuvable.",
            )
        return conv

    def lister_conversations(self, db: Session, user: User, limit: int = 50) -> list[ConversationOut]:
        stmt = (
            select(
                AssistantConversation,
                func.count(AssistantMessage.id).label("msg_count"),
            )
            .outerjoin(AssistantMessage, AssistantMessage.conversation_id == AssistantConversation.id)
            .where(AssistantConversation.utilisateur_id == user.id)
            .group_by(AssistantConversation.id)
            .order_by(AssistantConversation.modifie_le.desc(), AssistantConversation.id.desc())
            .limit(limit)
        )
        rows = db.execute(stmt).all()
        return [
            ConversationOut(
                id=conv.id,
                titre=conv.titre,
                cree_le=conv.cree_le,
                modifie_le=conv.modifie_le,
                message_count=int(msg_count or 0),
            )
            for conv, msg_count in rows
        ]

    def detail_conversation(self, db: Session, user: User, conversation_id: int) -> ConversationDetailOut:
        conv = self._get_owned_conversation(db, user, conversation_id)
        return ConversationDetailOut(
            id=conv.id,
            titre=conv.titre,
            cree_le=conv.cree_le,
            modifie_le=conv.modifie_le,
            messages=[
                ConversationMessageOut(
                    id=m.id,
                    role="assistant" if m.role == "assistant" else "user",
                    contenu=m.contenu,
                    sources=list(m.sources or []),
                    cree_le=m.cree_le,
                )
                for m in conv.messages
            ],
        )

    def supprimer_conversation(self, db: Session, user: User, conversation_id: int) -> dict:
        conv = self._get_owned_conversation(db, user, conversation_id)
        # SQLite n'applique pas ON DELETE CASCADE et reprend les numéros libérés : sans ce ménage, la conversation
        # suivante retrouve l'ancien dialogue et l'assistant échoue.
        from app.modules.assistant_ia.base.models import AssistantDialogue, AssistantRequeteBase

        messages = [m.id for m in conv.messages]
        db.query(AssistantRequeteBase).filter(AssistantRequeteBase.message_id.in_(messages)).delete(synchronize_session=False)
        db.query(AssistantDialogue).filter(AssistantDialogue.conversation_id == conv.id).delete(synchronize_session=False)
        db.delete(conv)
        db.commit()
        return {"deleted": True, "id": conversation_id}

    def renommer_conversation(
        self, db: Session, user: User, conversation_id: int, titre: str
    ) -> ConversationOut:
        conv = self._get_owned_conversation(db, user, conversation_id)
        conv.titre = " ".join(titre.strip().split())[:140] or conv.titre
        conv.modifie_le = datetime.now(UTC)
        db.commit()
        msg_count = db.scalar(
            select(func.count(AssistantMessage.id)).where(
                AssistantMessage.conversation_id == conv.id
            )
        )
        return ConversationOut(
            id=conv.id,
            titre=conv.titre,
            cree_le=conv.cree_le,
            modifie_le=conv.modifie_le,
            message_count=int(msg_count or 0),
        )

    def _redis_client(self):
        cache_url = getattr(self.settings, "redis_cache_url", None)
        if not cache_url:
            return None
        try:
            return redis.Redis.from_url(
                cache_url, socket_connect_timeout=0.5, socket_timeout=0.5, decode_responses=True
            )
        except Exception:
            return None

    @staticmethod
    def _qui(db: Session | None, user: User) -> dict:
        """Le module du compte, et s'il représente l'autorité en ce moment : l'IA lit alors le bon passage du guide.
        Ni nom ni e-mail."""
        qui: dict = {}
        if user.module is not None:
            qui["module"] = user.module.numero
        if db is not None and delegation_de(db, user) is not None:
            qui["representant"] = True
        return qui

    @staticmethod
    def _cache_key(user: User, demande: DemandeAssistantIn, qui: dict | None = None) -> str:
        norm_q = " ".join(demande.question.strip().lower().split())
        srcs = ",".join(sorted(demande.sources)) if demande.sources is not None else "__all__"
        compte = sorted((qui or {}).items())
        digest = hashlib.sha256(f"{user.role_code}|{compte}|{norm_q}|{srcs}|{demande.k}".encode()).hexdigest()
        return f"assistant:v2:{user.role_code}:{digest}"

    def _cache_invalidate_role(self, role_code: str) -> None:
        client = self._redis_client()
        if client is None:
            return
        try:
            keys = list(client.scan_iter(match=f"assistant:v2:{role_code}:*"))
            if keys:
                client.delete(*keys)
        except Exception:
            pass

    def _cache_get(self, user: User, demande: DemandeAssistantIn, has_history: bool, qui: dict | None = None) -> dict | None:
        if has_history:
            return None
        client = self._redis_client()
        if client is None:
            return None
        try:
            raw = client.get(self._cache_key(user, demande, qui))
            return json.loads(raw) if raw else None
        except Exception:
            return None

    def _cache_set(
        self, user: User, demande: DemandeAssistantIn, has_history: bool, data: dict, qui: dict | None = None
    ) -> None:
        if has_history or not data.get("reponse") or not data.get("sources"):
            return
        client = self._redis_client()
        if client is None:
            return
        try:
            client.setex(self._cache_key(user, demande, qui), 600, json.dumps(data, ensure_ascii=False))
        except Exception:
            pass

    def _save_turn(
        self,
        db: Session | None,
        user: User,
        conv: AssistantConversation | None,
        question: str,
        reponse_texte: str,
        sources_liste: list[str],
    ) -> int | None:
        if db is None:
            return None
        now = datetime.now(UTC)
        if conv is None:
            conv = AssistantConversation(
                utilisateur_id=user.id,
                titre=self._build_title(question),
                cree_le=now,
                modifie_le=now,
            )
            db.add(conv)
            db.flush()
        else:
            conv.modifie_le = now

        db.add(
            AssistantMessage(
                conversation_id=conv.id,
                role="user",
                contenu=question,
                sources=[],
                cree_le=now,
            )
        )
        db.add(
            AssistantMessage(
                conversation_id=conv.id,
                role="assistant",
                contenu=reponse_texte,
                sources=list(sources_liste),
                cree_le=now,
            )
        )
        db.commit()
        return conv.id

    @staticmethod
    def _rappel(user: User, demande: DemandeAssistantIn) -> str:
        """Citoyen : le 14 et le 10 21 sous toute réponse de l'IA et tout refus (demande du 25/12) ; en panne,
        l'écran affiche son propre texte, avec les mêmes numéros."""
        langue = demande.langue if demande.langue in ("fr", "ar") else (
            "ar" if contient_arabe(demande.question) else "fr")
        ligne = rappel_public(user.role_code, langue)
        return f"\n\n{ligne}" if ligne else ""

    def poser_question_stream(
        self,
        user: User,
        demande: DemandeAssistantIn,
        db: Session | None = None,
    ):
        if (base := repondre_depuis_base(db, user, demande)) is not None:
            yield from evenements_sse(base)
            return
        rappel = self._rappel(user, demande)
        conv: AssistantConversation | None = None
        history_payload: list[dict] = []

        if db is not None and demande.conversation_id is not None:
            conv = self._get_owned_conversation(db, user, demande.conversation_id)
            if not demande.history:
                history_payload = [
                    {"role": m.role, "content": m.contenu}
                    for m in conv.messages[-6:]
                ]
        if demande.history:
            history_payload = [
                {"role": message.role, "content": message.content}
                for message in demande.history[-6:]
            ]

        has_history = bool(history_payload)
        qui = self._qui(db, user)
        cached = self._cache_get(user, demande, has_history, qui)
        if cached is not None:
            cached = {**cached, "reponse": cached["reponse"] + rappel}
            conv_id = self._save_turn(
                db, user, conv, demande.question, cached["reponse"], cached.get("sources", [])
            )
            yield f"data: {json.dumps({'type': 'token', 'text': cached['reponse']}, ensure_ascii=False)}\n\n"
            done_evt = {
                "type": "done",
                "reponse": cached["reponse"],
                "sources": cached.get("sources", []),
                "passages": cached.get("passages", []),
                "conversation_id": conv_id,
                "cached": True,
            }
            yield f"data: {json.dumps(done_evt, ensure_ascii=False)}\n\n"
            return

        url = f"{self.base_url}/ask/stream"
        payload: dict = {
            "question": demande.question,
            "k": demande.k,
            "owner_role": user.role_code,
            **qui,
        }
        if demande.sources is not None:
            payload["sources"] = demande.sources
        if history_payload:
            payload["history"] = history_payload

        try:
            with httpx.Client(timeout=180.0) as client:
                with client.stream("POST", url, json=payload) as resp:
                    if resp.status_code >= 400:
                        err = {"type": "error", "detail": "Le service IA est indisponible."}
                        yield f"data: {json.dumps(err, ensure_ascii=False)}\n\n"
                        return
                    for raw_line in resp.iter_lines():
                        if not raw_line or not raw_line.startswith("data:"):
                            continue
                        body = raw_line[5:].strip()
                        if not body:
                            continue
                        evt = json.loads(body)
                        if evt.get("type") == "done":
                            reponse_texte = evt.get("reponse", "")
                            sources_liste = evt.get("sources", [])
                            self._cache_set(
                                user,
                                demande,
                                has_history,
                                {"reponse": reponse_texte, "sources": sources_liste,
                                 "passages": evt.get("passages", [])},
                                qui,
                            )
                            reponse_texte += rappel  # après le cache
                            evt["reponse"] = reponse_texte
                            conv_id = self._save_turn(
                                db, user, conv, demande.question, reponse_texte, sources_liste
                            )
                            evt["conversation_id"] = conv_id
                            yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"
                        else:
                            yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"
        except httpx.HTTPError as exc:
            log.warning("Service IA stream injoignable sur %s : %s", url, exc)
            err = {"type": "error", "detail": "Le service d'assistance IA est indisponible."}
            yield f"data: {json.dumps(err, ensure_ascii=False)}\n\n"

    def proposer_actions(self, payload: dict) -> dict:
        """Demande au service IA des mesures sourcées pour un signalement (EQ02-385).

        Aucune conversation n'est enregistrée : la proposition est consultative et
        ne doit laisser aucune trace métier dans le dossier du signalement.
        """
        url = f"{self.base_url}/actions"
        try:
            with httpx.Client(timeout=180.0) as client:
                resp = client.post(url, json=payload)
            return self._handle_response(resp)
        except HTTPException:
            raise
        except httpx.HTTPError as exc:
            log.warning("Service IA injoignable sur %s : %s", url, exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Le service d'assistance IA est actuellement indisponible ou en cours de démarrage.",
            ) from exc

    def poser_question(
        self,
        user: User,
        demande: DemandeAssistantIn,
        db: Session | None = None,
    ) -> ReponseAssistantOut:
        if (base := repondre_depuis_base(db, user, demande)) is not None:
            return base
        rappel = self._rappel(user, demande)
        url = f"{self.base_url}/ask"
        conv: AssistantConversation | None = None
        history_payload: list[dict] = []

        if db is not None and demande.conversation_id is not None:
            conv = self._get_owned_conversation(db, user, demande.conversation_id)
            if not demande.history:
                history_payload = [
                    {"role": m.role, "content": m.contenu}
                    for m in conv.messages[-6:]
                ]

        if demande.history:
            history_payload = [
                {"role": message.role, "content": message.content}
                for message in demande.history[-6:]
            ]

        payload: dict = {
            "question": demande.question,
            "k": demande.k,
            "owner_role": user.role_code,
            **self._qui(db, user),
        }
        if demande.sources is not None:
            payload["sources"] = demande.sources
        if history_payload:
            payload["history"] = history_payload

        try:
            with httpx.Client(timeout=180.0) as client:
                resp = client.post(url, json=payload)
            data = self._handle_response(resp)
        except HTTPException:
            raise
        except httpx.HTTPError as exc:
            log.warning("Service IA injoignable sur %s : %s", url, exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Le service d'assistance IA est actuellement indisponible ou en cours de démarrage.",
            ) from exc

        raw_passages = data.get("passages", [])
        passages = [
            PassageOut(
                source=p.get("source", ""),
                section=p.get("section"),
                texte=p.get("texte", ""),
                distance=p.get("distance"),
            )
            for p in raw_passages
        ]

        reponse_texte = data.get("reponse", "") + rappel
        sources_liste = data.get("sources", [])

        if db is not None:
            now = datetime.now(UTC)
            if conv is None:
                conv = AssistantConversation(
                    utilisateur_id=user.id,
                    titre=self._build_title(demande.question),
                    cree_le=now,
                    modifie_le=now,
                )
                db.add(conv)
                db.flush()
            else:
                conv.modifie_le = now

            db.add(
                AssistantMessage(
                    conversation_id=conv.id,
                    role="user",
                    contenu=demande.question,
                    sources=[],
                    cree_le=now,
                )
            )
            db.add(
                AssistantMessage(
                    conversation_id=conv.id,
                    role="assistant",
                    contenu=reponse_texte,
                    sources=list(sources_liste),
                    cree_le=now,
                )
            )
            db.commit()

        return ReponseAssistantOut(
            reponse=reponse_texte,
            sources=sources_liste,
            passages=passages,
            demande_par=user.email,
            role=user.role_code,
            conversation_id=conv.id if conv is not None else None,
        )

    def lister_documents(self, user: User) -> list[AssistantDocumentOut]:
        url = f"{self.base_url}/documents"
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(url, params={"owner_role": user.role_code})
            data = self._handle_response(resp)
        except HTTPException:
            raise
        except httpx.HTTPError as exc:
            log.warning("Service IA injoignable sur %s : %s", url, exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Impossible de charger la liste des documents du corpus IA.",
            ) from exc
        return [AssistantDocumentOut(**item) for item in data]

    def ajouter_document(
        self,
        user: User,
        filename: str,
        content: bytes,
        content_type: str | None,
    ) -> AssistantDocumentUploadOut:
        url = f"{self.base_url}/documents/upload"
        uploaded_by = f"{user.nom_complet} ({user.role_code})"
        try:
            # L'upload répond dès que le fichier est enregistré : l'ingestion
            # (conversion + embeddings) continue en tâche de fond côté IA.
            with httpx.Client(timeout=30.0) as client:
                resp = client.post(
                    url,
                    files={"file": (filename, content, content_type or "application/octet-stream")},
                    data={"uploaded_by": uploaded_by, "uploaded_by_role": user.role_code},
                )
            data = self._handle_response(resp)
        except HTTPException:
            raise
        except httpx.HTTPError as exc:
            log.warning("Service IA injoignable sur %s : %s", url, exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Impossible d'envoyer le document au service IA.",
            ) from exc
        self._cache_invalidate_role(user.role_code)
        return AssistantDocumentUploadOut(**data)

    def statut_document(self, user: User, document_id: int) -> AssistantDocumentStatusOut:
        url = f"{self.base_url}/documents/{document_id}/status"
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(url, params={"owner_role": user.role_code})
            data = self._handle_response(resp)
        except HTTPException:
            raise
        except httpx.HTTPError as exc:
            log.warning("Service IA injoignable sur %s : %s", url, exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Impossible de consulter le statut du document IA.",
            ) from exc
        return AssistantDocumentStatusOut(**data)

    def supprimer_document(self, user: User, source: str) -> dict:
        encoded = urllib.parse.quote(source, safe="/")
        url = f"{self.base_url}/documents/{encoded}"
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.delete(url, params={"owner_role": user.role_code})
            result = self._handle_response(resp)
            self._cache_invalidate_role(user.role_code)
            return result
        except HTTPException:
            raise
        except httpx.HTTPError as exc:
            log.warning("Service IA injoignable sur %s : %s", url, exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Impossible de supprimer le document sur le service IA.",
            ) from exc
