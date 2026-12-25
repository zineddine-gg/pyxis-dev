"""Règles métier des comptes : inscription, connexion, gestion par l'administrateur, rattachements (OC-04)."""

from __future__ import annotations

import re
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.access.permissions import (
    OPTIONAL_TERRITOIRE,
    PERMISSIONS,
    REQUIRES_MODULE,
    REQUIRES_TERRITOIRE,
    ROLE_PERMISSIONS,
    ROLES,
    ROLES_MODULE,
    SELF_REGISTRATION_ROLES,
    AncienRole,
    RoleCode,
)
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.core.security import create_access_token, hash_password, invalider_jetons, verify_password
from app.modules.auth import exceptions as err
from app.modules.auth.bannissement import debloquer, exiger_non_banni
from app.modules.auth.models import Role, User
from app.modules.auth.numeros import verifier_numeros
from app.modules.auth.repository import RoleRepository, UserRepository
from app.modules.auth.schemas import RegisterIn, UserCreateIn, UserUpdateIn, nettoyer_telephone
from app.modules.journal.service import journaliser
from app.modules.organismes.repository import ModuleRepository, OrganismeRepository
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import wilaya_administree

_NIVEAU_LIBELLE = {"commune": "une commune", "wilaya": "une wilaya", "national": "le niveau national"}
# OC-10 : l'administrateur ne donne plus les rôles de module ; ils se donnent par désignation.
REFUS_ROLE_MODULE = (
    "Les rôles de directeur, de suppléant (PCO) et d'agent se donnent par désignation : créez le compte sans rôle ; "
    "le président de l'APC ou le wali désigne le directeur, le directeur ses suppléants et ses agents."
)


_LEURRE: list[str] = []


