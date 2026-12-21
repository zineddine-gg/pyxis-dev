"""Suite 12, tâche 95 : actions faites sans réseau par TOUS les comptes (citoyen, PCO, PCF, P/APC, SG, wali…).

L'agent a sa propre file depuis BF22 (`service.py`, identifiant dans le corps, table `envoi_differe`). Pour les autres
comptes, l'écran met en file les actions de suivi faites sans réseau et les envoie au retour du réseau avec trois
en-têtes :
- `X-Cadm-Action` : identifiant unique (UUID) créé par le téléphone ; un envoi rejoué ne refait rien et reçoit la même
  réponse (même code, même corps), qu'elle ait été acceptée ou refusée ;
- `X-Cadm-Fait-Le` : heure de l'action selon le téléphone (seulement pour une action qui a attendu le réseau) ;
- `X-Cadm-Envoye-Le` : heure de l'envoi selon le téléphone, pour corriger le décalage de son horloge.

Mêmes règles que pour l'agent : refus motivé gardé et renvoyé à l'identique, action de plus de 48 heures refusée,
heure réelle écrite au journal (voir `app/core/envoi_courant.py`).

Choix de l'application (tâche 95) : les décisions prises pour la population ou pour le plan ne sont JAMAIS appliquées
en différé (déclencher, lever, changer la gravité ou la phase d'un plan, traiter une demande de plan, alerte de
l'autorité, bulletin de veille, évacuations, communiqués, zones à risque et interdictions, réquisitions, engagement ou
mise en attente d'un module). Arrivées en retard, elles pourraient ne plus correspondre à la situation : le serveur
les refuse avec un motif, et l'auteur les refait en ligne s'il le faut. L'écran ne les met d'ailleurs pas en file.
"""

import re
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import FastAPI, Request
from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, Text, Uuid
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column
from starlette.responses import JSONResponse, Response

from app.core import database
from app.core.database import Base
from app.core.envoi_courant import ENVOI_COURANT
from app.core.exceptions import corps_erreur
from app.core.security import decode_access_token
from app.modules.hors_ligne.service import ACTION_ID, ANCIENNETE_MAX, Envoi, details_envoi, heure_corrigee

ENTETE_ACTION = "x-cadm-action"
ENTETE_FAIT_LE = "x-cadm-fait-le"
ENTETE_ENVOYE_LE = "x-cadm-envoye-le"
ENTETE_REJOUE = "X-Cadm-Rejoue"

METHODES = {"POST", "PUT", "PATCH", "DELETE"}
# Délai entre l'action et son envoi au-delà duquel l'action est dite « faite hors ligne » (même règle que l'agent).
DELAI_DIFFERE = timedelta(minutes=1)
# Une action dont le traitement n'a pas laissé de réponse (serveur arrêté en plein milieu) n'est jamais refaite
# d'office : au-delà de ce délai, le renvoi reçoit un refus qui invite à vérifier à l'écran.
TRAITEMENT_MAX = timedelta(minutes=2)
# Réponses qu'on ne garde pas : l'envoi sera refait plus tard (session expirée, délai, serveur en difficulté).
A_REFAIRE = {401, 408, 425, 429}
TAILLE_MAX_REPONSE = 256 * 1024

# Décisions jamais appliquées en différé (voir l'en-tête du module).
JAMAIS_DIFFERE = [
    re.compile(p)
    for p in (
        r"^/api/plans$",
        r"^/api/plans/\d+/(lever|gravite|phase)$",
        r"^/api/demandes/\d+/traiter$",
        r"^/api/alertes-autorite(/\d+/lever)?$",
        r"^/api/veille/bulletins(/\d+/lever)?$",
        r"^/api/plans/\d+/evacuations$",
        r"^/api/evacuations/\d+/(decider|refuser|lever|retirer)$",
        r"^/api/plans/\d+/communiques$",
        r"^/api/communiques/\d+/(valider|refuser)$",
        r"^/api/zones-risque(/\d+(/retirer)?)?$",
        r"^/api/plans/\d+/requisitions$",
        r"^/api/requisitions/\d+/restituer$",
        r"^/api/plans/\d+/modules/\d+/(engager|attente)$",
    )
]

