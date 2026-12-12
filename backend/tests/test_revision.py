"""Révision du plan ORSEC (D11) : rappel au secrétaire général tous les six mois sans dépasser l'échéance de l'article 46 ;
rapports de levée et d'exercice rattachés au plan en vigueur (article 48)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.modules.journal.models import Journal
from app.modules.redaction.models import PlanOrsec
from app.modules.redaction.revision import RevisionService, echeance_legale, prochain_rappel
from app.tasks import rappeler_revisions
from tests.conftest import EVAC_DECL, auth
from tests.levee import remettre_comptes_rendus


def _plans_el_kseur(db):
    plans = db.scalars(select(PlanOrsec).order_by(PlanOrsec.version)).all()
    v1 = next(p for p in plans if p.etat == "en_vigueur")
    ouverte = [p for p in plans if p.etat in ("en_redaction", "soumis")]
    return v1, ouverte


def _rappels(client, demo):
    return [n for n in client.get("/api/notifications", headers=auth(demo("sg.elkseur"))).json() if n["evenement"] == "REVISION_PLAN"]


def test_reminder_every_six_months_but_not_while_a_revision_is_open(client, demo, db):
    v1, ouverte = _plans_el_kseur(db)
    maintenant = datetime.now(UTC)
    # En vigueur depuis un an (jeu d'essai) : révision au plus tard un an plus tard (plan communal, deux ans).
    assert abs(echeance_legale(v1) - (v1.en_vigueur_le.replace(tzinfo=UTC) + timedelta(days=730))) < timedelta(days=2)
    # La version 2 est en rédaction : la révision est déjà ouverte, pas de rappel.
    assert ouverte and RevisionService(db).rappeler(maintenant) == []
    for p in ouverte:
        db.delete(p)
    db.commit()
    # Plus de révision ouverte : un rappel, une seule fois.
    assert [p.id for p in RevisionService(db).rappeler(maintenant)] == [v1.id]
    assert RevisionService(db).rappeler(maintenant) == []
    [rappel] = _rappels(client, demo)
    assert "art. 46" in rappel["message"] and "au plus tard" in rappel["message"]
    assert db.scalar(select(Journal).where(Journal.action == "RAPPEL_REVISION_PLAN")).objet_id == v1.id
    # Six mois plus tard : nouveau rappel. Seul le secrétaire général de la commune le reçoit.
    db.refresh(v1)
    assert abs(prochain_rappel(v1) - (maintenant + timedelta(days=182))) < timedelta(seconds=1)
    assert RevisionService(db).rappeler(maintenant + timedelta(days=183)) != []
    assert len(_rappels(client, demo)) == 2
    assert [n for n in client.get("/api/notifications", headers=auth(demo("apc.elkseur"))).json() if n["evenement"] == "REVISION_PLAN"] == []


def test_last_reminder_one_month_before_the_legal_deadline_then_overdue(client, demo, db):
    v1, ouverte = _plans_el_kseur(db)
    for p in ouverte:
        db.delete(p)
    maintenant = datetime.now(UTC)
    # En vigueur depuis 710 jours (échéance dans 20 jours), dernier rappel il y a 2 mois : le rappel semestriel
    # tomberait après l'échéance légale, il part donc un mois avant.
    v1.en_vigueur_le = maintenant - timedelta(days=710)
    v1.rappel_revision_le = maintenant - timedelta(days=60)
    db.commit()
    db.refresh(v1)
    assert prochain_rappel(v1) == echeance_legale(v1) - timedelta(days=30)
    assert RevisionService(db).rappeler(maintenant) != []
    # Échéance dépassée : le rappel le dit.
    v1.en_vigueur_le = maintenant - timedelta(days=800)
    v1.rappel_revision_le = maintenant - timedelta(days=200)
    db.commit()
    assert rappeler_revisions() == 1
    assert "dépassé" in _rappels(client, demo)[0]["message"]


def test_lift_report_is_attached_to_the_plan_in_force(client, demo, db):
    v1, _ = _plans_el_kseur(db)
    apc = demo("apc.elkseur")
    plan = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue de l'oued Soummam."})
    assert plan.status_code == 201, plan.text
    assert client.post(f"/api/plans/{plan.json()['id']}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(plan.json()["id"])
    assert client.post(f"/api/plans/{plan.json()['id']}/lever", headers=auth(apc), json={"motif": "Décrue."}).status_code == 200
    vu = client.get(f"/api/plans-orsec/{v1.id}", headers=auth(demo("sg.elkseur")))
    assert vu.status_code == 200, vu.text
    corps = vu.json()
    assert [r["plan_reference"] for r in corps["rapports"]] == [f"PLAN-{plan.json()['id']:04d}"]
    # Version 2 en rédaction (révision ouverte) : échéance affichée, pas de prochain rappel.
    assert corps["rapports"][0]["type"] == "C2" and corps["revision_avant"] and corps["prochain_rappel"] is None


def test_no_reminder_counted_without_an_active_secretary_and_no_next_date_during_a_revision(client, demo, db):
    from app.modules.auth.models import User

    v1, ouverte = _plans_el_kseur(db)
    # Révision ouverte (version 2 en rédaction) : l'écran n'annonce aucun prochain rappel.
    vu = client.get(f"/api/plans-orsec/{v1.id}", headers=auth(demo("sg.elkseur"))).json()
    assert vu["prochain_rappel"] is None and vu["revision_avant"]
    for p in ouverte:
        db.delete(p)
    sg = db.scalar(select(User).where(User.email.like("sg.elkseur%")))
    sg.actif = False
    db.commit()
    # Aucun secrétaire général actif : rien n'est compté comme envoyé ; le rappel part dès son retour.
    assert RevisionService(db).rappeler() == []
    db.refresh(v1)
    assert v1.rappel_revision_le is None
    sg.actif = True
    db.commit()
    assert [p.id for p in RevisionService(db).rappeler()] == [v1.id]
