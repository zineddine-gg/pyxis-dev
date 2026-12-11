"""Tests unitaires de la couche métier (sans HTTP) : routage, décision, intervention, hors de contrôle,
relance, déclenchement, journal."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text

from app.core.exceptions import ConflictError, MotifRequisError, PermissionDeniedError
from app.modules.auth.repository import UserRepository
from app.modules.interventions.service import InterventionService
from app.modules.journal.models import Journal, JournalImmuable
from app.modules.notifications.models import Notification
from app.modules.plans.demandes import DemandeService
from app.modules.plans.repository import PlanRepository
from app.modules.plans.service import PlanService
from app.modules.signalements.models import Routage
from app.modules.signalements.schemas import SignalementIn
from app.modules.signalements.service import SignalementService
from app.modules.territoires.repository import TerritoireRepository


@pytest.fixture
def ctx(demo, db):
    users = UserRepository(db)
    communes = {c.nom[8]: c for c in TerritoireRepository(db).list("commune") if c.nom.startswith("Commune ")}

    class Ctx:
        def user(self, name):
            return users.get_by_email(f"{name}@cadm.dz")

        def commune(self, lettre):
            return communes[lettre]

        def signaler(self, lettre="A", categorie="incendie_foret"):
            data = SignalementIn(categorie=categorie, description="Feu de forêt qui progresse vers le village.",
                                 commune_id=communes[lettre].id)
            return SignalementService(db).create(self.user("citoyen.a"), data)

        def notifs(self, name):
            uid = self.user(name).id
            return list(db.scalars(select(Notification).where(Notification.destinataire_id == uid)))

        def intervention_hors_controle(self, lettre="A"):
            """PCO : confirme, intervient, déclare hors de contrôle ; PCF : demande le plan au maire."""
            s = self.signaler(lettre)
            resp = self.user(f"resp.m1.{lettre.lower()}")
            SignalementService(db).confirmer(s.id, resp, 3)
            agents = [self.user(f"agent{r}.m1.{lettre.lower()}").id for r in (1, 2)]
            intervention = InterventionService(db).lancer(s.id, resp, agents)
            InterventionService(db).declarer_hors_controle(intervention.id, resp, "Le feu gagne les maisons.")
            return InterventionService(db).demander_plan(intervention.id, self.user("directeur.m1"), "Le PCO est dépassé.")

    return Ctx()


def test_routage_to_civil_protection_of_the_commune(ctx, db):
    s = ctx.signaler("A")
    dest = {r.destinataire.email for r in db.scalars(select(Routage).where(Routage.signalement_id == s.id))}
    assert dest == {"resp.m1.a@cadm.dz"}  # la Protection civile seule (OC-11)
    for autorite in ("apc.a", "wali", "ministre"):
        assert ctx.notifs(autorite) == []


def test_routage_fallback_to_the_nearest_pco_never_the_pcf(ctx, db):
    # Commune C : aucun PCO. L'alerte part vers le PCO de la Protection civile de la commune la plus proche (B) ;
    # le PCF (directeur.m1) ne reçoit jamais les alertes des citoyens.
    s = ctx.signaler("C")
    routages = list(db.scalars(select(Routage).where(Routage.signalement_id == s.id)))
    assert {(r.module.numero, r.destinataire.email) for r in routages} == {
        (1, "resp.m1.b@cadm.dz")
    }
    assert ctx.notifs("directeur.m1") == []
    # Le PCO de B prend en charge et envoie ses propres agents.
    resp = ctx.user("resp.m1.b")
    SignalementService(db).confirmer(s.id, resp, 3)
    intervention = InterventionService(db).lancer(s.id, resp, [ctx.user("agent1.m1.b").id])
    assert intervention.responsable_id == resp.id
    assert intervention.id in [i.id for i in InterventionService(db).list_for(resp)]


def test_first_to_confirm_takes_charge(ctx, db):
    s = ctx.signaler("A")
    confirmed = SignalementService(db).confirmer(s.id, ctx.user("resp.m1.a"), 3)
    assert confirmed.statut == "confirme" and confirmed.module.numero == 1 and confirmed.gravite == 3
    with pytest.raises(ConflictError):
        SignalementService(db).confirmer(s.id, ctx.user("resp.m1.a"), 2)
    with pytest.raises(PermissionDeniedError):
        SignalementService(db).confirmer(s.id, ctx.user("resp.m10.a"), 2)


def test_launch_requires_available_agents_of_same_module_and_commune(ctx, db):
    s = ctx.signaler("A")
    resp = ctx.user("resp.m1.a")
    SignalementService(db).confirmer(s.id, resp, 2)
    service = InterventionService(db)
    with pytest.raises(Exception, match="module"):
        service.lancer(s.id, resp, [ctx.user("agent1.m2.a").id])
    with pytest.raises(Exception, match="module"):
        service.lancer(s.id, resp, [ctx.user("agent1.m1.b").id])
    busy = ctx.user("agent2.m1.a")
    busy.disponible = False
    db.commit()
    with pytest.raises(Exception, match="disponible"):
        service.lancer(s.id, resp, [busy.id])
    intervention = service.lancer(s.id, resp, [ctx.user("agent1.m1.a").id])
    assert intervention.etat == "en_cours" and len(intervention.affectations) == 1
    assert intervention.signalement.statut == "en_intervention"
    assert [n.evenement for n in ctx.notifs("agent1.m1.a")] == ["AFFECTATION"]
    with pytest.raises(ConflictError):
        service.lancer(s.id, resp, [])


def test_out_of_control_goes_from_pco_to_pcf_then_to_the_apc(ctx, db):
    s = ctx.signaler("A")
    resp = ctx.user("resp.m1.a")
    SignalementService(db).confirmer(s.id, resp, 3)
    intervention = InterventionService(db).lancer(s.id, resp, [ctx.user("agent1.m1.a").id])
    # Le PCO déclare hors de contrôle : le PCF est prévenu, le maire pas encore.
    intervention, demande, pcf = InterventionService(db).declarer_hors_controle(intervention.id, resp, "Le feu gagne.")
    assert intervention.etat == "hors_controle" and intervention.signalement.statut == "hors_controle"
    assert demande is None and [u.email for u in pcf] == ["directeur.m1@cadm.dz"]
    assert [n.evenement for n in ctx.notifs("directeur.m1")] == ["HORS_CONTROLE"]
    assert ctx.notifs("apc.a") == []
    # Le PCF demande au maire de déclencher le plan communal.
    intervention, demande = InterventionService(db).demander_plan(intervention.id, ctx.user("directeur.m1"), "PCO dépassé.")
    assert demande.etat == "en_attente" and demande.territoire.nom == "Commune A (test)"
    assert demande.auteur.email == "directeur.m1@cadm.dz"
    assert [n.evenement for n in ctx.notifs("apc.a")] == ["DEMANDE_DECLENCHEMENT"]
    assert "DEMANDE_TRANSMISE" in [n.evenement for n in ctx.notifs("resp.m1.a")]
    # Pas de seconde demande pour le même signalement.
    assert DemandeService(db).creer_hors_controle(intervention, ctx.user("resp.m1.a"), "Encore pire.").id == demande.id
    with pytest.raises(ConflictError):
        InterventionService(db).demander_plan(intervention.id, ctx.user("directeur.m1"), "Encore pire.")
    with pytest.raises(ConflictError):
        InterventionService(db).declarer_hors_controle(intervention.id, resp, "Encore pire.")


def test_without_pcf_the_demand_goes_straight_to_the_apc(ctx, db):
    directeur = ctx.user("directeur.m1")
    directeur.actif = False
    db.commit()
    s = ctx.signaler("A")
    resp = ctx.user("resp.m1.a")
    SignalementService(db).confirmer(s.id, resp, 3)
    intervention = InterventionService(db).lancer(s.id, resp, [])
    _, demande, pcf = InterventionService(db).declarer_hors_controle(intervention.id, resp, "Le feu gagne.")
    assert pcf == [] and demande.etat == "en_attente"
    assert [n.evenement for n in ctx.notifs("apc.a")] == ["DEMANDE_DECLENCHEMENT"]


def test_field_agent_alerts_the_pco(ctx, db):
    s = ctx.signaler("A")
    resp = ctx.user("resp.m1.a")
    SignalementService(db).confirmer(s.id, resp, 3)
    agent = ctx.user("agent1.m1.a")
    intervention = InterventionService(db).lancer(s.id, resp, [agent.id])
    tache = intervention.affectations[0]
    service = InterventionService(db)
    with pytest.raises(MotifRequisError):
        service.alerter_pco(tache.id, agent, "hors_controle", " ")
    with pytest.raises(Exception, match="introuvable"):
        service.alerter_pco(tache.id, ctx.user("agent2.m1.a"), "hors_controle", "Le feu traverse la route.")
    tache = service.alerter_pco(tache.id, agent, "tres_grave", "Le feu traverse la route.")
    assert tache.alerte_niveau == "tres_grave" and tache.alerte_message == "Le feu traverse la route."
    alerte = [n for n in ctx.notifs("resp.m1.a") if n.evenement == "ALERTE_TERRAIN"]
    assert len(alerte) == 1 and "très grave" in alerte[0].message and "Le feu traverse la route." in alerte[0].message
    # Ni le PCF ni le maire ne sont prévenus par l'agent : c'est au PCO de décider.
    assert ctx.notifs("directeur.m1") == [] and ctx.notifs("apc.a") == []


def test_out_of_control_requires_a_reason_and_the_right_role(ctx, db):
    s = ctx.signaler("A")
    resp = ctx.user("resp.m1.a")
    SignalementService(db).confirmer(s.id, resp, 3)
    intervention = InterventionService(db).lancer(s.id, resp, [])
    with pytest.raises(MotifRequisError):
        InterventionService(db).declarer_hors_controle(intervention.id, resp, "  ")
    # Seul le PCO déclare « hors de contrôle » ; le PCF passe par sa propre action (saisir le maire).
    for name in ("agent1.m1.a", "resp.m2.a", "apc.a", "directeur.m1"):
        with pytest.raises(PermissionDeniedError):
            InterventionService(db).declarer_hors_controle(intervention.id, ctx.user(name), "Le feu gagne.")
    for name in ("resp.m1.a", "resp.m2.a"):
        with pytest.raises((PermissionDeniedError, Exception)):
            InterventionService(db).demander_plan(intervention.id, ctx.user(name), "Le feu gagne.")
    # Le PCF peut saisir le maire directement s'il juge la situation hors de contrôle.
    intervention, demande = InterventionService(db).demander_plan(intervention.id, ctx.user("directeur.m1"), "Le feu gagne.")
    assert intervention.etat == "hors_controle" and demande.etat == "en_attente"


def test_pending_demands_are_reminded_after_the_delay(ctx, db):
    _, demande = ctx.intervention_hors_controle("A")
    service = DemandeService(db)
    now = datetime.now(UTC)
    assert service.relancer(now + timedelta(minutes=5)) == []
    assert [d.id for d in service.relancer(now + timedelta(minutes=16))] == [demande.id]
    assert service.relancer(now + timedelta(minutes=20)) == []  # dernière relance trop récente
    assert service.relancer(now + timedelta(minutes=32))[0].relances == 2
    assert [n.evenement for n in ctx.notifs("apc.a")].count("RELANCE_DEMANDE") == 2


def test_only_the_authority_of_the_territory_triggers(ctx, db):
    plans = PlanService(db)
    with pytest.raises(PermissionDeniedError):
        plans.declencher(ctx.user("resp.m1.a"), "C4", "Feu de forêt étendu.")
    with pytest.raises(MotifRequisError):
        plans.declencher(ctx.user("apc.a"), "C4", "")
    plan = plans.declencher(ctx.user("apc.a"), "C4", "Feu de forêt étendu.")
    assert plan.territoire.nom == "Commune A (test)" and plan.niveau == "commune"
    with pytest.raises(ConflictError):
        plans.declencher(ctx.user("apc.a"), "C4", "Feu de forêt étendu.")
    with pytest.raises(PermissionDeniedError):
        plans.lever(plan.id, ctx.user("apc.b"), "Fin de l'incident.")


def test_exercise_notifications_are_prefixed_and_real_reports_untouched(ctx, db):
    s = ctx.signaler("A")
    plan = PlanService(db).declencher(ctx.user("apc.a"), "C4", "Exercice annuel feux de forêts.", exercice=True)
    assert plan.exercice
    messages = [n.message for n in ctx.notifs("apc.b")] + [n.message for n in ctx.notifs("agent1.m1.a")]
    assert messages and all(m.startswith("[EXERCICE] ") for m in messages)
    db.refresh(s)
    assert s.statut == "non_verifie"
    assert PlanService(db).repo.actives(exercice=False) == []


def test_journal_is_append_only(ctx, db):
    ctx.signaler("A")
    entry = db.scalars(select(Journal)).first()
    entry.action = "FALSIFIE"
    with pytest.raises(JournalImmuable):
        db.flush()
    db.rollback()
    with pytest.raises(JournalImmuable):
        db.delete(db.scalars(select(Journal)).first())
        db.flush()
    db.rollback()
    # La base refuse aussi les requêtes directes.
    with pytest.raises(Exception, match="ajout seul"):
        db.execute(text("UPDATE journal SET action = 'X'"))
    db.rollback()
    with pytest.raises(Exception, match="ajout seul"):
        db.execute(text("DELETE FROM journal"))
    db.rollback()


@pytest.mark.parametrize("slug, nom", [("bejaia", "Béjaïa"), ("elkseur", "El Kseur")])
def test_commune_pcf_is_warned_before_the_wilaya_pcf(ctx, db, slug, nom):
    """El Kseur et Béjaïa ont leur propre PCF : c'est lui qui est prévenu quand un PCO de la commune déclare
    « hors de contrôle », puis qui saisit le président de l'APC."""
    commune = TerritoireRepository(db).find(nom, "commune")
    data = SignalementIn(categorie="incendie_foret", description="Feu de forêt au-dessus de la ville.", commune_id=commune.id)
    s = SignalementService(db).create(ctx.user(f"citoyen.{slug}"), data)
    pco = ctx.user(f"resp.m1.{slug}")
    SignalementService(db).confirmer(s.id, pco, 3)
    intervention = InterventionService(db).lancer(s.id, pco, [ctx.user(f"agent.m1.{slug}").id])
    _, demande, pcf = InterventionService(db).declarer_hors_controle(intervention.id, pco, "Le feu gagne la ville.")
    assert demande is None and [u.email for u in pcf] == [f"pcf.{slug}@cadm.dz"]
    assert ctx.notifs("directeur.m1") == []
    _, demande = InterventionService(db).demander_plan(intervention.id, ctx.user(f"pcf.{slug}"), "Plan communal nécessaire.")
    assert demande.territoire.nom == nom and "DEMANDE_DECLENCHEMENT" in [n.evenement for n in ctx.notifs(f"apc.{slug}")]


