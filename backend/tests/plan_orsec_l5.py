"""L5 (EQ02-454) : aides de test pour l'approbation et le visa du plan ORSEC, qui exigent désormais la délibération
(numéro, date) et le scan signé et cacheté du plan imprimé (puis, pour le visa, celui du plan visé)."""

from collections import UserDict
from datetime import UTC, date, datetime, timedelta

from app.core import database
from app.modules.redaction import preparation
from app.modules.redaction.models import PlanOrsec
from app.modules.risques.models import ZoneRisque
from tests.conftest import auth

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def aujourdhui_alger() -> date:
    """Le jour en Algérie (UTC+1), comme dans l'application."""
    return (datetime.now(UTC) + timedelta(hours=1)).date()


class _Deliberation(UserDict):
    """Suite 13, tâche 100 : pas avant l'ouverture de la version du plan, donc le jour même. Lu à chaque usage : une
    série de tests commencée avant minuit (heure d'Alger) se termine après (CI du 24/12, 28 échecs)."""

    def __getitem__(self, cle):
        return aujourdhui_alger().isoformat() if cle == "deliberation_date" else super().__getitem__(cle)


DELIBERATION = _Deliberation(deliberation_numero="07/2026", deliberation_date="")


def deposer_scan(client, token: str, pid: int, quoi: str = "plan", contenu: bytes = PDF,
                 media: str = "application/pdf", nom: str = "plan.pdf"):
    return client.post(f"/api/plans-orsec/{pid}/scan-{quoi}", headers=auth(token),
                       files={"fichier": (nom, contenu, media)})


def rendre_pret(pid: int) -> None:
    """Suite 13, tâche 100 : zone à risque, synthèse des risques et « aucune catastrophe connue », exigées pour
    soumettre et approuver (écrites en base : leurs routes ont leurs propres tests)."""
    with database.new_session() as session:
        plan = session.get(PlanOrsec, pid)
        if not preparation.zones(plan):  # commune créée par un test, sans zone sur la carte
            session.add(ZoneRisque(territoire_id=plan.territoire_id, type_code="C4", libelle="Zone d'essai",
                                   latitude=36.6, longitude=4.9, rayon_m=500,
                                   sources=[{"titre": "Essai", "url": ""}]))
        plan.synthese_risques = plan.synthese_risques or "Synthèse d'essai : inondation de la Soummam et feux de forêt."
        plan.aucune_catastrophe_le = plan.aucune_catastrophe_le or datetime.now(UTC)
        session.commit()


def joindre_deliberation(client, token: str, pid: int):
    """Suite 13, tâche 100 : le scan de la délibération, obligatoire pour approuver."""
    return client.post(f"/api/plans-orsec/{pid}/scans-actes/deliberation", headers=auth(token),
                       files={"fichier": ("deliberation.pdf", PDF, "application/pdf")})


def approuver(client, token: str, pid: int, arrete: str = "12/2026", **extra):
    """Dépose le scan du plan signé et celui de la délibération, puis approuve."""
    rendre_pret(pid)
    res = deposer_scan(client, token, pid)
    assert res.status_code == 200, res.text
    res = joindre_deliberation(client, token, pid)
    assert res.status_code == 200, res.text
    return client.post(f"/api/plans-orsec/{pid}/decision", headers=auth(token),
                       json={"approuver": True, "arrete_numero": arrete, **DELIBERATION, **extra})


def viser(client, token: str, pid: int):
    """Dépose le scan du plan visé puis vise."""
    res = deposer_scan(client, token, pid, "visa")
    assert res.status_code == 200, res.text
    return client.post(f"/api/plans-orsec/{pid}/visa", headers=auth(token), json={"viser": True})
