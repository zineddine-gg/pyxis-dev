"""OC-13 C5 (D41, RG-O18, RG-O19) : information du niveau supérieur pendant un plan déclenché.

Bases (décret 19-59) : le P/APC « en informe, immédiatement, le wali » (art. 27 et 35) ; le directeur du PCF communal
rend compte « régulièrement » au wali (art. 37) ; le wali rend compte au ministre de l'Intérieur (art. 30).

Ce que fait l'application, et qui relève de ses CHOIX (OC-13 C5 ; point à confirmer n° 5 pour la fréquence) :
- au déclenchement d'un plan communal, le wali est toujours prévenu, même si un plan de wilaya est déjà actif : le plan
  communal est alors rattaché au plan de wilaya (voir `PlanService._informer_wali`) ;
- un point de situation part automatiquement, sans rédaction, au niveau supérieur : au wali pour un plan communal, au
  ministre (compte du niveau national) pour un plan de wilaya. Il part à chaque changement de phase, puis toutes les
  N minutes depuis le dernier point envoyé (ou le déclenchement). L1 (11/12) : N dépend du rythme du plan
  (plans/delais.py, réglages de l'administrateur) : 2 h pour un plan critique en urgence, 6 h en urgence normale, 24 h
  en relèvement (qui prime). Un seul par période, même si deux planificateurs tournent en même temps (mise à jour
  conditionnelle) ;
- l'autorité du plan peut envoyer un point de plus (« Envoyer un point maintenant ») : motif prédéfini et précision
  dictée, deux envois espacés d'au moins ECART_MINUTES (contre le double clic) ;
- le contenu est repris du bilan des points de situation des modules (D37, `PointSituationService.donnees_bilan`) et
  figé au moment de l'envoi : chiffres, modules mobilisés, derniers points, besoins (missions prédéfinies), retard de
  la Protection civile. Jamais de nom de personne (choix de l'application ; loi 18-07, art. 9) ni de précision
  dictée par les modules ;
- aucun compte actif au niveau destinataire (par exemple aucun compte du ministre) : aucun compte n'est inventé. Le
  point est enregistré « à transmettre », l'autorité du plan en est prévenue et le télécharge (PDF) pour le
  transmettre par ses propres canaux ;
- plan national : hors du périmètre de l'application (wilaya et communes), rien n'est envoyé.

Droits (contrôlés ici) : lire un point = l'autorité du plan (ce qui part en son nom) ou l'autorité destinataire (ce
qu'elle reçoit) ; envoyer un point de plus = l'autorité du plan, tant qu'il est déclenché.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError, exiger_motif
from app.modules.auth.models import User
from app.modules.journal.fonctions import fonction
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.plans.delais import REGIME_LIBELLE, delai_point_superieur, regime
from app.modules.plans.destinataires import au_nom_de, autorites_crise, conduit_crise, informer_autorite_representee
from app.modules.plans.models import (
    MOTIFS_POINT_SUPERIEUR, ORIGINES_POINT_SUPERIEUR, Plan, PointSituation, PointSuperieur,
)
from app.modules.plans.points_situation import CHIFFRES, PointSituationService
from app.modules.plans.repository import PlanRepository
from app.modules.rapports.pdf import _Pdf, _date, _ligne, _section, _tableau, latin1
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import territoires_concernes

# Intervalle par défaut (minutes) de l'urgence normale : 6 h, point à confirmer n° 5 de l'OC-13 ; réglable par
# l'administrateur. L1 : les autres rythmes (critique, relèvement) sont dans plans/delais.py.
INTERVALLE_DEFAUT = 360
# Écart minimal entre deux points envoyés pour un même plan par l'autorité (choix de l'application, contre le double
# clic ; un point vient peut-être de partir au changement de phase).
ECART_MINUTES = 5
PRECISION_MAX = 500

_PHASE_NOM = {"urgence": "phase d'urgence", "evaluation": "phase d'évaluation et de contrôle",
              "rehabilitation": "phase de relèvement"}
_CHIFFRE_LIBELLE = {"deces": "décès", "blesses": "blessé(s)", "disparus": "disparu(s)", "sinistres": "sinistré(s)",
                    "heberges": "hébergé(s)"}


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _iso(value: datetime | None) -> str | None:
    value = _aware(value)
    return value.isoformat() if value else None


def _initiale(texte: str) -> str:
    return texte[:1].lower() + texte[1:]


def _duree(minutes: int) -> str:
    heures, reste = divmod(int(minutes), 60)
    if not heures:
        return f"{reste} min"
    return f"{heures} h" + (f" {reste:02d}" if reste else "")


def destinataire_libelle(niveau: str, territoire: Territoire | None) -> str:
    """« Wali — Béjaïa » ou « Ministre de l'Intérieur » (fonction, jamais un nom)."""
    if niveau == "national":
        return "Ministre de l'Intérieur"
    return f"Wali — {territoire.nom}" if territoire is not None else "Wali"