def test_no_automatic_proposal_even_for_two_communal_plans_of_the_same_type(ctx, db):
    """Décret n° 19-59 (EQ02-144) : deux feux de forêts communaux ne créent aucune demande ; le wali est mis
    en alerte et décide seul, ou sur demande d'un maire."""
    plans = PlanService(db)
    plans.declencher(ctx.user("apc.a"), "C4", "Feu de forêt sur les hauteurs.")
    plans.declencher(ctx.user("apc.b"), "C4", "Le feu gagne la commune voisine.")
    assert "PROPOSITION_ESCALADE" not in [n.evenement for n in ctx.notifs("wali")]
    assert DemandeService(db).list_for(ctx.user("wali"), "en_attente") == []
    assert "MISE_EN_ALERTE" in [n.evenement for n in ctx.notifs("wali")]


def test_fire_in_el_kseur_and_flood_in_bejaia(ctx, db):
    """Feu à El Kseur, inondation à Béjaïa : deux plans communaux, wilaya en alerte, aucune proposition. Le maire de
    Béjaïa signale des moyens insuffisants : le wali reçoit la demande et déclenche ; le ministre est informé, mais
    le niveau national n'est pas mis en alerte pour un seul plan de wilaya.

    L1 (11/12) : plusieurs plans peuvent coexister ; le plan de wilaya « inondation » englobe le plan communal du même
    type (Béjaïa), pas le plan « feu de forêt » d'El Kseur, qui reste distinct (aucun mélange entre plans)."""
    plans = PlanService(db)
    feu = plans.declencher(ctx.user("apc.elkseur"), "C4", "Feu de forêt au-dessus d'El Kseur.")
    crue = plans.declencher(ctx.user("apc.bejaia"), "C2", "Crue de la Soummam.")
    assert feu.niveau == crue.niveau == "commune"
    assert DemandeService(db).list_for(ctx.user("wali"), "en_attente") == []
    demande = DemandeService(db).demander_niveau_superieur(ctx.user("apc.bejaia"), "Moyens communaux insuffisants.")
    assert demande.origine == "demande_apc" and demande.niveau == "wilaya" and demande.type_code == "C2"
    _, plan_w = DemandeService(db).traiter(demande.id, ctx.user("wali"), True)
    assert plan_w.niveau == "wilaya" and {p.id for p in plan_w.plans_englobes} == {crue.id}
    db.refresh(feu)
    assert feu.plan_englobant_id is None
    assert "PLAN_DECLENCHE" in [n.evenement for n in ctx.notifs("ministre")]
    national = TerritoireRepository(db).national()
    assert not PlanRepository(db).is_on_alert(national.id)
