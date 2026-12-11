"""L5 (EQ02-454) : aides de test pour l'approbation et le visa du plan ORSEC, qui exigent désormais la délibération
(numéro, date) et le scan signé et cacheté du plan imprimé (puis, pour le visa, celui du plan visé)."""

from datetime import date

from tests.conftest import auth

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
DELIBERATION = {"deliberation_numero": "07/2026", "deliberation_date": date(2026, 11, 30).isoformat()}


def deposer_scan(client, token: str, pid: int, quoi: str = "plan", contenu: bytes = PDF,
                 media: str = "application/pdf", nom: str = "plan.pdf"):
    return client.post(f"/api/plans-orsec/{pid}/scan-{quoi}", headers=auth(token),
                       files={"fichier": (nom, contenu, media)})


def approuver(client, token: str, pid: int, arrete: str = "12/2026", **extra):
    """Dépose le scan du plan signé puis approuve, avec la délibération."""
    res = deposer_scan(client, token, pid)
    assert res.status_code == 200, res.text
    return client.post(f"/api/plans-orsec/{pid}/decision", headers=auth(token),
                       json={"approuver": True, "arrete_numero": arrete, **DELIBERATION, **extra})


def viser(client, token: str, pid: int):
    """Dépose le scan du plan visé puis vise."""
    res = deposer_scan(client, token, pid, "visa")
    assert res.status_code == 200, res.text
    return client.post(f"/api/plans-orsec/{pid}/visa", headers=auth(token), json={"viser": True})
