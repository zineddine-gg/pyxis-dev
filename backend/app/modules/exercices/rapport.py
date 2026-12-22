"""Suite 13, tâche 102 : rapport de chaque exercice terminé ou interrompu (décret 19-59, art. 48 : « à l'issue de chaque
simulation, un rapport détaillé est établi »), même si aucun plan n'a été déclenché.

- Un rapport par exercice (« REX-0001 ») : l'exercice, comment il a fini et pourquoi, son déroulement (journal horodaté,
  mêmes titres que le bilan) et sa note. Le contenu est figé à la fin de l'exercice ; seule la note se met à jour quand
  le pilote la recalcule. Un exercice fini avant cette tâche reçoit le sien à la première lecture.
- Adressé comme le rapport de levée (art. 48) : exercice communal → wali, exercice de wilaya → ministre de l'Intérieur
  (ou leur représentant en cours). Sans compte pour le recevoir, l'autorité est prévenue de le transmettre par ses canaux.
- Lu par l'autorité, le secrétaire général et le pilote du territoire, par le PCF de la Protection civile du territoire
  et par le destinataire. Le rapport de levée du plan d'exercice, s'il y en a un, reste à part : son numéro est cité.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from fpdf import FPDF
from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, select
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship
from sqlalchemy.orm.attributes import flag_modified

from app.core.access.permissions import RoleCode
from app.core.database import Base, atomic
from app.core.exceptions import ConflictError, NotFoundError
from app.modules.auth.models import User
from app.modules.exercices.models import AVIS_PC, ExerciceNote, ExerciceProgramme, raison_de_fin
from app.modules.notifications.service import Evenement, notifier
from app.modules.plans.destinataires import autorites_crise, delegation_de, est_autorite
from app.modules.rapports.models import DESTINATAIRE_DU_NIVEAU, DESTINATAIRE_LIBELLE, RapportLevee
from app.modules.rapports.pdf import _date, _duree, _ligne, _Pdf, _section, _tableau, latin1
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository

log = logging.getLogger("cadm.exercices")


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(valeur: datetime | None) -> datetime | None:
    return valeur.replace(tzinfo=UTC) if valeur is not None and valeur.tzinfo is None else valeur


def _iso(valeur: datetime | None) -> str | None:
    valeur = _aware(valeur)
    return valeur.isoformat() if valeur else None


class RapportExercice(Base):
    __tablename__ = "rapports_exercice"

    id: Mapped[int] = mapped_column(primary_key=True)
    exercice_id: Mapped[int] = mapped_column(ForeignKey("exercices_programmes.id", ondelete="CASCADE"), unique=True,
                                             index=True)
    # wali | ministre (comme le rapport de levée)
    destinataire_role: Mapped[str] = mapped_column(String(20))
    destinataire_territoire_id: Mapped[int | None] = mapped_column(ForeignKey("territoires.id"), nullable=True)
    # Comptes du destinataire prévenus ; 0 : l'autorité transmet le rapport par ses canaux ; vide : exercice d'avant.
    destinataires_prevenus: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contenu: Mapped[dict] = mapped_column(JSON, default=dict)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    exercice: Mapped[ExerciceProgramme] = relationship(lazy="joined")

    @property
    def reference(self) -> str:
        return f"REX-{self.id:04d}"


class RapportExerciceService:
    def __init__(self, db: Session):
        self.db = db
        self.territoires = TerritoireRepository(db)

    # ------------------------------------------------------------------ contenu

    def _deroulement(self, exercice: ExerciceProgramme) -> list[dict]:
        from app.modules.exercices.bilan import _titre
        from app.modules.exercices.service import journal_de_l_exercice

        lignes = []
        for j in journal_de_l_exercice(self.db, exercice):
            titre = _titre(j.action)
            if titre is not None:
                lignes.append({"date": _iso(j.date), "titre_fr": titre[0], "titre_ar": titre[1],
                               "acteur": j.acteur.nom_complet if j.acteur else None})
        return lignes

    def _note(self, exercice: ExerciceProgramme) -> dict | None:
        g = self.db.scalar(select(ExerciceNote).where(ExerciceNote.exercice_id == exercice.id, ExerciceNote.cible == "global"))
        if g is None:
            return None
        detail = (g.detail or {}).get("global", {})
        return {"note": g.note, "chaine": detail.get("chaine"), "modules": detail.get("modules"),
                "autorite": detail.get("autorite"), "commentaire_fr": g.commentaire_fr, "commentaire_ar": g.commentaire_ar,
                "calculee_le": _iso(g.calculee_le)}

    def _contenu(self, exercice: ExerciceProgramme) -> dict:
        from app.modules.exercices.service import plans_de_l_exercice
        from app.modules.signalements.models import Signalement

        debut, fin = _aware(exercice.lance_le), _aware(exercice.termine_le)
        raison = raison_de_fin(exercice)
        plans = []
        for plan in plans_de_l_exercice(self.db, exercice):
            rapport = self.db.scalar(select(RapportLevee).where(RapportLevee.plan_id == plan.id))
            plans.append({"reference": plan.reference, "libelle": plan.libelle,
                          "rapport": rapport.reference if rapport else None})
        return {
            "type_code": exercice.type_code, "type_nom": exercice.type_ref.libelle, "territoire": exercice.territoire.nom,
            "niveau": exercice.territoire.type, "date_prevue": exercice.date_prevue.isoformat(),
            "avis_pc": exercice.avis_pc, "avis_precision": exercice.avis_precision or "",
            "lance_par": exercice.lance_par.nom_complet if exercice.lance_par else None, "lance_le": _iso(debut),
            "termine_par": exercice.termine_par.nom_complet if exercice.termine_par else None, "termine_le": _iso(fin),
            "duree_minutes": max(0, round((fin - debut).total_seconds() / 60)) if debut and fin else None,
            "fin": exercice.fin or "terminee", "raison_fr": raison[0], "raison_ar": raison[1],
            "precision_fin": exercice.precision_fin or "",
            "signalements": len(self.db.scalars(
                select(Signalement.id).where(Signalement.exercice_id == exercice.id)).all()),
            "plans": plans, "deroulement": self._deroulement(exercice), "note": self._note(exercice),
        }

    # ------------------------------------------------------------------ création à la fin de l'exercice

    def _destinataire(self, exercice: ExerciceProgramme):
        """(rôle, territoire du wali ou None, comptes à prévenir)."""
        role = DESTINATAIRE_DU_NIVEAU[exercice.territoire.type]
        cible = exercice.territoire.parent if exercice.territoire.type == "commune" else self.territoires.national()
        comptes = autorites_crise(self.db, cible) if cible is not None else []
        return role, (cible if role == "wali" else None), comptes

    def of_exercice(self, exercice_id: int) -> RapportExercice | None:
        return self.db.scalar(select(RapportExercice).where(RapportExercice.exercice_id == exercice_id))

    def creer(self, exercice: ExerciceProgramme, prevenir: bool = True) -> RapportExercice:
        """Un seul rapport par exercice. `prevenir` faux : exercice fini avant cette tâche, personne n'est dérangé."""
        existant = self.of_exercice(exercice.id)
        if existant is not None:
            return existant
        role, cible, comptes = self._destinataire(exercice)
        rapport = RapportExercice(exercice_id=exercice.id, destinataire_role=role,
                                  destinataire_territoire_id=cible.id if cible is not None else None,
                                  contenu=self._contenu(exercice))
        self.db.add(rapport)
        self.db.flush()
        if prevenir:
            quoi = f"exercice {exercice.type_ref.libelle.lower()} sur {exercice.territoire.nom}"
            notes = notifier(self.db, comptes, Evenement.EXERCICE_TERMINE,
                             f"Rapport d'exercice reçu : {quoi} ({rapport.reference}).",
                             "rapport_exercice", exercice.id, exercice=True)
            rapport.destinataires_prevenus = len(notes)
            if not notes:
                notifier(self.db, autorites_crise(self.db, exercice.territoire), Evenement.EXERCICE_TERMINE,
                         f"Rapport d'exercice {rapport.reference} à transmettre par vos canaux : aucun compte de "
                         f"« {self.destinataire_libelle(rapport)} » dans l'application (décret 19-59, art. 48).",
                         "rapport_exercice", exercice.id, exercice=True)
        self.db.flush()
        return rapport

    def noter(self, exercice: ExerciceProgramme) -> None:
        """La note, calculée à la fin de l'exercice ou recalculée par le pilote, est reprise dans le rapport."""
        rapport = self.of_exercice(exercice.id)
        if rapport is not None:
            rapport.contenu = {**rapport.contenu, "note": self._note(exercice)}
            flag_modified(rapport, "contenu")
            self.db.flush()

    # ------------------------------------------------------------------ lecture

    def destinataire_libelle(self, rapport: RapportExercice) -> str:
        libelle, territoire = DESTINATAIRE_LIBELLE[rapport.destinataire_role], self.destinataire_territoire(rapport)
        return f"{libelle} — {territoire}" if territoire else libelle

    @staticmethod
    def destinataire_territoire(rapport: RapportExercice) -> str | None:
        cible = rapport.exercice.territoire.parent if rapport.destinataire_territoire_id else None
        return cible.nom if cible is not None else None

    def _autorite_ou_representant(self, user: User, territoire: Territoire, exercice: ExerciceProgramme) -> bool:
        """L'autorité du territoire ; ou son représentant en cours, pour un exercice fini depuis le début de sa
        délégation (même règle que les rapports de levée, décision du 22/12)."""
        if est_autorite(user, territoire):
            return True
        delegation = delegation_de(self.db, user)
        if delegation is None or delegation.territoire_id != territoire.id:
            return False
        return exercice.termine_le is None or _aware(exercice.termine_le) >= _aware(delegation.debut)

    def _peut_lire(self, user: User, exercice: ExerciceProgramme) -> bool:
        from app.modules.exercices.service import ExerciceService

        service = ExerciceService(self.db)
        territoire = exercice.territoire
        if self._autorite_ou_representant(user, territoire, exercice) or service.est_pilote(user, exercice):
            return True
        du_territoire = user.territoire_id == territoire.id
        if du_territoire and (user.role_code == RoleCode.SECRETAIRE_GENERAL or service._pcf_secours(user)):
            return True
        # Destinataire (art. 48) : le wali de la commune et son secrétaire général, le ministre pour une wilaya.
        if territoire.type == "commune" and territoire.parent is not None:
            return self._autorite_ou_representant(user, territoire.parent, exercice) or (
                user.role_code == RoleCode.SECRETAIRE_GENERAL and user.territoire_id == territoire.parent_id)
        return user.role_code == RoleCode.MINISTRE

    def get_for(self, exercice_id: int, user: User) -> RapportExercice:
        exercice = self.db.get(ExerciceProgramme, exercice_id)
        if exercice is None or not self._peut_lire(user, exercice):
            raise NotFoundError("Exercice introuvable.")
        if exercice.termine_le is None:
            raise ConflictError("Le rapport s'établit à la fin de l'exercice.")
        rapport = self.of_exercice(exercice.id)
        if rapport is None:
            from app.modules.exercices.bilan import BilanService

            BilanService(self.db)._notes_a_jour(exercice)
            with atomic(self.db):
                rapport = self.creer(exercice, prevenir=False)
        return rapport

    def lister(self, user: User) -> list[RapportExercice]:
        """Rapports d'exercice lisibles par le compte, du plus récent au plus ancien."""
        rapports = self.db.scalars(select(RapportExercice).order_by(RapportExercice.id.desc()))
        return [r for r in rapports if self._peut_lire(user, r.exercice)]