def chiffres_texte(chiffres: dict) -> str:
    return ", ".join(f"{int(chiffres.get(k) or 0)} {_CHIFFRE_LIBELLE[k]}" for k in CHIFFRES)


class PointSuperieurService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = PlanRepository(db)
        self.territoires = TerritoireRepository(db)

    # ------------------------------------------------------------------ destination

    def destination(self, plan: Plan) -> tuple[str, Territoire | None] | None:
        """(niveau, territoire) du destinataire : la wilaya du plan communal, le niveau national pour un plan de
        wilaya ; None pour un plan national (hors périmètre)."""
        if plan.niveau == "commune":
            return "wilaya", plan.territoire.parent
        if plan.niveau == "wilaya":
            return "national", plan.territoire.parent or self.territoires.national()
        return None

    def comptes_destinataires(self, plan: Plan) -> list[User]:
        dest = self.destination(plan)
        if dest is None or dest[1] is None:
            return []
        return autorites_crise(self.db, dest[1])

    def intervalle_minutes(self, plan: Plan) -> int:
        """Intervalle des points envoyés au niveau supérieur pour ce plan (rythme : gravité et phase)."""
        return delai_point_superieur(self.repo.parametres(), plan)

    # ------------------------------------------------------------------ contenu (figé à l'envoi)

    @staticmethod
    def _point(p: PointSituation) -> dict:
        t = p.territoire
        return {
            "module_numero": p.module.numero,
            "module_nom": p.module.nom,
            "module_nom_arabe": p.module.nom_arabe or "",
            "territoire_id": t.id,
            "territoire": t.nom,
            "latitude": t.latitude,
            "longitude": t.longitude,
            "cree_le": _iso(p.cree_le),
            **{k: int(getattr(p, k) or 0) for k in CHIFFRES},
            # Moyens choisis dans l'inventaire et missions prédéfinies : jamais la précision dictée (texte libre).
            "moyens": [{"libelle": m.libelle, "quantite": m.quantite} for m in p.moyens_lignes],
            "besoins": [
                {"module_numero": b.module.numero, "module_nom": b.module.nom,
                 "module_nom_arabe": b.module.nom_arabe or "",
                 "missions": [m["texte"] for m in b.missions or []],
                 # Codes des missions (référentiel des renforts) : leur texte n'existe qu'en français pour l'instant.
                 "missions_codes": [m.get("code", "") for m in b.missions or []]}
                for b in p.besoins_lignes
            ],
        }

    def contenu(self, plan: Plan, now: datetime) -> dict:
        bilan = PointSituationService(self.db).donnees_bilan(plan, now)
        derniers = [self._point(p) for p in bilan["derniers_points"]]
        pc = bilan["protection_civile"]
        # Modules mobilisés en ce moment (une ligne par module, même s'il a été mobilisé plusieurs fois).
        mobilises: dict[int, dict] = {}
        # (Lu en base : au changement de phase, la collection plan.modules déjà chargée ne voit pas les nouveaux.)
        for mm in self.repo.active_modules(plan.id):
            mobilises.setdefault(mm.module.numero, {
                "numero": mm.module.numero, "nom": mm.module.nom, "nom_arabe": mm.module.nom_arabe or "",
                "supplementaire": bool(mm.supplementaire),
                # L1 : en attente (il se prépare) ou engagé sur le terrain.
                "etat": mm.etat or "engage",
            })
        # Besoins de tous les derniers points, regroupés par module visé.
        besoins: dict[int, dict] = {}
        for point in derniers:
            for b in point["besoins"]:
                ligne = besoins.setdefault(b["module_numero"], {
                    "module_numero": b["module_numero"], "module_nom": b["module_nom"],
                    "module_nom_arabe": b.get("module_nom_arabe", ""), "demandeurs": [], "missions": [],
                })
                if point["module_numero"] not in ligne["demandeurs"]:
                    ligne["demandeurs"].append(point["module_numero"])
                for m in b["missions"]:
                    if m not in ligne["missions"]:
                        ligne["missions"].append(m)
        englobant = plan.plan_englobant if plan.plan_englobant is not None and plan.plan_englobant.actif else None
        return {
            "plan": {
                "id": plan.id, "reference": plan.reference, "libelle": plan.libelle, "niveau": plan.niveau,
                "territoire": plan.territoire.nom, "territoire_id": plan.territoire_id,
                "latitude": plan.territoire.latitude, "longitude": plan.territoire.longitude,
                "type_code": plan.type_code, "type_libelle": plan.type_ref.libelle if plan.type_ref else plan.type_code,
                "phase": plan.phase, "declenche_le": _iso(plan.declenche_le), "exercice": bool(plan.exercice),
                # L1 : gravité du plan et rythme des points (critique, normale, relèvement).
                "gravite": plan.gravite or "normale", "regime": regime(plan),
                "plan_englobant": {"reference": englobant.reference, "libelle": englobant.libelle} if englobant else None,
                "plans_englobes": [
                    {"reference": p.reference, "libelle": p.libelle, "phase": p.phase}
                    for p in plan.plans_englobes if p.actif
                ],
            },
            "emetteur": fonction(plan.declenche_par) if plan.declenche_par else "",
            "protection_civile": self._point(pc) if pc is not None else None,
            "derniers_points": derniers,
            "modules_mobilises": sorted(mobilises.values(), key=lambda m: m["numero"]),
            "besoins": sorted(besoins.values(), key=lambda b: b["module_numero"]),
            "intervalle_points_minutes": bilan["intervalle_minutes"],
            "intervalle_superieur_minutes": self.intervalle_minutes(plan),
            "retard_minutes": bilan["retard_minutes"],
        }

    # ------------------------------------------------------------------ envoi

    def _message(self, plan: Plan, point: PointSuperieur) -> str:
        c = point.contenu
        if point.origine == "phase":
            pourquoi = f"passage en {_PHASE_NOM.get(point.phase, 'phase suivante')}"
        elif point.origine == "intervalle":
            pourquoi = (f"point régulier (toutes les {_duree(self.intervalle_minutes(plan))}, rythme : "
                        f"{REGIME_LIBELLE[regime(plan)]})")
        else:
            pourquoi = f"envoyé par l'autorité du plan, motif « {MOTIFS_POINT_SUPERIEUR.get(point.motif_code or '', '')} »"
        pc = c.get("protection_civile")
        chiffres = (f"Protection civile ({pc['territoire']}) : {chiffres_texte(pc)}" if pc
                    else "aucun point de la Protection civile pour l'instant")
        modules = len({p["module_numero"] for p in c.get("derniers_points", [])})
        besoins = [str(b["module_numero"]) for b in c.get("besoins", [])]
        type_ = c["plan"].get("type_libelle", "").lower()
        texte = (f"Point de situation du {_initiale(plan.libelle)} ({type_}), {_PHASE_NOM.get(point.phase, point.phase)}"
                 f" : {pourquoi}. {chiffres}. {modules} module(s) ont rendu compte"
                 + (f" ; besoins envers les modules {', '.join(besoins)}" if besoins else "") + ".")
        englobant = c["plan"].get("plan_englobant")
        if englobant:
            texte += f" Plan rattaché au {_initiale(englobant['libelle'])}."
        retard = c.get("retard_minutes")
        if retard:
            texte += f" Point de la Protection civile en retard de {retard} min."
        return texte

    def _envoyer(
        self, plan: Plan, origine: str, now: datetime, auteur: User | None = None, motif_code: str | None = None,
        precision: str = "", phase_precedente: str | None = None,
    ) -> PointSuperieur:
        """Enregistre le point, prévient l'autorité destinataire (ou, à défaut de compte, l'autorité du plan) et
        journalise. L'appelant a vérifié la destination et marqué la période (plans.point_superieur_le)."""
        niveau, territoire = self.destination(plan)
        point = PointSuperieur(
            plan_id=plan.id, destinataire_niveau=niveau,
            destinataire_territoire_id=territoire.id if territoire is not None else None,
            origine=origine, phase=plan.phase, phase_precedente=phase_precedente, cree_le=now,
            envoye_par_id=auteur.id if auteur else None, motif_code=motif_code, precision=precision,
            contenu=self.contenu(plan, now),
        )
        self.db.add(point)
        self.db.flush()
        message = self._message(plan, point)
        destinataires = autorites_crise(self.db, territoire) if territoire is not None else []
        notes = notifier(self.db, destinataires, Evenement.POINT_SUPERIEUR, message, "point_superieur", point.id,
                         exercice=plan.exercice)
        point.destinataires = len(notes)
        if not notes:
            # Aucun compte actif au niveau supérieur (par exemple aucun compte du ministre) : on n'en invente pas.
            # L'autorité du plan transmet le point par ses canaux (document à télécharger).
            notifier(
                self.db, autorites_crise(self.db, plan.territoire), Evenement.POINT_SUPERIEUR_A_TRANSMETTRE,
                f"Point de situation destiné au {_initiale(destinataire_libelle(niveau, territoire))} enregistré "
                f"({point.reference}) : aucun compte de cette autorité dans l'application. Téléchargez-le et "
                "transmettez-le par vos canaux.",
                "point_superieur", point.id, exercice=plan.exercice,
            )
        journaliser(
            self.db, auteur, "POINT_SUPERIEUR", "plan", plan.id, point=point.id, origine=origine, destinataire=niveau,
            phase=plan.phase, de=phase_precedente, destinataires=len(notes), motif_code=motif_code,
            **(au_nom_de(auteur, plan.territoire, self.db) if auteur is not None else {}),
        )
        if auteur is not None:
            informer_autorite_representee(
                self.db, auteur, plan.territoire,
                f"Point de situation {point.reference} envoyé au {_initiale(destinataire_libelle(niveau, territoire))}",
                "point_superieur", point.id, exercice=plan.exercice,
            )
        self.db.flush()
        return point

    def _marquer(self, plan: Plan, avant: datetime | None, now: datetime) -> bool:
        """Mise à jour conditionnelle de plans.point_superieur_le : vraie seulement si personne n'a envoyé de point
        pour ce plan entre-temps (deux planificateurs, un changement de phase pendant la tâche) et s'il est déclenché."""
        condition = Plan.point_superieur_le.is_(None) if avant is None else Plan.point_superieur_le == avant
        resultat = self.db.execute(
            update(Plan).where(Plan.id == plan.id, Plan.etat == "declenche", condition)
            .values(point_superieur_le=now).execution_options(synchronize_session=False)
        )
        if resultat.rowcount != 1:
            self.db.expire(plan)
            return False
        set_committed_value(plan, "point_superieur_le", now)
        return True

    def au_changement_de_phase(self, plan: Plan, ancienne: str, now: datetime | None = None) -> PointSuperieur | None:
        """Appelé par PlanService.changer_phase (dans sa transaction) : un point part à chaque changement de phase."""
        if self.destination(plan) is None:
            return None
        now = now or _now()
        plan.point_superieur_le = now
        self.db.flush()
        return self._envoyer(plan, "phase", now, phase_precedente=ancienne)

    def envoyer_periodiques(self, now: datetime | None = None) -> list[int]:
        """Tâche périodique : un point pour chaque plan déclenché dont le dernier point au niveau supérieur (ou le
        déclenchement) date d'au moins un intervalle. Renvoie les identifiants des points envoyés."""
        now = now or _now()
        envoyes: list[int] = []
        with atomic(self.db):
            for plan in self.repo.actives():
                if self.destination(plan) is None:
                    continue
                # L1 : rythme propre à chaque plan (gravité, phase).
                intervalle = timedelta(minutes=self.intervalle_minutes(plan))
                avant = plan.point_superieur_le
                if now - _aware(avant or plan.declenche_le) < intervalle:
                    continue
                if not self._marquer(plan, avant, now):
                    continue
                envoyes.append(self._envoyer(plan, "intervalle", now).id)
            self.db.flush()
        return envoyes

    def envoyer_maintenant(self, plan_id: int, user: User, motif_code: str, precision: str = "",
                           now: datetime | None = None) -> PointSuperieur:
        """L'autorité du plan envoie un point de plus au niveau supérieur (motif prédéfini, précision dictée)."""
        plan = self._plan_visible(plan_id, user)
        if not conduit_crise(user, plan.territoire, self.db):
            raise PermissionDeniedError("Seule l'autorité du plan (ou son représentant) envoie un point de situation au niveau supérieur.")
        if not plan.actif:
            raise ConflictError("Ce plan est levé : le rapport de levée a remplacé les points de situation.")
        if self.destination(plan) is None:
            raise BusinessRuleError("Un plan national n'a pas de niveau supérieur dans l'application.")
        libelle = MOTIFS_POINT_SUPERIEUR.get(motif_code)
        if libelle is None:
            raise BusinessRuleError("Motif inconnu.")
        texte = (precision or "").strip()[:PRECISION_MAX]
        if motif_code == "autre":
            texte = exiger_motif(texte)
        now = now or _now()
        with atomic(self.db):
            avant = plan.point_superieur_le
            if avant is not None and now - _aware(avant) < timedelta(minutes=ECART_MINUTES):
                ecoule = int((now - _aware(avant)).total_seconds() // 60)
                raise ConflictError(
                    f"Un point de situation est parti il y a {ecoule} min : attendez {ECART_MINUTES} min entre deux "
                    "envois."
                )
            if not self._marquer(plan, avant, now):
                raise ConflictError("Un point de situation vient de partir pour ce plan : rechargez la page.")
            point = self._envoyer(plan, "manuel", now, auteur=user, motif_code=motif_code, precision=texte)
        self.db.refresh(point)
        return point

    # ------------------------------------------------------------------ lecture

    def _plan_visible(self, plan_id: int, user: User) -> Plan:
        plan = self.repo.get(plan_id)
        if plan is None:
            raise NotFoundError("Plan introuvable.")
        if user.role_code != RoleCode.MINISTRE and plan.territoire_id not in territoires_concernes(self.db, user):
            raise NotFoundError("Plan introuvable.")
        return plan

    def _autorite(self, user: User) -> Territoire:
        # L2 : l'autorité de son territoire, ou son représentant en cours (même territoire).
        if user.territoire is None or not conduit_crise(user, user.territoire, self.db):
            raise PermissionDeniedError(
                "Les points de situation au niveau supérieur sont réservés aux autorités (président de l'APC, wali, "
                "ministre)."
            )
        return user.territoire

    def sens(self, point: PointSuperieur, user: User) -> str | None:
        """« envoye » : l'autorité du plan ; « recu » : l'autorité destinataire ; None : ni l'une ni l'autre."""
        if conduit_crise(user, point.plan.territoire, self.db):
            return "envoye"
        if point.destinataire_territoire is not None and conduit_crise(user, point.destinataire_territoire, self.db):
            return "recu"
        return None

    def lister(self, user: User, sens: str = "tous", plan_id: int | None = None, limit: int | None = None,
               offset: int = 0) -> list[PointSuperieur]:
        """Points reçus par l'autorité, envoyés en son nom, ou les deux ; du plus récent au plus ancien."""
        territoire = self._autorite(user)
        recus = PointSuperieur.destinataire_territoire_id == territoire.id
        envoyes = PointSuperieur.plan_id.in_(select(Plan.id).where(Plan.territoire_id == territoire.id))
        condition = recus if sens == "recus" else envoyes if sens == "envoyes" else or_(recus, envoyes)
        stmt = select(PointSuperieur).where(condition)
        if plan_id is not None:
            stmt = stmt.where(PointSuperieur.plan_id == plan_id)
        stmt = stmt.order_by(PointSuperieur.cree_le.desc(), PointSuperieur.id.desc())
        if limit is not None:
            stmt = stmt.limit(limit).offset(offset)
        return list(self.db.scalars(stmt))

    def detail(self, point_id: int, user: User) -> PointSuperieur:
        self._autorite(user)
        point = self.db.get(PointSuperieur, point_id)
        if point is None or self.sens(point, user) is None:
            raise NotFoundError("Point de situation introuvable.")
        return point

    def du_plan(self, plan_id: int, user: User, now: datetime | None = None) -> dict:
        """Onglet du suivi d'un plan : points envoyés au niveau supérieur, prochain envoi automatique, envoi possible."""
        plan = self._plan_visible(plan_id, user)
        self._autorite(user)
        dest = self.destination(plan)
        emetteur = conduit_crise(user, plan.territoire, self.db)
        recepteur = dest is not None and dest[1] is not None and conduit_crise(user, dest[1], self.db)
        if not emetteur and not recepteur:
            raise PermissionDeniedError(
                "Les points de situation de ce plan sont réservés à son autorité et à l'autorité destinataire."
            )
        with atomic(self.db):
            intervalle = self.intervalle_minutes(plan)
        dernier = _aware(plan.point_superieur_le)
        prochain = None
        if plan.actif and dest is not None:
            prochain = (dernier or _aware(plan.declenche_le)) + timedelta(minutes=intervalle)
        return {
            "plan": plan,
            "destination": dest,
            "comptes_destinataires": len(self.comptes_destinataires(plan)),
            "intervalle_minutes": intervalle,
            "gravite": plan.gravite or "normale",
            "regime": regime(plan),
            "dernier_le": dernier,
            "prochain_le": prochain,
            "peut_envoyer": emetteur and plan.actif and dest is not None,
            "sens": "envoye" if emetteur else "recu",
            "points": self.lister(user, "tous", plan_id=plan.id),
        }


# ---------------------------------------------------------------------- document (PDF)


def point_pdf(point: PointSuperieur, compression: bool = True) -> bytes:
    """Document du point, à transmettre par l'autorité du plan quand aucun compte du destinataire n'existe (ou à
    archiver). Contenu figé à l'envoi ; polices de base (texte ramené en latin-1, comme le rapport de levée)."""
    c = point.contenu or {}
    plan = c.get("plan", {})
    exercice = "[EXERCICE] " if plan.get("exercice") else ""
    pdf = _Pdf(format="A4")
    pdf.set_compression(compression)
    pdf.titre = f"{point.reference} {exercice}".strip()
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.multi_cell(0, 8, latin1(f"{exercice}Point de situation - {plan.get('libelle', '')}"), new_x="LMARGIN",
                   new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    base = "décret n° 19-59, art. 30" if point.destinataire_niveau == "national" else "décret n° 19-59, art. 35 et 37"
    pdf.cell(0, 6, latin1(f"Destinataire : {destinataire_libelle(point.destinataire_niveau, point.destinataire_territoire)}"
                          f" ({base})"), new_x="LMARGIN", new_y="NEXT")
    if point.a_transmettre:
        pdf.set_font("Helvetica", "B", 10)
        pdf.multi_cell(0, 6, latin1("Aucun compte de cette autorité dans l'application : document à transmettre par "
                                    "l'autorité du plan."), new_x="LMARGIN", new_y="NEXT")

    _section(pdf, "1. Envoi")
    _ligne(pdf, "Référence", point.reference)
    _ligne(pdf, "Date", _date(_iso(point.cree_le)))
    _ligne(pdf, "Origine", ORIGINES_POINT_SUPERIEUR.get(point.origine, point.origine))
    if point.origine == "phase":
        _ligne(pdf, "Phase", f"{_PHASE_NOM.get(point.phase_precedente or '', '-')} -> {_PHASE_NOM.get(point.phase, '-')}")
    else:
        _ligne(pdf, "Phase", _PHASE_NOM.get(point.phase, point.phase))
    if point.origine == "manuel":
        _ligne(pdf, "Motif", MOTIFS_POINT_SUPERIEUR.get(point.motif_code or "", ""))
        if point.precision:
            _ligne(pdf, "Précision", point.precision)
    _ligne(pdf, "Au nom de", c.get("emetteur") or "-")

    _section(pdf, "2. Le plan")
    _ligne(pdf, "Référence", plan.get("reference"))
    _ligne(pdf, "Type de catastrophe", f"{plan.get('type_code', '')} - {plan.get('type_libelle', '')}")
    _ligne(pdf, "Déclenché le", _date(plan.get("declenche_le")))
    if plan.get("regime"):
        # L1 : gravité du plan et rythme des points de situation (point d'avant le 11/12 : rien n'est affiché).
        _ligne(pdf, "Rythme des points", REGIME_LIBELLE.get(plan["regime"], plan["regime"]))
    if plan.get("plan_englobant"):
        _ligne(pdf, "Rattaché au", plan["plan_englobant"]["libelle"])
    if plan.get("plans_englobes"):
        _ligne(pdf, "Plans englobés", ", ".join(f"{p['libelle']} ({_PHASE_NOM.get(p['phase'], p['phase'])})"
                                              for p in plan["plans_englobes"]))
    _ligne(pdf, "Modules mobilisés", ", ".join(
        f"{m['numero']}{' (supplémentaire)' if m.get('supplementaire') else ''}"
        f"{' (en attente)' if m.get('etat') == 'attente' else ''}" for m in c.get("modules_mobilises", [])
    ))

    _section(pdf, "3. Protection civile")
    pc = c.get("protection_civile")
    if pc:
        _ligne(pdf, "Dernier point", f"{_date(pc.get('cree_le'))} - {pc.get('territoire', '')}")
        _ligne(pdf, "Chiffres", chiffres_texte(pc))
    else:
        _ligne(pdf, "Dernier point", "Aucun point de la Protection civile.")
    if c.get("retard_minutes"):
        _ligne(pdf, "Retard", f"{c['retard_minutes']} min au-delà de l'intervalle de {c.get('intervalle_points_minutes')} min")

    _section(pdf, "4. Derniers points des modules")
    _tableau(
        pdf, ["Module", "Lieu", "Date", "Décès", "Blessés", "Disparus", "Sinistrés", "Hébergés"],
        [[f"{p['module_numero']}. {p['module_nom']}", p["territoire"], _date(p.get("cree_le")),
          *[p.get(k, 0) for k in CHIFFRES]] for p in c.get("derniers_points", [])],
        [52, 28, 28, 16, 16, 17, 17, 16],
    )

    _section(pdf, "5. Besoins exprimés")
    if not c.get("besoins"):
        pdf.cell(0, 6, latin1("Aucun besoin exprimé."), new_x="LMARGIN", new_y="NEXT")
    for b in c.get("besoins", []):
        demandeurs = ", ".join(str(n) for n in b.get("demandeurs", []))
        _ligne(pdf, f"Module {b['module_numero']}", f"{b['module_nom']} (demandé par le(s) module(s) {demandeurs})"
               + ("".join(f"\n- {m}" for m in b.get("missions", []))))
    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 8)
    pdf.multi_cell(0, 5, latin1("Point établi automatiquement à partir des points de situation des modules (OC-13 C5). "
                                "Aucun nom de personne (choix de l'application, loi 18-07)."),
                   new_x="LMARGIN", new_y="NEXT")
    sortie = pdf.output()
    return bytes(sortie)


__all__ = ["ECART_MINUTES", "INTERVALLE_DEFAUT", "PointSuperieurService", "destinataire_libelle", "point_pdf"]