MOTIF_JAMAIS_DIFFERE = (
    "Décision non appliquée : elle a été prise sans réseau et n'est jamais envoyée plus tard, car la situation a pu "
    "changer. Si elle est toujours nécessaire, refaites-la maintenant."
)
MOTIF_JAMAIS_DIFFERE_AR = (
    "لم يُطبَّق القرار: اتُّخذ دون شبكة ولا يُرسَل لاحقًا أبدًا، لأن الوضع قد يكون تغيّر. "
    "إذا كان لا يزال ضروريًا، أعيدوا اتخاذه الآن."
)
MOTIF_TROP_ANCIEN = "Refusé : action faite il y a plus de 48 heures. Refaites-la si elle est toujours nécessaire."
MOTIF_TROP_ANCIEN_AR = "مرفوض: إجراء تمّ قبل أكثر من 48 ساعة. أعيدوه إذا كان لا يزال ضروريًا."
MOTIF_ID_INVALIDE = "Identifiant d'action invalide."
MOTIF_ID_INVALIDE_AR = "معرّف الإجراء غير صالح."
MOTIF_HEURE_INVALIDE = "Heure de l'action invalide."
MOTIF_HEURE_INVALIDE_AR = "وقت الإجراء غير صالح."
MOTIF_AUTRE_ACTION = "Identifiant d'action déjà utilisé pour une autre action."
MOTIF_AUTRE_ACTION_AR = "معرّف الإجراء مستعمل من قبل لإجراء آخر."
MOTIF_EN_COURS = "Action en cours de traitement : elle sera renvoyée seule."
MOTIF_EN_COURS_AR = "الإجراء قيد المعالجة: سيُعاد إرساله تلقائيًا."
MOTIF_INCERTAIN = (
    "Le serveur s'est arrêté pendant cette action : elle a peut-être été faite. Vérifiez à l'écran avant de la refaire."
)
MOTIF_INCERTAIN_AR = "توقّف الخادم أثناء هذا الإجراء: ربما تمّ. تحقّقوا على الشاشة قبل إعادته."


class ActionDifferee(Base):
    """Trace de chaque action envoyée avec `X-Cadm-Action` : une ligne par identifiant (pas de doublon)."""

    __tablename__ = "action_differee"

    action_uuid: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    utilisateur_id: Mapped[int] = mapped_column(BigInteger, index=True)
    methode: Mapped[str] = mapped_column(String(8))
    chemin: Mapped[str] = mapped_column(String(255))
    # « en_cours » le temps du traitement, puis « fait » avec la réponse gardée.
    etat: Mapped[str] = mapped_column(String(10), default="en_cours")
    code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reponse: Mapped[str | None] = mapped_column(Text, nullable=True)
    type_reponse: Mapped[str | None] = mapped_column(String(80), nullable=True)
    differe: Mapped[bool] = mapped_column(Boolean, default=False)
    fait_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recu_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    est_doublon: Mapped[bool] = mapped_column(Boolean, default=False)


def _now() -> datetime:
    return datetime.now(UTC)


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _heure(valeur: str | None) -> datetime | None:
    if not (valeur or "").strip():
        return None
    lue = datetime.fromisoformat(valeur.strip().replace("Z", "+00:00"))
    return lue if lue.tzinfo else lue.replace(tzinfo=UTC)


def jamais_differe(chemin: str) -> bool:
    return any(p.match(chemin) for p in JAMAIS_DIFFERE)


def _erreur(code: int, message: str, message_ar: str) -> JSONResponse:
    return JSONResponse(corps_erreur(message, message_ar), status_code=code)


