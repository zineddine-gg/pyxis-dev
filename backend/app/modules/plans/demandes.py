"""Demandes de déclenchement : création (hors de contrôle, demande du niveau supérieur), traitement
par l'autorité et relance périodique (RG-O07, RG-O08)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError, exiger_motif
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.plans.destinataires import (
    au_nom_de, autorites_crise, conduit_crise, delegation_de, informer_autorite_representee, represente,
)
from app.modules.plans.models import NIVEAU_LIBELLE, ORIGINES, DemandeDeclenchement, Plan
from app.modules.plans.repository import PlanRepository
from app.modules.plans.service import PlanService

# Qui peut demander le plan du niveau supérieur : le président de l'APC (wilaya), le wali (national).
_DEMANDE_SUPERIEURE = {RoleCode.PRESIDENT_APC: "demande_apc", RoleCode.WALI: "demande_wali"}


def _now() -> datetime:
    return datetime.now(UTC)


class DemandeService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = PlanRepository(db)
        self.plans = PlanService(db)

    # ------------------------------------------------------------------ lecture

    def list_for(
        self, user: User, etat: str | None = None, limit: int | None = None, offset: int = 0
    ) -> list[DemandeDeclenchement]:
        """L'autorité voit les demandes adressées à son territoire et celles qu'elle a faites. L2 : aussi celles faites en
        son nom par son représentant ; le représentant en cours voit celles de l'autorité qu'il représente."""
        if user.territoire_id is None:
            return []
        return self.repo.demandes({user.territoire_id}, etat, limit=limit, offset=offset, auteur_ids=self._comptes(user))

    def _comptes(self, user: User) -> set[int]:
        """Le compte lui-même et, pendant sa délégation, l'autorité qu'il représente."""
        ids = {user.id}
        d = delegation_de(self.db, user)
        if d is not None:
            ids.add(d.autorite_id)
        return ids

    def _concerne(self, demande: DemandeDeclenchement, user: User) -> bool:
        """Demande adressée au territoire du compte, faite par lui ou en son nom (ou au nom de l'autorité qu'il
        représente)."""
        if demande.territoire_id == user.territoire_id:
            return True
        ids = self._comptes(user)
        return demande.auteur_id in ids or demande.au_nom_de_id in ids

    def get(self, demande_id: int) -> DemandeDeclenchement:
        demande = self.repo.get_demande(demande_id)
        if demande is None:
            raise NotFoundError("Demande introuvable.")
        return demande

    def get_for(self, demande_id: int, user: User) -> DemandeDeclenchement:
        demande = self.get(demande_id)
        if not self._concerne(demande, user):
            raise NotFoundError("Demande introuvable.")
        return demande

    def peut_traiter(self, user: User, demande: DemandeDeclenchement) -> bool:
        return demande.etat == "en_attente" and conduit_crise(user, demande.territoire, self.db)

    # ------------------------------------------------------------------ création

    def creer_hors_controle(self, intervention, auteur: User, motif: str) -> DemandeDeclenchement | None:
        """Demande au président de l'APC de la commune, sauf si une demande est déjà en attente (RG-O07).

        Appelée par le service des interventions, dans sa transaction.

        L1 (11/12) : seul un plan communal du MÊME type de catastrophe rend la demande sans objet ; un plan d'un autre
        type (inondation en cours, feu de forêt signalé) n'empêche pas de demander le plan de ce type. Un signalement
        sans type : tout plan communal actif le couvre (comme avant)."""
        signalement = intervention.signalement
        commune = signalement.commune_ref
        # Lot 1 (18/12) : même nature de bout en bout. Un signalement d'exercice demande le plan d'EXERCICE (seul un
        # plan d'exercice du même type le rend sans objet) ; un vrai signalement demande le vrai plan (un exercice en
        # cours ne le bloque jamais).
        exercice = bool(signalement.exercice)
        couvrant = (self.plan_couvrant(commune.id, signalement.type_code, exercice=exercice)
                    if commune is not None else None)
        if commune is None or couvrant is not None:
            # Un plan communal de ce type est déjà actif : le module y est mobilisé, pas de nouvelle demande.
            return None
        existing = self.repo.pending(commune.id, signalement.id)
        if existing:
            return existing[0]
        demande = self.repo.add(
            DemandeDeclenchement(
                niveau="commune",
                territoire_id=commune.id,
                origine="hors_controle",
                auteur_id=auteur.id,
                intervention_id=intervention.id,
                signalement_id=signalement.id,
                type_code=signalement.type_code,
                exercice=exercice,
                motif=motif,
            )
        )
        self.db.refresh(demande)
        apcs = autorites_crise(self.db, commune)
        notifier(
            self.db, apcs, Evenement.DEMANDE_DECLENCHEMENT,
            f"{auteur.nom_complet} ({auteur.role.libelle}) demande le déclenchement du plan ORSEC communal "
            f"({commune.nom}) : situation hors de contrôle (module {intervention.module.numero}, "
            f"{signalement.reference}). Motif : {motif}",
            "demande", demande.id, exercice=exercice,
        )
        journaliser(
            self.db, auteur, "DEMANDE_CREEE", "demande", demande.id, origine="hors_controle",
            commune=commune.nom, intervention=intervention.id, autorites=[a.id for a in apcs],
        )
        return demande

    def plan_couvrant(self, territoire_id: int, type_code: str | None, exercice: bool | None = None) -> Plan | None:
        """Plan actif de ce type sur ce territoire ; sans type, n'importe quel plan actif (le plus récent). Lot 1 :
        `exercice` choisit la nature (réel ou exercice) ; sans elle, le plan réel passe avant l'exercice."""
        if type_code is not None:
            return self.repo.actif_du_type(territoire_id, type_code, exercice=exercice)
        plans = self.repo.actifs_sur(territoire_id)
        if exercice is not None:
            plans = [p for p in plans if bool(p.exercice) == exercice]
        return plans[0] if plans else None

    def demander_niveau_superieur(self, auteur: User, motif: str, type_code: str | None = None) -> DemandeDeclenchement:
        """Le président de l'APC demande le plan de wilaya ; le wali demande le plan national. L2 : son représentant en
        cours le peut aussi, au nom de l'autorité.

        L1 (11/12) : la demande porte sur un type de catastrophe. Sans type précisé, celui du plan actif du territoire
        s'il n'y en a qu'un ; avec plusieurs plans actifs, l'autorité doit choisir. Refus (409) seulement si le plan
        de ce type est déjà actif au niveau supérieur, ou si une demande de ce type y attend déjà."""
        territoire = auteur.territoire
        autorite = represente(auteur, territoire, self.db) if territoire is not None else None
        origine = _DEMANDE_SUPERIEURE.get(autorite.role_code) if autorite is not None else None
        if origine is None or territoire is None or territoire.parent is None:
            raise PermissionDeniedError("Seuls le président de l'APC et le wali demandent le plan du niveau supérieur.")
        texte = exiger_motif(motif)
        cible = territoire.parent
        propres = self.repo.actifs_sur(territoire.id)
        if type_code is None and len(propres) > 1:
            raise BusinessRuleError(
                f"Plusieurs plans sont actifs sur {territoire.nom} : précisez le type de catastrophe de la demande."
            )
        type_code = type_code or (propres[0].type_code if propres else None)
        type_ = self.plans.modules.get_type(type_code) if type_code else None
        if type_ is None:
            raise NotFoundError("Précisez le type de catastrophe.")
        propre = next((p for p in propres if p.type_code == type_code), None)
        # Lot 1 (18/12) : même nature de bout en bout : depuis un plan d'exercice, la demande est d'exercice.
        exercice = bool(propre and propre.exercice)
        # Suite 2, tâche 14 : un exercice en cours au niveau supérieur ne bloque pas la demande du plan réel. Lot 1 : une
        # demande d'exercice en attente ne bloque pas non plus une vraie demande (et inversement).
        if self.repo.actif_du_type(cible.id, type_code, exercice=exercice) is not None:
            raise ConflictError(f"Un plan « {type_.libelle.lower()} » est déjà actif sur {cible.nom}.")
        if any(d.type_code in (None, type_code) and bool(d.exercice) == exercice
               for d in self.repo.pending(cible.id, any_signalement=True)):
            raise ConflictError(f"Une demande « {type_.libelle.lower()} » est déjà en attente pour {cible.nom}.")
        with atomic(self.db):
            demande = self.repo.add(
                DemandeDeclenchement(
                    niveau=cible.type,
                    territoire_id=cible.id,
                    origine=origine,
                    auteur_id=auteur.id,
                    au_nom_de_id=autorite.id,
                    type_code=type_code,
                    exercice=exercice,
                    motif=texte,
                )
            )
            self.db.refresh(demande)
            notifier(
                self.db, autorites_crise(self.db, cible), Evenement.DEMANDE_DECLENCHEMENT,
                f"{autorite.role.libelle} de {territoire.nom} demande le plan {NIVEAU_LIBELLE[cible.type]} ({cible.nom}). Motif : {texte}",
                "demande", demande.id, exercice=demande.exercice,
            )
            journaliser(self.db, auteur, "DEMANDE_CREEE", "demande", demande.id, origine=origine, territoire=cible.nom,
                        **au_nom_de(auteur, territoire, self.db))
            informer_autorite_representee(
                self.db, auteur, territoire,
                f"Demande {demande.reference} du plan {NIVEAU_LIBELLE[cible.type]} ({cible.nom}) envoyée (motif : {texte})",
                "demande", demande.id, exercice=demande.exercice,
            )
        return demande

    # ------------------------------------------------------------------ traitement (RG-O08)

    def traiter(
        self, demande_id: int, autorite: User, accepter: bool, motif: str | None = None, type_code: str | None = None,
        gravite: str | None = None, evacuation: dict | None = None, evacuation_exigee: bool = False,
    ) -> tuple[DemandeDeclenchement, Plan | None]:
        demande = self.get(demande_id)
        if not conduit_crise(autorite, demande.territoire, self.db):
            raise PermissionDeniedError("Cette demande relève d'une autre autorité.")
        if demande.etat != "en_attente":
            raise ConflictError("Cette demande a déjà été traitée.")
        # Lot 0 (18/12, choix de l'application, décision du chef de projet) : les modules mobilisés sont ceux prévus
        # pour le type de catastrophe de la demande ; l'autorité qui accepte ne peut pas changer ce type (ce qui
        # changerait les modules). Une demande sans type garde le type choisi à l'acceptation.
        if accepter and type_code and demande.type_code and type_code != demande.type_code:
            raise ConflictError(
                "Le type de catastrophe est celui de la demande : il ne peut pas être changé à l'acceptation."
            )
        if accepter:
            # Relecture des lots 0-1 : une demande d'exercice dont l'exercice est terminé ne déclenche plus rien.
            from app.modules.exercices.service import exiger_exercice_en_cours_pour_demande

            exiger_exercice_en_cours_pour_demande(self.db, demande)
        plan = None
        with atomic(self.db):
            if accepter:
                plan = self.plans.declencher(
                    autorite,
                    type_code or demande.type_code,
                    (motif or "").strip() or demande.motif or ORIGINES[demande.origine],
                    exercice=demande.exercice,
                    demande=demande,
                    territoire=demande.territoire,
                    gravite=gravite,
                    evacuation=evacuation,
                    evacuation_exigee=evacuation_exigee,
                )
                demande.etat = "acceptee"
            else:
                demande.motif_refus = exiger_motif(motif)
                demande.etat = "refusee"
            demande.traitee_le = _now()
            demande.traitee_par_id = autorite.id
            if demande.auteur is not None:
                decision = "acceptée : plan déclenché" if accepter else f"refusée ({demande.motif_refus})"
                # Le PCF qui a demandé et le PCO de l'intervention connaissent la décision du maire.
                informes = [demande.auteur] + ([demande.intervention.responsable] if demande.intervention else [])
                # L2 : demande faite au nom d'une autorité (P/APC, wali) : l'autorité et son représentant en cours
                # l'apprennent aussi, même si c'est le représentant qui l'avait faite (ou l'inverse).
                if demande.au_nom_de is not None and demande.au_nom_de.territoire is not None:
                    informes += [demande.au_nom_de, *autorites_crise(self.db, demande.au_nom_de.territoire)]
                notifier(
                    self.db, informes, Evenement.DEMANDE_TRAITEE,
                    f"Votre demande {demande.reference} ({demande.territoire.nom}) a été {decision}.",
                    "plan" if plan else "demande", plan.id if plan else demande.id, exercice=demande.exercice,
                )
            journaliser(
                self.db, autorite, "DEMANDE_ACCEPTEE" if accepter else "DEMANDE_REFUSEE", "demande", demande.id,
                plan=plan.id if plan else None, motif_refus=demande.motif_refus,
                **au_nom_de(autorite, demande.territoire, self.db),
            )
            if not accepter:
                # Acceptée : le déclenchement prévient déjà l'autorité représentée (PlanService.declencher).
                informer_autorite_representee(
                    self.db, autorite, demande.territoire,
                    f"Demande {demande.reference} ({demande.territoire.nom}) refusée (motif : {demande.motif_refus})",
                    "demande", demande.id, exercice=demande.exercice,
                )
        self.db.refresh(demande)
        return demande, plan

    # ------------------------------------------------------------------ relance (tâche périodique)

    def relancer(self, now: datetime | None = None) -> list[DemandeDeclenchement]:
        """Renotifie l'autorité des demandes restées sans réponse au-delà du délai de relance."""
        now = now or _now()
        with atomic(self.db):
            delai = timedelta(minutes=self.repo.parametres().delai_relance_minutes)
            relancees = self.repo.overdue(now - delai)
            for demande in relancees:
                demande.relances += 1
                demande.derniere_relance_le = now
                notifier(
                    self.db, autorites_crise(self.db, demande.territoire), Evenement.RELANCE_DEMANDE,
                    f"Relance n° {demande.relances} : la demande {demande.reference} de déclenchement du plan "
                    f"{NIVEAU_LIBELLE[demande.niveau]} ({demande.territoire.nom}) attend votre décision.",
                    "demande", demande.id, exercice=demande.exercice,
                )
                journaliser(self.db, None, "DEMANDE_RELANCEE", "demande", demande.id, relances=demande.relances)
        return relancees