def clore_avec_rapport(db: Session, exercice: ExerciceProgramme) -> None:
    """Après la fin de l'exercice : la note est calculée et reprise dans le rapport. Un défaut du calcul n'empêche ni la
    fin de l'exercice ni son rapport (la note se calcule alors à la lecture du bilan)."""
    from app.modules.exercices.bilan import BilanService

    try:
        BilanService(db)._notes_a_jour(exercice)
    except Exception:  # noqa: BLE001 (la fin de l'exercice est déjà enregistrée)
        db.rollback()
        log.exception("Note de l'exercice %s non calculée à sa fin.", exercice.id)


# ---------------------------------------------------------------------- PDF


def rapport_exercice_pdf(contenu: dict, reference: str, destinataire: str, compression: bool = True) -> bytes:
    pdf: FPDF = _Pdf(format="A4")
    pdf.set_compression(compression)
    pdf.titre = f"{reference} [EXERCICE]"
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.multi_cell(0, 9, latin1(f"[EXERCICE] Rapport d'exercice - {contenu['type_nom']} - {contenu['territoire']}"),
                   new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, latin1(f"Destinataire : {destinataire} (décret n° 19-59, art. 48)"), new_x="LMARGIN", new_y="NEXT")

    _section(pdf, "1. L'exercice")
    _ligne(pdf, "Date prévue", "/".join(reversed(contenu["date_prevue"].split("-"))))
    _ligne(pdf, "Avis de la Protection civile", " - ".join(
        x for x in (AVIS_PC.get(contenu.get("avis_pc") or ""), contenu.get("avis_precision")) if x))
    _ligne(pdf, "Lancé par", f"{contenu.get('lance_par') or '-'} le {_date(contenu.get('lance_le'))}")
    _ligne(pdf, "Fin", f"{contenu.get('termine_par') or '-'} le {_date(contenu.get('termine_le'))}")
    _ligne(pdf, "Raison de la fin", contenu["raison_fr"])
    if contenu.get("precision_fin"):
        _ligne(pdf, "Précision", contenu["precision_fin"])
    _ligne(pdf, "Durée", _duree(contenu.get("duree_minutes")))
    _ligne(pdf, "Signalements d'exercice", contenu.get("signalements", 0))
    plans = [p["reference"] + (f" (rapport de levée {p['rapport']})" if p.get("rapport") else "") for p in contenu["plans"]]
    _ligne(pdf, "Plans déclenchés", ", ".join(plans) or "Aucun plan déclenché pendant cet exercice.")

    _section(pdf, "2. Note")
    note = contenu.get("note")
    if note:
        _ligne(pdf, "Note de l'exercice", f"{note['note']}/20 (chaîne d'alerte {note['chaine']}/20, modules "
               f"{note['modules']}/20, autorité {note['autorite']}/20)")
        _ligne(pdf, "Commentaire", note.get("commentaire_fr"))
    else:
        _ligne(pdf, "Note de l'exercice", "Pas encore calculée.")

    _section(pdf, "3. Déroulement")
    _tableau(pdf, ["Heure", "Étape", "Par"],
             [[_date(e["date"]), e["titre_fr"], e.get("acteur") or "Plateforme"] for e in contenu["deroulement"]],
             [38, 92, 50])
    return bytes(pdf.output())