def _utilisateur(request: Request) -> int | None:
    """Compte du jeton (la route vérifie ensuite le compte et ses droits ; sans jeton valable, rien n'est gardé)."""
    entete = request.headers.get("authorization", "")
    if not entete.lower().startswith("bearer "):
        return None
    try:
        return int(decode_access_token(entete[7:].strip())["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def _rejouer(trace: ActionDifferee) -> Response:
    reponse = Response(
        content=trace.reponse or "",
        status_code=trace.code or 200,
        media_type=trace.type_reponse or "application/json",
    )
    reponse.headers[ENTETE_REJOUE] = "1"
    return reponse


def _garder_refus(action_uuid: uuid.UUID, utilisateur_id: int, request: Request, envoi: Envoi, differe: bool,
                  code: int, message: str, message_ar: str) -> JSONResponse:
    """Refus décidé avant la route (décision jamais différée, action trop ancienne) : gardé comme une réponse."""
    reponse = _erreur(code, message, message_ar)
    with database.new_session() as db:
        db.add(ActionDifferee(
            action_uuid=action_uuid, utilisateur_id=utilisateur_id, methode=request.method,
            chemin=request.url.path[:255], etat="fait", code=code, reponse=reponse.body.decode("utf-8"),
            type_reponse="application/json", differe=differe, fait_le=heure_corrigee(envoi) if envoi.fait_le else None,
            recu_le=_now(),
        ))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            trace = db.get(ActionDifferee, action_uuid)
            if trace is not None:
                return _rejouer(trace) if trace.etat == "fait" else _erreur(409, MOTIF_EN_COURS, MOTIF_EN_COURS_AR)
    return reponse


def installer(app: FastAPI) -> None:
    @app.middleware("http")
    async def _actions_differees(request: Request, call_next):
        brut = request.headers.get(ENTETE_ACTION)
        if not brut or request.method not in METHODES or not request.url.path.startswith("/api/"):
            return await call_next(request)
        utilisateur_id = _utilisateur(request)
        if utilisateur_id is None:
            # Pas de compte : la route répond elle-même (401) ; rien n'est gardé.
            return await call_next(request)
        if not ACTION_ID.match(brut.strip()):
            return _erreur(422, MOTIF_ID_INVALIDE, MOTIF_ID_INVALIDE_AR)
        try:
            envoi = Envoi(
                action_id=brut.strip().lower(),
                fait_le=_heure(request.headers.get(ENTETE_FAIT_LE)),
                envoye_le=_heure(request.headers.get(ENTETE_ENVOYE_LE)),
            )
        except ValueError:
            return _erreur(422, MOTIF_HEURE_INVALIDE, MOTIF_HEURE_INVALIDE_AR)
        action_uuid = uuid.UUID(envoi.action_id)
        maintenant = _now()
        attente = envoi.attente()
        differe = envoi.fait_le is not None and (
            attente > DELAI_DIFFERE if attente is not None else _utc(envoi.fait_le) < maintenant - DELAI_DIFFERE
        )

        with database.new_session() as db:
            trace = db.get(ActionDifferee, action_uuid)
            if trace is not None:
                return _deja_recue(db, trace, utilisateur_id, request)

        if differe and jamais_differe(request.url.path):
            return _garder_refus(action_uuid, utilisateur_id, request, envoi, differe, 409,
                                 MOTIF_JAMAIS_DIFFERE, MOTIF_JAMAIS_DIFFERE_AR)
        fait_le = heure_corrigee(envoi) if envoi.fait_le is not None else None
        if fait_le is not None and fait_le < maintenant - ANCIENNETE_MAX:
            return _garder_refus(action_uuid, utilisateur_id, request, envoi, differe, 422,
                                 MOTIF_TROP_ANCIEN, MOTIF_TROP_ANCIEN_AR)

        # La trace « en cours » est posée avant l'action : un double arrivé en même temps ne la refait pas.
        with database.new_session() as db:
            db.add(ActionDifferee(
                action_uuid=action_uuid, utilisateur_id=utilisateur_id, methode=request.method,
                chemin=request.url.path[:255], etat="en_cours", differe=differe,
                fait_le=min(fait_le, maintenant) if fait_le else None, recu_le=maintenant,
            ))
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                trace = db.get(ActionDifferee, action_uuid)
                if trace is None:
                    raise
                return _deja_recue(db, trace, utilisateur_id, request)

        jeton = ENVOI_COURANT.set(details_envoi(envoi, min(fait_le, maintenant)) if fait_le else None)
        try:
            reponse = await call_next(request)
        except BaseException:
            _oublier(action_uuid)
            raise
        finally:
            ENVOI_COURANT.reset(jeton)

        if reponse.status_code in A_REFAIRE or reponse.status_code >= 500:
            # Rien n'est arrivé (ou on ne sait pas) : le téléphone renverra l'action plus tard, elle sera refaite.
            _oublier(action_uuid)
            return reponse
        corps = b"".join([morceau async for morceau in reponse.body_iterator])
        with database.new_session() as db:
            trace = db.get(ActionDifferee, action_uuid)
            if trace is not None:
                trace.etat = "fait"
                trace.code = reponse.status_code
                trace.reponse = corps.decode("utf-8", errors="replace") if len(corps) <= TAILLE_MAX_REPONSE else None
                trace.type_reponse = (reponse.headers.get("content-type") or "application/json")[:80]
                db.commit()
        entetes = {k: v for k, v in reponse.headers.items() if k.lower() != "content-length"}
        return Response(content=corps, status_code=reponse.status_code, headers=entetes)


def _oublier(action_uuid: uuid.UUID) -> None:
    with database.new_session() as db:
        trace = db.get(ActionDifferee, action_uuid)
        if trace is not None and trace.etat == "en_cours":
            db.delete(trace)
            db.commit()


def _deja_recue(db: Session, trace: ActionDifferee, utilisateur_id: int, request: Request) -> Response:
    if trace.utilisateur_id != utilisateur_id or trace.methode != request.method or trace.chemin != request.url.path[:255]:
        return _erreur(409, MOTIF_AUTRE_ACTION, MOTIF_AUTRE_ACTION_AR)
    if trace.etat == "en_cours":
        if _utc(trace.recu_le) < _now() - TRAITEMENT_MAX:
            return _erreur(409, MOTIF_INCERTAIN, MOTIF_INCERTAIN_AR)
        # 425 : le téléphone garde l'action et la renverra (ce n'est pas un refus).
        return _erreur(425, MOTIF_EN_COURS, MOTIF_EN_COURS_AR)
    if not trace.est_doublon:
        trace.est_doublon = True
        db.commit()
    return _rejouer(trace)