def _hachage_leurre() -> str:
    """Hachage bcrypt d'un mot de passe tiré au hasard, calculé une fois (même coût que les vrais comptes)."""
    if not _LEURRE:
        import secrets

        _LEURRE.append(hash_password(secrets.token_hex(16)))
    return _LEURRE[0]


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)
        self.roles = RoleRepository(db)
        self.organismes = OrganismeRepository(db)
        self.modules = ModuleRepository(db)
        self.territoires = TerritoireRepository(db)

    def register(self, data: RegisterIn) -> tuple[User, str]:
        role = RoleCode.CITOYEN if data.role == AncienRole.AGRICULTEUR else data.role
        if role not in SELF_REGISTRATION_ROLES:
            raise err.RoleNotAllowed()
        # Suite 4, tâche 27 (loi 25-11) : notice lue, 18 ans ou accord du représentant légal.
        if not data.notice_lue:
            raise BusinessRuleError("Cochez « J'ai lu la notice » pour créer votre compte.")
        if not data.majeur_ou_accord:
            raise BusinessRuleError(
                "Cochez « J'ai 18 ans ou plus, ou l'accord de mon représentant légal » pour créer votre compte."
            )
        # Suite 11, tâche 83 (décision du chef de projet, point 4 de la suite 10) : commune et téléphone obligatoires
        # à l'inscription, côté serveur aussi (l'écran les exige depuis la suite 10). Les comptes déjà créés ne sont
        # pas touchés.
        if not data.telephone:
            raise BusinessRuleError(
                "Indiquez votre numéro de téléphone pour créer votre compte.",
                message_ar="أدخلوا رقم هاتفكم لإنشاء حسابكم.",
            )
        if data.commune_id is None:
            raise BusinessRuleError(
                "Choisissez votre commune pour créer votre compte.",
                message_ar="اختاروا بلديتكم لإنشاء حسابكم.",
            )
        commune = self.territoires.get(data.commune_id)
        if commune is None or commune.type != "commune":
            raise BusinessRuleError(
                "Commune introuvable : choisissez-la dans la liste.",
                message_ar="البلدية غير موجودة: اختاروها من القائمة.",
            )
        # L'adresse déjà prise d'abord : sinon, la réponse dirait sans compte si le numéro d'un autre est banni.
        if self.users.get_by_email(data.email):
            raise err.EmailAlreadyUsed()
        exiger_non_banni(self.db, data.email, (data.telephone,))
        user = self.create_account(
            data.nom_complet, data.email, data.telephone, data.mot_de_passe, role, territoire_id=data.commune_id,
            consentement_le=datetime.now(UTC),
        )
        return user, create_access_token(user.id, user.role_code, user.version_jeton or 0)

    def login(self, email: str, password: str) -> tuple[User, str]:
        user = self.users.get_by_email(email)
        # Tâche 21 : une adresse inconnue coûte le même calcul bcrypt qu'un mauvais mot de passe (durée de réponse
        # identique : elle ne révèle pas quelles adresses ont un compte).
        if user is None:
            verify_password(password, _hachage_leurre())
            raise err.InvalidCredentials()
        if not verify_password(password, user.mot_de_passe_hash):
            raise err.InvalidCredentials()
        if not user.actif:
            raise err.AccountDisabled()
        # Suite 4, tâche 27 : dernière connexion (durée de conservation des comptes inactifs, loi 25-11).
        user.derniere_connexion_le = datetime.now(UTC)
        self.users.save(user)
        return user, create_access_token(user.id, user.role_code, user.version_jeton or 0)

    def check_rattachement(
        self, role: str, module_id: int | None, territoire_id: int | None, organisme_id: int | None = None
    ) -> tuple[int | None, int | None, int | None]:
        """Contrôle les rattachements exigés par le rôle et renvoie (module, territoire, organisme) retenus.

        Agent et responsable : un module et une commune. Directeur : un module et une commune ou une wilaya.
        Président de l'APC : une commune ; wali : une wilaya ; ministre : le niveau national.
        """
        code = RoleCode(role)
        libelle = ROLES[code][0]

        if code in REQUIRES_MODULE:
            if module_id is None:
                raise BusinessRuleError(f"Le rôle « {libelle} » doit être rattaché à un module.")
            if self.modules.get(module_id) is None:
                raise NotFoundError("Module introuvable.")
        else:
            module_id = None

        if code == RoleCode.MINISTRE and territoire_id is None:
            national = self.territoires.national()
            territoire_id = national.id if national else None
        expected = REQUIRES_TERRITOIRE.get(code) or OPTIONAL_TERRITOIRE.get(code)
        if expected is None:
            territoire_id = None
        territoire = self.territoires.get(territoire_id) if territoire_id is not None else None
        if territoire_id is not None and territoire is None:
            raise NotFoundError("Territoire introuvable.")
        if code in REQUIRES_TERRITOIRE and territoire is None or territoire is not None and territoire.type not in expected:
            choix = " ou ".join(_NIVEAU_LIBELLE[n] for n in sorted(expected, key=["commune", "wilaya", "national"].index))
            raise BusinessRuleError(f"Le rôle « {libelle} » doit être rattaché à {choix}.")

        if organisme_id is not None:
            organisme = self.organismes.get(organisme_id)
            if organisme is None:
                raise NotFoundError("Organisme introuvable.")
            if module_id is not None and organisme.module_id not in (None, module_id):
                raise BusinessRuleError("L'organisme choisi ne fait pas partie de ce module.")
        return module_id, territoire_id, organisme_id

    def create_account(
        self,
        nom: str,
        email: str,
        telephone: str | None,
        password: str,
        role: str,
        module_id: int | None = None,
        territoire_id: int | None = None,
        organisme_id: int | None = None,
        telephone2: str | None = None,
        telephone_fixe: str | None = None,
        profil: str | None = None,
        consentement_le: datetime | None = None,
    ) -> User:
        if self.users.get_by_email(email):
            raise err.EmailAlreadyUsed()
        if self.roles.get(role) is None:
            raise err.UnknownRole()
        module_id, territoire_id, organisme_id = self.check_rattachement(role, module_id, territoire_id, organisme_id)
        user = User(
            nom_complet=nom.strip(),
            email=email.lower(),
            telephone=telephone,
            telephone2=telephone2,
            telephone_fixe=telephone_fixe,
            profil=profil,
            mot_de_passe_hash=hash_password(password),
            role_code=role,
            module_id=module_id,
            territoire_id=territoire_id,
            organisme_id=organisme_id,
            disponible=False,
            actif=True,
            consentement_le=consentement_le,
        )
        return self.users.add(user)


