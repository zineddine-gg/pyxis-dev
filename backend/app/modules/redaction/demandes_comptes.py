"""Agents sans compte : le PCF demande à l'administrateur de sa wilaya de créer leurs comptes.

Une personne ne peut figurer dans une fiche que si elle a un compte. Quand un agent n'en a pas (import CSV ou
saisie), le PCF obtient la liste (fichier CSV) et peut l'envoyer à l'administrateur, qui crée les comptes :
- e-mail par défaut : nomprenom@cadm.dz (minuscules, sans accents ni espaces ; nomprenom2@… en cas d'homonyme) ;
- mot de passe initial : nomprenom suivi de l'année de création du compte (ex. haddadamine2026) ;
- compte créé sans rôle (profil agent), commune du PCF (ou commune choisie pour un PCF de wilaya), puis, dans la même
  transaction, désigné agent du module au nom du PCF demandeur (OC-10 : les rôles de module se donnent par
  désignation, jamais directement par l'administrateur). Si le demandeur n'est plus directeur de l'unité, le compte
  reste sans rôle et le PCF est prévenu (« à désigner dans Mon équipe »).
Le PCF est prévenu ; il ajoute ensuite les nouveaux comptes à sa fiche (« Choisir dans les comptes »).

Contrôles : nom et prénom (lettres), fonction, catégorie, deux numéros valides et différents, numéros libres
(pas déjà ceux d'un autre compte), personne qui n'a pas déjà un compte dans le module, ni une demande en attente.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import hmac
import io
import re
import unicodedata
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import Perm, RoleCode
from app.core.config import get_settings
from app.core.csv_sur import cellule
from app.core.database import atomic
from app.core.exceptions import (
    BusinessRuleError,
    ConflictError,
    DomainError,
    NotFoundError,
    PermissionDeniedError,
    exiger_motif,
)
from app.core.security import hash_password
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.auth.service import AuthService
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.redaction.models import DemandeComptes, FichePlan
from app.modules.redaction.referentiel import CATEGORIES, espace, numero, telephone_valide
from app.modules.territoires.models import Territoire
from app.modules.territoires.scope import wilaya_administree

DOMAINE = "cadm.dz"
LIGNES_MAX = 100
_NOM = re.compile(r"^[^\W\d_]+(?:[ '\-’][^\W\d_]+)*$")
ENTETES_CSV = ["nom", "prenom", "email", "mot_de_passe_initial", "fonction", "categorie", "telephone", "telephone2",
               "commune", "module", "statut"]


def _now() -> datetime:
    return datetime.now(UTC)


def ascii_minuscule(texte: str) -> str:
    """« Aït-Ali » → « aitali » : base de l'e-mail et du mot de passe initial."""
    sans_accents = "".join(c for c in unicodedata.normalize("NFD", texte or "") if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", sans_accents.lower())


def _code_secret(email: str, annee: int) -> str:
    """6 caractères tirés du secret du serveur (HMAC-SHA256) : impossibles à deviner sans ce secret, mais retrouvés
    à l'identique pour le fichier CSV, sans garder le mot de passe en clair."""
    cle = get_settings().jwt_secret.encode()
    brut = hmac.new(cle, f"cadm-mot-de-passe-initial|{email.strip().lower()}|{annee}".encode(), hashlib.sha256).digest()
    return base64.b32encode(brut).decode()[:6].lower()


def mot_de_passe_initial(nom: str, prenom: str, annee: int, email: str | None = None) -> str:
    """Suite 12, tâche 97 (audit de sécurité) : « nomprenom + année » se devinait avec le seul nom de la personne
    (et son e-mail, nomprenom@cadm.dz, aussi). Choix de l'application : on ajoute un tiret et un code de 6 caractères
    tiré du secret du serveur (ex. haddadamine2026-k3x9qa). Sans e-mail : ancienne règle, pour les comptes déjà créés."""
    base = f"{ascii_minuscule(nom)}{ascii_minuscule(prenom)}{annee}"
    return f"{base}-{_code_secret(email, annee)}" if email else base


def mot_de_passe_de_ligne(l: dict) -> str:
    """Mot de passe initial d'une ligne créée : avec le code secret depuis la tâche 97 (`mdp_code`), sinon l'ancien."""
    return mot_de_passe_initial(l["nom"], l["prenom"], l["annee"], l["email"] if l.get("mdp_code") else None)


def _cle(nom: str, prenom: str) -> str:
    return f"{ascii_minuscule(nom)}|{ascii_minuscule(prenom)}"


def _mots(texte: str) -> set[str]:
    sans_accents = "".join(c for c in unicodedata.normalize("NFD", texte or "") if unicodedata.category(c) != "Mn")
    return {m for m in re.split(r"[^a-z0-9]+", sans_accents.lower()) if m}


class DemandesComptesService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)

    # ------------------------------------------------------------------ outils

    def _communes_possibles(self, pcf: User) -> dict[int, Territoire]:
        territoire = pcf.territoire
        if territoire is None:
            return {}
        if territoire.type == "commune":
            return {territoire.id: territoire}
        communes = self.db.scalars(select(Territoire).where(Territoire.parent_id == territoire.id, Territoire.actif.is_(True)))
        return {c.id: c for c in communes}

    def email_libre(self, nom: str, prenom: str, reserves: set[str]) -> str:
        base = f"{ascii_minuscule(nom)}{ascii_minuscule(prenom)}"
        rang = 1
        while True:
            email = f"{base}{rang if rang > 1 else ''}@{DOMAINE}"
            if email not in reserves and self.users.get_by_email(email) is None:
                return email
            rang += 1

    def _telephones_pris(self) -> dict[str, str]:
        pris = {}
        for u in self.db.scalars(select(User).where(User.actif.is_(True))):
            for t in (u.telephone, u.telephone2):
                if t:
                    pris[numero(t)] = u.nom_complet.replace("(démo)", "").strip()
        return pris

    def _en_attente(self, module_id: int, territoire_id: int) -> dict[str, DemandeComptes]:
        demandes = self.db.scalars(select(DemandeComptes).where(
            DemandeComptes.module_id == module_id, DemandeComptes.territoire_id == territoire_id, DemandeComptes.etat == "en_attente"))
        return {_cle(l["nom"], l["prenom"]): d for d in demandes for l in d.lignes if l.get("statut") == "a_creer"}

    def _comptes_du_module(self, module_id: int, communes: set[int]) -> list[User]:
        return self.users.active({RoleCode.AGENT_MODULE, RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE},
                                 {module_id}, communes)

    @staticmethod
    def compte_du_nom(nom: str, prenom: str, comptes: list[User]) -> User | None:
        """Compte du module dont l'intitulé contient le nom et le prénom (dans n'importe quel ordre)."""
        attendus = _mots(nom) | _mots(prenom)
        trouves = [u for u in comptes if attendus and attendus <= _mots(u.nom_complet)]
        return trouves[0] if len(trouves) == 1 else None

    # ------------------------------------------------------------------ vérification (PCF)

    def verifier(self, pcf: User, module_id: int, personnes: list[dict]) -> tuple[list[dict], list[dict]]:
        """Contrôle chaque personne à créer ; renvoie (lignes valides avec l'e-mail proposé, erreurs {rang, message})."""
        if len(personnes) > LIGNES_MAX:
            raise BusinessRuleError(f"{LIGNES_MAX} personnes au plus par demande.")
        communes = self._communes_possibles(pcf)
        if not communes:
            raise BusinessRuleError("Votre compte n'est rattaché à aucune commune : l'administrateur doit d'abord le compléter.")
        existants = self._comptes_du_module(module_id, set(communes) | {pcf.territoire_id})
        attente = self._en_attente(module_id, pcf.territoire_id)
        pris = self._telephones_pris()
        valides, erreurs, cles, numeros, emails = [], [], set(), set(), set()
        for rang, brut in enumerate(personnes, start=1):
            brut = brut if isinstance(brut, dict) else {}
            nom, prenom = espace(brut.get("nom")), espace(brut.get("prenom"))
            qui = f"{prenom} {nom}".strip() or f"ligne {rang}"

            def refuser(message: str) -> None:
                erreurs.append({"rang": rang, "ligne": brut.get("ligne", rang), "message": f"{qui} : {message}"})

            if not (2 <= len(nom) <= 60 and _NOM.match(nom)) or not (2 <= len(prenom) <= 60 and _NOM.match(prenom)):
                refuser("nom et prénom obligatoires (lettres, 2 à 60 caractères).")
                continue
            if len(ascii_minuscule(nom)) < 2 or len(ascii_minuscule(prenom)) < 2:
                refuser("écrivez le nom et le prénom en lettres latines (ils forment l'adresse e-mail).")
                continue
            cle = _cle(nom, prenom)
            if cle in cles:
                refuser("figure deux fois dans la liste.")
                continue
            fonction = espace(brut.get("fonction")) or "Agent de module"
            if not 2 <= len(fonction) <= 120:
                refuser("fonction de 2 à 120 caractères.")
                continue
            categorie = str(brut.get("categorie") or "execution").strip()
            if categorie not in CATEGORIES:
                refuser("catégorie : cadre, maitrise ou execution.")
                continue
            t1, t2 = numero(brut.get("telephone")), numero(brut.get("telephone2"))
            if not telephone_valide(t1) or not telephone_valide(t2):
                refuser("deux numéros valides exigés (ex. 0555 12 34 56).")
                continue
            if t1 == t2:
                refuser("les deux numéros doivent être différents.")
                continue
            deja = next((pris[t] for t in (t1, t2) if t in pris), None)
            if deja:
                refuser(f"un des numéros appartient déjà au compte « {deja} ».")
                continue
            if t1 in numeros or t2 in numeros:
                refuser("un des numéros figure déjà sur une autre ligne.")
                continue
            commune_id = brut.get("commune_id") or (pcf.territoire_id if pcf.territoire.type == "commune" else None)
            commune = communes.get(commune_id) if isinstance(commune_id, int) else None
            if commune is None:
                refuser("choisissez la commune de l'agent (une commune de votre territoire).")
                continue
            compte = self.compte_du_nom(nom, prenom, existants)
            if compte is not None:
                refuser(f"a déjà un compte ({compte.email}) : choisissez-le dans les comptes du module.")
                continue
            if cle in attente:
                refuser(f"création déjà demandée le {attente[cle].cree_le.strftime('%d/%m/%Y')}, en attente de l'administrateur.")
                continue
            email = self.email_libre(nom, prenom, emails)
            cles.add(cle)
            numeros.update({t1, t2})
            emails.add(email)
            valides.append({
                "nom": nom, "prenom": prenom, "fonction": fonction, "categorie": categorie, "telephone": t1, "telephone2": t2,
                "commune_id": commune.id, "commune": commune.nom, "email": email, "statut": "a_creer", "compte_id": None, "annee": None,
            })
        return valides, erreurs

    def envoyer(self, pcf: User, fiche: FichePlan, personnes: list[dict]) -> DemandeComptes:
        valides, erreurs = self.verifier(pcf, fiche.module_id, personnes)
        if erreurs:
            raise BusinessRuleError("Corrigez d'abord : " + " ; ".join(e["message"] for e in erreurs[:5]) + ".")
        if not valides:
            raise BusinessRuleError("Aucune personne à créer.")
        admins = [u for u in self.users.active({RoleCode.ADMIN})
                  if pcf.territoire_id in wilaya_administree(self.db, u)]
        with atomic(self.db):
            demande = DemandeComptes(fiche_id=fiche.id, demandeur_id=pcf.id, module_id=fiche.module_id,
                                     territoire_id=pcf.territoire_id, lignes=valides)
            self.db.add(demande)
            self.db.flush()
            notifier(self.db, admins, Evenement.DEMANDE_COMPTES,
                     f"{pcf.nom_complet} demande la création de {len(valides)} compte(s) d'agent du module "
                     f"{fiche.module.numero} ({pcf.territoire.nom}) : {', '.join(l['email'] for l in valides[:5])}"
                     f"{'…' if len(valides) > 5 else ''}.", "demande_comptes", demande.id)
            journaliser(self.db, pcf, "COMPTES_DEMANDES", "demande_comptes", demande.id, nombre=len(valides))
        self.db.refresh(demande)
        return demande

    # ------------------------------------------------------------------ lecture

    def peut_traiter(self, user: User, demande: DemandeComptes) -> bool:
        return user.has_permission(Perm.COMPTE_GERER) and demande.territoire_id in wilaya_administree(self.db, user)

    def list(self, user: User) -> list[DemandeComptes]:
        stmt = select(DemandeComptes).order_by(DemandeComptes.cree_le.desc())
        if user.has_permission(Perm.COMPTE_GERER):
            perimetre = wilaya_administree(self.db, user)
            stmt = stmt.where(DemandeComptes.territoire_id.in_(perimetre))
        else:
            stmt = stmt.where(DemandeComptes.demandeur_id == user.id)
        demandes = list(self.db.scalars(stmt))
        return sorted(demandes, key=lambda d: d.etat != "en_attente")

    def get(self, demande_id: int, user: User) -> DemandeComptes:
        demande = self.db.get(DemandeComptes, demande_id)
        if demande is None or not (demande.demandeur_id == user.id or self.peut_traiter(user, demande)):
            raise NotFoundError("Demande introuvable.")
        return demande

    def csv(self, demande: DemandeComptes) -> str:
        sortie = io.StringIO()
        ecrivain = csv.writer(sortie, delimiter=";", lineterminator="\n")
        ecrivain.writerow(ENTETES_CSV)
        for l in demande.lignes:
            passe = mot_de_passe_de_ligne(l) if l.get("statut") == "cree" and l.get("annee") else ""
            ecrivain.writerow([cellule(v) for v in (l["nom"], l["prenom"], l["email"], passe, l["fonction"], l["categorie"],
                                                    l["telephone"], l["telephone2"], l["commune"], demande.module.numero,
                                                    l.get("statut", ""))])
        return "﻿" + sortie.getvalue()

    # ------------------------------------------------------------------ traitement (administrateur)

    def traiter(self, admin: User, demande_id: int, creer: bool, motif: str | None = None) -> DemandeComptes:
        demande = self.get(demande_id, admin)
        if not self.peut_traiter(admin, demande):
            raise PermissionDeniedError("Seul l'administrateur de la wilaya traite cette demande.")
        if demande.etat != "en_attente":
            raise ConflictError("Cette demande est déjà traitée.")
        texte = None if creer else exiger_motif(motif)
        from app.modules.designations.service import DesignationService

        auth = AuthService(self.db)
        designations = DesignationService(self.db)
        annee = _now().year
        lignes, creees, a_designer = [], [], []
        from app.modules.designations import horloge

        fiche = self.db.get(FichePlan, demande.fiche_id) if demande.fiche_id else None
        plan = fiche.plan if fiche is not None else None
        unite_id = plan.territoire_id if plan is not None else demande.territoire_id
        if plan is not None and plan.periode_id is not None:
            periodes = ("prochaine",) if horloge.est_futur(self.db, plan.periode_id) else ("en_cours",)
        else:
            periodes = ("en_cours", "prochaine")
        with atomic(self.db):
            if creer:
                pris = self._telephones_pris()
                emails: set[str] = set()
                for l in demande.lignes:
                    l = dict(l)
                    if l.get("statut") != "a_creer":
                        lignes.append(l)
                        continue
                    if pris.get(l["telephone"]) or pris.get(l["telephone2"]):
                        raise BusinessRuleError(f"{l['prenom']} {l['nom']} : un numéro est désormais celui d'un autre compte. Refusez la demande avec ce motif.")
                    # L'adresse a pu être prise depuis la demande (homonyme) : on prend la suivante libre.
                    if self.users.get_by_email(l["email"]) is not None or l["email"] in emails:
                        l["email"] = self.email_libre(l["nom"], l["prenom"], emails)
                    emails.add(l["email"])
                    # Création dans la transaction de la demande : tous les comptes, ou aucun.
                    module_id, commune_id, _ = auth.check_rattachement(RoleCode.AGENT_MODULE, demande.module_id, l["commune_id"])
                    if commune_id not in wilaya_administree(self.db, admin):
                        raise PermissionDeniedError("Commune hors de votre wilaya.")
                    compte = User(
                        nom_complet=f"{l['prenom']} {l['nom']}", email=l["email"], telephone=l["telephone"],
                        telephone2=l["telephone2"], mot_de_passe_hash=hash_password(mot_de_passe_initial(l["nom"], l["prenom"], annee, l["email"])),
                        role_code=RoleCode.SANS_ROLE, profil="agent", module_id=None, territoire_id=commune_id,
                        disponible=False, actif=True,
                    )
                    self.db.add(compte)
                    self.db.flush()
                    self.db.refresh(compte)
                    journaliser(self.db, admin, "COMPTE_CREE", "utilisateur", compte.id, role=compte.role_code,
                                demande=demande.id, profil="agent")
                    # Désignation au nom du PCF demandeur, dans l'unité et le semestre de la fiche d'où vient la
                    # demande (module de la demande, plan de la fiche) ; s'il n'en est plus directeur : sans rôle.
                    designe = False
                    for periode in periodes:
                        try:
                            designations.designer(demande.demandeur, compte.id, RoleCode.AGENT_MODULE, periode,
                                                  module_id=demande.module_id, territoire_id=unite_id,
                                                  disponible=True, via_admin=admin, demande_id=demande.id)
                            designe = True
                            break
                        except DomainError:
                            continue
                    if not designe:
                        a_designer.append(compte.nom_complet)
                    l.update(statut="cree", compte_id=compte.id, annee=annee, mdp_code=True)
                    creees.append(l)
                    lignes.append(l)
                demande.etat = "traitee"
            else:
                lignes = [{**l, "statut": "refuse"} if l.get("statut") == "a_creer" else l for l in demande.lignes]
                demande.etat = "refusee"
                demande.motif_refus = texte
            demande.lignes = lignes
            demande.traitee_le = _now()
            demande.traitee_par_id = admin.id
            if creer:
                notifier(self.db, [demande.demandeur], Evenement.COMPTES_CREES,
                         f"L'administrateur a créé {len(creees)} compte(s) : {', '.join(l['email'] for l in creees[:5])}"
                         f"{'…' if len(creees) > 5 else ''}. Mot de passe initial : nom et prénom, {annee}, un tiret et un code "
                         f"de 6 caractères propre à chaque compte (voir le fichier CSV de la demande), à changer à la "
                         f"première connexion. "
                         f"Ajoutez-les à votre fiche avec « Choisir dans les comptes »."
                         + (f" Comptes restés sans rôle (vous n'êtes plus directeur de ce module) : {', '.join(a_designer)} "
                            f"— à désigner dans « Mon équipe »." if a_designer else ""), "demande_comptes", demande.id)
            else:
                notifier(self.db, [demande.demandeur], Evenement.COMPTES_REFUSES,
                         f"Demande de création de comptes refusée par l'administrateur : {texte}", "demande_comptes", demande.id)
            journaliser(self.db, admin, "COMPTES_DEMANDE_TRAITEE", "demande_comptes", demande.id, creer=creer,
                        comptes=[l["compte_id"] for l in creees], motif=texte)
        self.db.refresh(demande)
        return demande
