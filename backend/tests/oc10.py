"""Outils des tests de l'OC-10 (désignations, semestres, bascule, historique) : comptes créés par l'administrateur
comme dans la démonstration (SG, P/APC, comptes sans rôle avec leurs numéros), désignations par l'API."""

from __future__ import annotations

import itertools
from datetime import date

from sqlalchemy import select

from app.core import database
from app.modules.designations.bascule import CycleService
from app.modules.designations.models import Designation, Periode
from tests.conftest import auth, login, territoire_id

MDP = "Motdepasse1"
_numero = itertools.count(1)
S2_2026 = (2026, 2)
S1_2027 = (2027, 1)


class Scene:
    """Comptes d'une scène de test et leurs jetons (connexion une seule fois par compte)."""

    def __init__(self, client, admin_token: str):
        self.client = client
        self.admin = admin_token
        self.comptes: dict[str, dict] = {}
        self._jetons: dict[str, str] = {}
        self._modules: dict[int, int] | None = None

    # ------------------------------------------------------------------ référentiel

    def territoire(self, nom: str, type_: str = "commune") -> int:
        return territoire_id(self.client, self.admin, nom, type_)

    def module(self, numero: int) -> int:
        if self._modules is None:
            modules = self.client.get("/api/referentiel", headers=auth(self.admin)).json()["modules"]
            self._modules = {m["numero"]: m["id"] for m in modules}
        return self._modules[numero]

    # ------------------------------------------------------------------ comptes

    def creer(self, cle: str, nom: str, role: str = "sans_role", territoire: str = "Amizour", type_: str = "commune",
              profil: str = "responsable") -> dict:
        n = next(_numero)
        corps = {"nom_complet": nom, "email": f"{cle}@oc10.dz", "mot_de_passe": MDP, "role_code": role,
                 "territoire_id": self.territoire(territoire, type_)}
        if role == "sans_role":
            corps.update(profil=profil, telephone=f"07{n:08d}", telephone2=f"06{n:08d}")
            if profil == "responsable":
                corps["telephone_fixe"] = f"034{n:06d}"
        res = self.client.post("/api/utilisateurs", headers=auth(self.admin), json=corps)
        assert res.status_code == 201, res.text
        self.comptes[cle] = res.json()
        return res.json()

    def id(self, cle: str) -> int:
        return self.comptes[cle]["id"]

    def jeton(self, cle: str) -> str:
        if cle == "admin":
            return self.admin
        if cle not in self._jetons:
            self._jetons[cle] = login(self.client, f"{cle}@oc10.dz", MDP)
        return self._jetons[cle]

    def h(self, cle: str) -> dict:
        return auth(self.jeton(cle))

    def moi(self, cle: str) -> dict:
        res = self.client.get("/api/auth/me", headers=self.h(cle))
        assert res.status_code == 200, res.text
        return res.json()

    def notifs(self, cle: str, evenement: str | None = None) -> list[dict]:
        res = self.client.get("/api/notifications", headers=self.h(cle), params={"limit": 100})
        assert res.status_code == 200, res.text
        return [n for n in res.json() if evenement is None or n["evenement"] == evenement]

    # ------------------------------------------------------------------ désignations

    def designer(self, par: str, cle: str, role: str, periode: str = "en_cours", module: int | None = None, **extra):
        corps = {"periode": periode, "role_code": role, "compte_id": self.id(cle), **extra}
        if module is not None:
            corps["module_id"] = self.module(module)
        return self.client.post("/api/designations", headers=self.h(par), json=corps)

    def designer_ok(self, par: str, cle: str, role: str, periode: str = "en_cours", module: int | None = None) -> dict:
        res = self.designer(par, cle, role, periode, module)
        assert res.status_code == 201, res.text
        return res.json()


def amizour(client, admin_token) -> Scene:
    """Amizour (aucun compte de module dans la démonstration) : SG, P/APC et comptes sans rôle de la démo."""
    s = Scene(client, admin_token)
    s.creer("sg", "SG d'Amizour", "secretaire_general")
    s.creer("apc", "P/APC d'Amizour", "president_apc")
    for cle, nom in (("karim", "Karim Haddad"), ("lila", "Lila Mansouri"), ("yacine", "Yacine Belkacem"),
                     ("nadia", "Nadia Ouali"), ("omar", "Omar Cherif"), ("mourad", "Mourad Lounis")):
        s.creer(cle, nom)
    for cle, nom in (("samir", "Samir Saidi"), ("kahina", "Kahina Brahimi")):
        s.creer(cle, nom, profil="agent")
    return s


def appliquer() -> dict:
    with database.new_session() as session:
        return CycleService(session).appliquer()


def designations(compte_id: int) -> list[tuple[tuple[int, int], str, str]]:
    """[((année, semestre), rôle, état)] du compte, dans l'ordre des semestres."""
    with database.new_session() as session:
        rows = session.execute(
            select(Periode.annee, Periode.semestre, Designation.role_code, Designation.etat)
            .join(Periode, Designation.periode_id == Periode.id)
            .where(Designation.compte_id == compte_id).order_by(Periode.debut, Designation.id)
        ).all()
    return [((a, s), r, e) for a, s, r, e in rows]


def jj(annee: int, mois: int, jour: int) -> date:
    return date(annee, mois, jour)