class UserAdminService:
    """Gestion des comptes par l'administrateur, limitée à sa wilaya (la wilaya et ses communes) :
    création, modification, désactivation, rôles, rattachements. Un administrateur ne crée ni ne nomme
    un autre administrateur, et ne touche pas au compte d'un autre administrateur."""

    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)
        self.roles = RoleRepository(db)
        self.auth = AuthService(db)

    def _perimetre(self, acting: User) -> set[int]:
        return wilaya_administree(self.db, acting)

    def _exiger_dans_wilaya(self, territoire_id: int | None, acting: User) -> None:
        if territoire_id is None or territoire_id not in self._perimetre(acting):
            raise PermissionDeniedError("Ce rattachement n'est pas dans votre wilaya : vous ne gérez que votre wilaya et ses communes.")

    def _numeros_sans_role(
        self, profil: object, fixe: object, mobile1: object, mobile2: object, module_id: int | None,
        acting: User | None, compte: User | None = None,
    ) -> tuple[str, str | None, str, str]:
        """Compte sans rôle (D9) : pas de module, profil et numéros contrôlés, mobiles qui ne sont pas déjà ceux d'un
        autre compte actif de l'organisation (le compte citoyen de la même personne ne compte pas). Renvoie (profil,
        fixe, mobile 1, mobile 2) normalisés."""
        if module_id is not None:
            raise BusinessRuleError("Un compte sans rôle n'a pas de module : il le reçoit à sa désignation.")
        profil, fixe, mobile1, mobile2 = verifier_numeros(profil, fixe, mobile1, mobile2)
        perimetre = self._perimetre(acting) if acting is not None else None
        # Modification : un numéro que le compte avait déjà n'est pas revérifié (une désactivation n'est pas bloquée).
        deja = {compte.telephone, compte.telephone2} if compte is not None and (
            compte.role_code == RoleCode.SANS_ROLE or compte.profil) else set()
        for nom, mobile in (("Mobile 1", mobile1), ("Mobile 2", mobile2)):
            if mobile in deja:
                continue
            autre = self.users.with_phone(mobile, sauf_id=compte.id if compte is not None else None)
            if autre is not None:
                # Le nom n'est donné que pour un compte de la wilaya de l'administrateur.
                dans_wilaya = perimetre is None or autre.territoire_id in perimetre
                qui = f"du compte « {autre.nom_complet} »" if dans_wilaya else "d'un autre compte"
                raise ConflictError(f"{nom} « {mobile} » : ce numéro est déjà celui {qui}.")
        return profil, fixe, mobile1, mobile2

    @staticmethod
    def _sans_profil(profil: object, fixe: object, compte: User | None = None) -> None:
        """Le profil et le numéro fixe ne se donnent qu'à un compte sans rôle (D9). Une modification qui renvoie les
        valeurs déjà enregistrées (compte désigné depuis) est acceptée : rien ne change."""
        def nouveau(valeur: object, actuel: str | None) -> bool:
            texte = str(valeur or "").strip()
            return bool(texte) and (compte is None or re.sub(r"[ .\-]", "", texte) != (actuel or ""))

        if nouveau(profil, compte.profil if compte else None) or nouveau(fixe, compte.telephone_fixe if compte else None):
            raise BusinessRuleError("Le profil et le numéro fixe ne se donnent qu'à un compte créé sans rôle.")

    def list(
        self, q: str | None, role_code: str | None, actif: bool | None, organisme_id: int | None = None,
        acting: User | None = None, limit: int | None = None, offset: int = 0,
    ) -> list[User]:
        users = self.users.list(q, role_code, actif, organisme_id)
        if acting is not None:
            perimetre = self._perimetre(acting)
            users = [u for u in users if u.territoire_id in perimetre]
        return users if limit is None else users[offset:offset + limit]

    def get(self, user_id: int, acting: User | None = None) -> User:
        user = self.users.get(user_id)
        if user is None or acting is not None and user.territoire_id not in self._perimetre(acting):
            # Même réponse qu'un compte inexistant : on ne révèle pas les comptes des autres wilayas.
            raise err.UserNotFound()
        return user

    def create(self, data: UserCreateIn, acting: User | None = None) -> User:
        if acting is not None:
            if data.role_code == RoleCode.ADMIN:
                raise PermissionDeniedError("Un administrateur ne peut pas créer un autre administrateur.")
            if data.role_code in ROLES_MODULE:
                raise PermissionDeniedError(REFUS_ROLE_MODULE)
            _, territoire_id, _ = self.auth.check_rattachement(
                data.role_code, data.module_id, data.territoire_id, data.organisme_id
            )
            self._exiger_dans_wilaya(territoire_id, acting)
        telephone, telephone2, telephone_fixe, profil = data.telephone, data.telephone2, None, None
        if data.role_code == RoleCode.SANS_ROLE:
            # D9 : compte créé sans rôle, avec son profil et ses numéros (fixe pour un responsable, deux mobiles).
            profil, telephone_fixe, telephone, telephone2 = self._numeros_sans_role(
                data.profil, data.telephone_fixe, data.telephone, data.telephone2, data.module_id, acting
            )
        else:
            self._sans_profil(data.profil, data.telephone_fixe)
        user = self.auth.create_account(
            data.nom_complet,
            data.email,
            telephone,
            data.mot_de_passe,
            data.role_code,
            data.module_id,
            data.territoire_id,
            data.organisme_id,
            telephone2,
            telephone_fixe=telephone_fixe,
            profil=profil,
        )
        details = {"role": user.role_code}
        if profil:
            details["profil"] = profil
        with atomic(self.db):
            journaliser(self.db, acting, "COMPTE_CREE", "utilisateur", user.id, **details)
        return user

    def _proteger_designation(self, user: User, changes: dict) -> None:
        """OC-10 : rôle, module et territoire d'un compte désigné se changent par désignation, pas par l'écran des
        comptes ; son profil ne change pas tant qu'il est désigné. « Changement » = valeur différente de celle du
        compte (le formulaire renvoie souvent les valeurs actuelles). Nom, e-mail, numéros, mot de passe et
        activation restent modifiables."""
        from app.modules.designations.service import DesignationService

        def change(cle: str) -> bool:
            return cle in changes and changes[cle] != getattr(user, cle)

        if change("role_code") and changes["role_code"] in ROLES_MODULE:
            raise PermissionDeniedError(REFUS_ROLE_MODULE)
        designations = DesignationService(self.db)
        occupe = designations.occupe_un_semestre(user.id)
        quoi = f"{occupe.libelle}, {occupe.periode.libelle}" if occupe is not None else None
        if user.role_code in ROLES_MODULE and (change("role_code") or change("module_id") or change("territoire_id")):
            raise PermissionDeniedError(
                f"Ce compte est désigné ({quoi}) : sa désignation se change dans l'écran Désignations." if quoi
                else "Ce compte a un rôle de module : il se change par désignation (écran Désignations)."
            )
        if user.role_code == RoleCode.SANS_ROLE and occupe is not None and (change("role_code") or change("territoire_id")):
            raise PermissionDeniedError(f"Ce compte est désigné ({quoi}) : sa désignation se change dans l'écran Désignations.")
        # Organisme d'un compte désigné (même seulement prévu) : il reste compatible avec le module de la désignation,
        # sinon la bascule donnerait le rôle d'un module avec l'organisme d'un autre (t1-donnees-migration-5).
        if occupe is not None and change("organisme_id") and changes["organisme_id"] is not None:
            from app.modules.organismes.models import Organisme

            organisme = self.db.get(Organisme, changes["organisme_id"])
            if organisme is not None and organisme.module_id not in (None, occupe.module_id):
                raise PermissionDeniedError(
                    f"{user.nom_complet} est désigné(e) {occupe.libelle} : « {organisme.nom} » ne fait pas partie de ce module."
                )
        nouveau_profil = str(changes.get("profil") or "").strip() if "profil" in changes else None
        if occupe is not None and nouveau_profil is not None and nouveau_profil != (user.profil or ""):
            raise PermissionDeniedError(
                f"{user.nom_complet} est désigné(e) {occupe.libelle} : son profil ne change pas tant qu'il est désigné."
            )

    def update(self, user_id: int, data: UserUpdateIn, acting: User) -> User:
        user = self.get(user_id, acting)
        changes = data.model_dump(exclude_unset=True)
        if user.role_code == RoleCode.ADMIN and user.id != acting.id:
            raise PermissionDeniedError("Le compte d'un autre administrateur ne peut pas être modifié.")
        if changes.get("role_code") == RoleCode.ADMIN and user.role_code != RoleCode.ADMIN:
            raise PermissionDeniedError("Un administrateur ne peut pas nommer un autre administrateur.")
        self._proteger_designation(user, changes)

        if "email" in changes and changes["email"].lower() != user.email:
            if self.users.get_by_email(changes["email"]):
                raise err.EmailAlreadyUsed()
            user.email = changes["email"].lower()

        loses_admin = user.role_code == RoleCode.ADMIN and user.actif and (
            ("role_code" in changes and changes["role_code"] != RoleCode.ADMIN)
            or changes.get("actif") is False
        )
        if changes.get("actif") is False and user.id == acting.id:
            raise err.SelfDeactivationForbidden()
        if loses_admin and self.users.count_active_with_role(RoleCode.ADMIN) <= 1:
            raise err.LastAdminProtected()

        role = changes.get("role_code", user.role_code)
        if self.roles.get(role) is None:
            raise err.UnknownRole()
        module_id = changes["module_id"] if "module_id" in changes else user.module_id
        territoire_id = changes["territoire_id"] if "territoire_id" in changes else user.territoire_id
        organisme_id = changes["organisme_id"] if "organisme_id" in changes else user.organisme_id
        if role in RoleCode.__members__.values():
            module_id, territoire_id, organisme_id = self.auth.check_rattachement(role, module_id, territoire_id, organisme_id)
            self._exiger_dans_wilaya(territoire_id, acting)
        elif changes.get("actif") or "role_code" in changes:
            # Rôle retiré par l'OC-04 (compte gelé) : il faut d'abord lui attribuer un rôle actuel.
            raise BusinessRuleError("Ce compte a un rôle retiré : attribuez-lui un rôle actuel avant de le réactiver.")
        numeros_sans_role = None

        def garder(cle: str) -> object:
            return changes[cle] if cle in changes else getattr(user, cle)

        if changes.get("actif") is True:
            debloquer(self.db, user)  # compte banni réactivé depuis « Comptes »

        if role == RoleCode.SANS_ROLE:
            # D9 : profil et numéros revérifiés ensemble (valeurs envoyées, sinon celles du compte).
            numeros_sans_role = self._numeros_sans_role(
                garder("profil"), garder("telephone_fixe"), garder("telephone"), garder("telephone2"),
                changes.get("module_id"), acting, compte=user,
            )
        elif role in ROLES_MODULE and (user.profil == "agent" or user.profil and user.telephone_fixe) \
                and {"profil", "telephone_fixe", "telephone", "telephone2"} & changes.keys():
            # OC-10 : compte créé sans rôle puis désigné (il a un profil) : mêmes contrôles D9 de ses numéros (fixe 034
            # pour un responsable, deux mobiles différents et libres). Un ancien compte de responsable sans fixe (profil
            # déduit à la reprise) garde le contrôle d'avant.
            numeros_sans_role = self._numeros_sans_role(
                garder("profil"), garder("telephone_fixe"), garder("telephone"), garder("telephone2"),
                None, acting, compte=user,
            )
        else:
            self._sans_profil(changes.get("profil"), changes.get("telephone_fixe"), compte=user)
            # Numéros laissés tels quels par le schéma (rôle non envoyé) : contrôle d'avant (déjà nettoyés : inchangés).
            for cle in ("telephone", "telephone2"):
                if cle in changes:
                    try:
                        changes[cle] = nettoyer_telephone(changes[cle])
                    except ValueError as exc:
                        raise BusinessRuleError(str(exc)) from exc

        user.role_code = role
        user.module_id = module_id
        user.territoire_id = territoire_id
        user.organisme_id = organisme_id
        if "nom_complet" in changes:
            user.nom_complet = changes["nom_complet"].strip()
        if "telephone" in changes:
            user.telephone = changes["telephone"]
        if "telephone2" in changes:
            user.telephone2 = changes["telephone2"]
        if numeros_sans_role is not None:
            user.profil, user.telephone_fixe, user.telephone, user.telephone2 = numeros_sans_role
        if "actif" in changes:
            user.actif = changes["actif"]
        if changes.get("mot_de_passe"):
            user.mot_de_passe_hash = hash_password(changes["mot_de_passe"])
            invalider_jetons(user)  # suite 4, tâche 29 : réinitialisation par l'administrateur

        with atomic(self.db):
            journaliser(
                self.db, acting, "COMPTE_MODIFIE", "utilisateur", user.id,
                champs=sorted(k for k in changes if k != "mot_de_passe"), role=role,
            )
        # Les relations chargées doivent refléter les changements.
        self.db.refresh(user, attribute_names=["role", "organisme", "territoire", "module"])
        return user


