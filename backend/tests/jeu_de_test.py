"""Jeu de données des tests automatiques : communes fictives A à E (voisinage A–B, B–C, C–D, A–E) et leurs comptes.

L'application ne les crée plus (la démonstration se joue à El Kseur et à Béjaïa) : elles restent ici pour que les
tests de la chaîne ORSEC tournent sur un petit territoire maîtrisé.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.security import hash_password
from app.modules.auth.models import User
from app.modules.organismes.models import Module
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository
from app.seed import WILAYA, _ensure_user

COMMUNES = [("A", 36.520, 4.920), ("B", 36.500, 4.990), ("C", 36.480, 5.060), ("D", 36.460, 5.130), ("E", 36.540, 4.850)]
VOISINAGE = [("A", "B"), ("B", "C"), ("C", "D"), ("A", "E")]
# Dans A, responsables des modules 1, 2, 3 et 10 avec deux agents chacun ; dans B, modules 1 et 10.
EQUIPES = {"A": [1, 2, 3, 10], "B": [1, 10]}


def seed_communes_test(db: Session, password: str) -> None:
    repo = TerritoireRepository(db)
    wilaya = db.scalar(select(Territoire).where(Territoire.type == "wilaya", Territoire.nom == WILAYA[1]))
    communes: dict[str, Territoire] = {}
    for lettre, lat, lng in COMMUNES:
        nom = f"Commune {lettre} (test)"
        commune = db.scalar(select(Territoire).where(Territoire.type == "commune", Territoire.nom == nom))
        if commune is None:
            commune = Territoire(nom=nom, code=f"06-T{lettre}", type="commune", parent_id=wilaya.id,
                                 latitude=lat, longitude=lng, demo=True)
            db.add(commune)
            db.flush()
        communes[lettre] = commune
    for a, b in VOISINAGE:
        if repo.find_voisinage(communes[a].id, communes[b].id) is None:
            repo.add_voisinage(communes[a].id, communes[b].id)
    db.commit()

    modules = {m.numero: m for m in db.scalars(select(Module))}
    hashed = hash_password(password)

    def ensure(*args, **kwargs) -> User:
        return _ensure_user(db, *args, password_hash=hashed, **kwargs)

    ensure("Amina Citoyenne — Commune A (test)", "citoyen.a@cadm.dz", password, RoleCode.CITOYEN, territoire=communes["A"])
    for lettre, commune in communes.items():
        ensure(f"Président de l'APC — Commune {lettre} (test)", f"apc.{lettre.lower()}@cadm.dz", password,
               RoleCode.PRESIDENT_APC, territoire=commune)
    for lettre, numeros in EQUIPES.items():
        for numero in numeros:
            ensure(f"Responsable module {numero} — Commune {lettre} (test)", f"resp.m{numero}.{lettre.lower()}@cadm.dz",
                   password, RoleCode.RESPONSABLE_MODULE, modules[numero], communes[lettre])
            for rang in (1, 2):
                ensure(f"Agent {rang} module {numero} — Commune {lettre} (test)",
                       f"agent{rang}.m{numero}.{lettre.lower()}@cadm.dz", password,
                       RoleCode.AGENT_MODULE, modules[numero], communes[lettre], disponible=True)