class ProfilService:
    """Ce que chacun règle sur son propre compte."""

    def __init__(self, db: Session):
        self.db = db
        self.territoires = TerritoireRepository(db)

    def set_disponibilite(self, agent: User, disponible: bool) -> User:
        if agent.role_code != RoleCode.AGENT_MODULE:
            raise PermissionDeniedError("Seuls les agents de module indiquent leur disponibilité.")
        with atomic(self.db):
            agent.disponible = disponible
            journaliser(self.db, agent, "DISPONIBILITE", "utilisateur", agent.id, disponible=disponible)
        return agent

    def set_commune(self, citoyen: User, commune_id: int | None) -> User:
        if citoyen.role_code != RoleCode.CITOYEN:
            raise PermissionDeniedError("Seul un citoyen choisit sa commune de résidence.")
        if commune_id is not None:
            commune = self.territoires.get(commune_id)
            if commune is None or commune.type != "commune":
                raise NotFoundError("Commune introuvable.")
        citoyen.territoire_id = commune_id
        self.db.commit()
        self.db.refresh(citoyen, attribute_names=["territoire"])
        return citoyen


    def changer_mot_de_passe(self, user: User, actuel: str, nouveau: str) -> str:
        """Le mot de passe n'est jamais écrit au journal. Refus en 422 : un 401 déconnecterait la personne."""
        if not verify_password(actuel, user.mot_de_passe_hash):
            raise BusinessRuleError("Le mot de passe actuel est faux.")
        if actuel == nouveau:
            raise BusinessRuleError("Le nouveau mot de passe doit être différent de l'ancien.")
        with atomic(self.db):
            user.mot_de_passe_hash = hash_password(nouveau)
            # Suite 4, tâche 29 : les autres sessions sont fermées ; la personne reçoit un nouveau jeton.
            invalider_jetons(user)
            journaliser(self.db, user, "MOT_DE_PASSE_MODIFIE", "utilisateur", user.id)
        return create_access_token(user.id, user.role_code, user.version_jeton)

    def set_telephones(self, user: User, telephone: str | None, telephone2: str | None) -> User:
        if telephone and telephone2 and telephone == telephone2:
            raise BusinessRuleError("Les deux numéros doivent être différents.")
        if user.role_code == RoleCode.CITOYEN:
            exiger_non_banni(self.db, telephones=(telephone, telephone2), sauf_user_id=user.id)
        user.telephone = telephone
        user.telephone2 = telephone2
        with atomic(self.db):
            journaliser(self.db, user, "TELEPHONES_MODIFIES", "utilisateur", user.id)
        self.db.refresh(user)
        return user


class RoleService:
    def __init__(self, db: Session):
        self.roles = RoleRepository(db)

    def list(self) -> list[Role]:
        return [r for r in self.roles.list() if r.code in RoleCode.__members__.values()]

    def sync_reference_data(self) -> None:
        """Aligne les tables roles / permissions / role_permissions sur le référentiel du code.

        Les rôles retirés par l'OC-04 restent en base (des comptes gelés y sont rattachés) mais
        perdent toutes leurs permissions.
        """
        perms = {code: self.roles.upsert_permission(code, label) for code, label in PERMISSIONS.items()}
        for code, (label, groupe, description) in ROLES.items():
            self.roles.upsert_role(code, label, groupe, description, [perms[p] for p in sorted(ROLE_PERMISSIONS[code])])
        for ancien in AncienRole:
            role = self.roles.get(ancien)
            if role is not None:
                role.groupe = "Rôle retiré (OC-04)"
                role.permissions = []
        self.roles.commit()
