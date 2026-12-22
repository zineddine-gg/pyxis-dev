"""Export d'un plan ORSEC rédigé : JSON (échange, archivage) et PDF (diffusion)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import object_session

from app.modules.designations import horloge
from app.modules.moyens.service import TYPES
from app.modules.organismes.autorites import autorite
from app.modules.rapports.pdf import _Pdf, _section, _tableau, texte_pdf
from app.modules.redaction.models import ETATS_FICHE, ETATS_PLAN, PlanOrsec
from app.modules.redaction.referentiel import CATEGORIES, ETATS_MOYEN

LIBELLES_BILAN = {"deces": "décès", "blesses": "blessés", "disparus": "disparus", "sinistres": "sinistrés", "heberges": "hébergés"}

_CHAMPS = ("compte_id", "nom", "prenom", "fonction", "categorie", "organisme", "commune", "telephone", "telephone2", "email")
_CAT_COURTE = {"cadre": "Cadre", "maitrise": "Maîtrise", "execution": "Exécution"}


def _personne(p: dict) -> dict:
    return {k: p.get(k, "" if k != "compte_id" else None) for k in _CHAMPS}


def moyens_humains(fiche) -> dict[str, int]:
    gens = [p for p in [fiche.responsable or {}, *(fiche.suppleants or []), *(fiche.membres or [])] if p]
    return {c: sum(1 for p in gens if p.get("categorie") == c) for c in CATEGORIES}


def zones_du_plan(plan: PlanOrsec) -> list:
    """Zones à risque du territoire du plan (canevas : cartes des risques, risques partagés), et celles qui
    couvrent toute la wilaya pour un plan communal."""
    from app.modules.risques.models import ZoneRisque
    from app.modules.territoires.repository import TerritoireRepository

    db = object_session(plan)
    if db is None:
        return []
    territoires = TerritoireRepository(db).descendant_ids(plan.territoire)
    if plan.territoire.parent_id is not None:
        territoires.add(plan.territoire.parent_id)
    zones = db.scalars(select(ZoneRisque).where(ZoneRisque.actif.is_(True), ZoneRisque.territoire_id.in_(territoires)))
    return [z for z in zones if z.territoire_id != plan.territoire.parent_id or z.rayon_m is None]


def historique_du_plan(plan: PlanOrsec) -> list[dict]:
    """Tableau de la fiche 01. La déclaration « aucune catastrophe connue » ne s'écrit que s'il est vide."""
    from app.modules.redaction.historique_catastrophes import HistoriqueService

    return HistoriqueService(object_session(plan)).lignes(plan)


def plan_json(plan: PlanOrsec) -> dict:
    historique = historique_du_plan(plan)
    return {
        "reference": plan.reference,
        "libelle": plan.libelle,
        "territoire": plan.territoire.nom,
        "niveau": plan.niveau,
        "version": plan.version,
        "etat": plan.etat,
        "arrete": plan.arrete_numero,
        # L5 : délibération de l'APC / APW qui précède l'approbation.
        "deliberation": plan.deliberation_numero,
        "deliberation_le": plan.deliberation_date.isoformat() if plan.deliberation_date else None,
        "en_vigueur_le": plan.en_vigueur_le.isoformat() if plan.en_vigueur_le else None,
        # Suite 13, tâche 100 (décret 19-59, art. 9).
        "synthese_risques": plan.synthese_risques,
        "synthese_risques_jointe": bool(plan.synthese_fichier),
        "aucune_catastrophe_connue": plan.aucune_catastrophe_le is not None and not historique,
        "historique_catastrophes": [
            {"date": h["date"].isoformat(), "territoire": h["territoire"], "type": h["type_code"],
             "type_libelle": h["type_libelle"], "gravite": h["gravite"], "bilan": h["bilan"]}
            for h in historique
        ],
        "zones_risque": [
            {"libelle": z.libelle, "type": z.type_code, "niveau": z.niveau, "territoire": z.territoire.nom,
             "latitude": z.latitude, "longitude": z.longitude, "rayon_m": z.rayon_m, "communes": list(z.communes or []),
             "sources": list(z.sources or [])}
            for z in zones_du_plan(plan)
        ],
        "modules": [
            {
                "numero": f.module.numero,
                "nom": f.module.nom,
                "nom_arabe": f.module.nom_arabe,
                "autorite": autorite(f.module.numero, plan.niveau)["detail"],
                "etat_fiche": f.etat,
                "responsable": _personne(f.responsable or {}),
                "suppleants": [_personne(p) for p in f.suppleants or []],
                "agents": [_personne(p) for p in f.membres or []],
                "moyens_humains": moyens_humains(f),
                # L5 : missions groupées par phase (urgence puis relèvement) ; « missions » garde celles de l'urgence.
                "missions": list(f.missions or []),
                "missions_releve": list(f.missions_releve or []),
                "moyens": list(f.moyens or []),
            }
            for f in plan.fiches
        ],
    }


def _tel(p: dict) -> str:
    return " / ".join(t for t in (p.get("telephone"), p.get("telephone2")) if t) or "-"


def _nom(p: dict) -> str:
    return f"{p.get('prenom', '')} {p.get('nom', '')}".strip() or "-"


def plan_pdf(plan: PlanOrsec, compression: bool = True) -> bytes:
    pdf = _Pdf(format="A4")
    pdf.set_compression(compression)
    pdf.titre = plan.reference
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.multi_cell(0, 9, texte_pdf(plan.libelle), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    etat = ETATS_PLAN.get(plan.etat, plan.etat)
    if plan.arrete_numero:
        etat += f" - arrêté n° {plan.arrete_numero}"
    if plan.deliberation_numero and plan.deliberation_date:
        assemblee = "APC" if plan.niveau == "commune" else "APW"
        etat += f" - délibération de l'{assemblee} n° {plan.deliberation_numero} du {plan.deliberation_date.strftime('%d/%m/%Y')}"
    pdf.cell(0, 6, texte_pdf(f"État : {etat}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, texte_pdf("Décret exécutif n° 19-59 du 2 février 2019 - canevas ORSEC"), new_x="LMARGIN", new_y="NEXT")

    zones = zones_du_plan(plan)
    if zones:
        from app.modules.risques.models import NIVEAUX_RISQUE

        _section(pdf, "Zones à risque du territoire")
        _tableau(
            pdf, ["Zone", "Type", "Niveau", "Emprise"],
            [[z.libelle, z.type_code, NIVEAUX_RISQUE.get(z.niveau, z.niveau),
              f"{z.territoire.nom}, rayon {z.rayon_m / 1000:.1f} km" if z.rayon_m else f"Tout le territoire ({z.territoire.nom})"]
             for z in zones],
            [86, 14, 20, 60],
        )

    # Suite 13, tâche 100 : synthèse de l'analyse des risques (décret 19-59, art. 9), sous les zones.
    if plan.synthese_risques or plan.synthese_fichier:
        _section(pdf, "Synthèse de l'analyse des risques")
        if plan.synthese_risques:
            pdf.multi_cell(0, 5, texte_pdf(plan.synthese_risques), new_x="LMARGIN", new_y="NEXT")
        if plan.synthese_fichier:
            pdf.multi_cell(0, 5, texte_pdf("Document joint au plan dans l'application."), new_x="LMARGIN", new_y="NEXT")
    historique = historique_du_plan(plan)
    if historique:
        _section(pdf, "Historique des catastrophes")
        _tableau(
            pdf, ["Date", "Catastrophe", "Territoire", "Gravité", "Bilan"],
            [[h["date"].strftime("%d/%m/%Y"), f"{h['type_code']} {h['type_libelle']}", h["territoire"], h["gravite"],
              ", ".join(f"{LIBELLES_BILAN[c]} : {n}" for c, n in (h["bilan"] or {}).items() if c in LIBELLES_BILAN) or "-"]
             for h in historique],
            [22, 48, 32, 20, 58],
        )
    elif plan.aucune_catastrophe_le is not None:
        _section(pdf, "Historique des catastrophes")
        pdf.multi_cell(0, 5, texte_pdf("Aucune catastrophe connue (déclaration du secrétaire général du "
                                    f"{horloge.date_de(plan.aucune_catastrophe_le).strftime('%d/%m/%Y')})."), new_x="LMARGIN", new_y="NEXT")

    for f in plan.fiches:
        _section(pdf, f"Module {f.module.numero} - {f.module.nom}")
        pdf.set_font("Helvetica", "I", 9)
        qui = autorite(f.module.numero, plan.niveau)["detail"]
        if qui:
            pdf.multi_cell(0, 5, texte_pdf(f"Responsable du module (PCF) : {qui}"), new_x="LMARGIN", new_y="NEXT")
        humains = moyens_humains(f)
        pdf.cell(0, 5, texte_pdf(
            f"Fiche : {ETATS_FICHE.get(f.etat, f.etat)} - moyens humains : {humains['cadre']} cadre(s), "
            f"{humains['maitrise']} agent(s) de maîtrise, {humains['execution']} agent(s) d'exécution"),
            new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)
        direction = []
        if f.responsable:
            direction.append(["Responsable", _nom(f.responsable), f.responsable.get("fonction", ""), _tel(f.responsable), f.responsable.get("email", "")])
        for i, p in enumerate(f.suppleants or [], start=1):
            direction.append([f"Suppléant {i}", _nom(p), p.get("fonction", ""), _tel(p), p.get("email", "")])
        _tableau(pdf, ["Rôle", "Nom", "Fonction dans le module", "Téléphones", "E-mail"], direction, [22, 42, 38, 38, 40])
        pdf.ln(2)
        _tableau(
            pdf, ["Agent", "Fonction", "Catégorie", "Téléphones", "E-mail"],
            [[_nom(p), p.get("fonction", ""), _CAT_COURTE.get(p.get("categorie", ""), "-"), _tel(p), p.get("email", "")]
             for p in f.membres or []],
            [44, 38, 18, 38, 42],
        )
        # L5 : missions groupées par phase, urgence puis relèvement.
        for titre, missions in (("Missions - phase d'urgence", f.missions), ("Missions - phase de relèvement", f.missions_releve)):
            if not missions:
                continue
            pdf.ln(1)
            pdf.set_font("Helvetica", "B", 10)
            pdf.cell(0, 6, texte_pdf(titre), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 10)
            for m in missions:
                pdf.multi_cell(0, 5, texte_pdf(f"- {m}"), new_x="LMARGIN", new_y="NEXT")
        if f.moyens:
            pdf.ln(1)
            _tableau(
                pdf, ["Moyen", "Type", "Nombre", "État", "Localisation"],
                [[m.get("designation"), TYPES.get(m.get("nature"), m.get("nature")), m.get("quantite"),
                  ETATS_MOYEN.get(m.get("etat") or "disponible", "-"), m.get("localisation") or "-"] for m in f.moyens],
                [70, 24, 18, 36, 32],
            )
    _actes_signes(pdf, plan)
    return bytes(pdf.output())


# Suite 8, tâche 57 : ordre des actes et libellés de la dernière page du PDF.
_ACTES_PDF = (
    ("approbation", "Approbation de l'autorité du territoire"),
    ("visa", "Visa du wali (décret 19-59, art. 10)"),
    ("secretariat", "Secrétariat du plan (Protection civile)"),
)


def _actes_signes(pdf: _Pdf, plan: PlanOrsec) -> None:
    """Suite 8, tâche 57 : dernière page du PDF, les actes signés du plan dans l'ordre (approbation, visa, secrétariat)
    avec la copie figée du cachet et de la signature de chaque signataire. Rien n'est ajouté pour un plan sans acte."""
    from app.modules.cachets.models import CachetActe
    from app.modules.cachets.service import stockage

    session = object_session(plan)
    if session is None:
        return
    actes = {c.acte: c for c in session.scalars(select(CachetActe).where(CachetActe.plan_id == plan.id))}
    if not actes:
        return
    fichiers = stockage()
    pdf.add_page()
    _section(pdf, "Approbation, visa et secrétariat")
    for acte, titre in _ACTES_PDF:
        c = actes.get(acte)
        if c is None:
            continue
        if pdf.get_y() > pdf.h - 70:
            pdf.add_page()
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, texte_pdf(titre), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 5, texte_pdf(f"{c.nom} - {c.territoire} - le {c.le.strftime('%d/%m/%Y')}"), new_x="LMARGIN", new_y="NEXT")
        haut, x = pdf.get_y() + 1, pdf.l_margin
        posees = 0
        for sorte in ("cachet", "signature"):
            chemin = fichiers.path(getattr(c, sorte))
            if chemin is None:
                continue
            pdf.image(str(chemin), x=x + posees * 60, y=haut, h=32)
            posees += 1
        pdf.set_y(haut + (34 if posees else 0))
        if not posees:
            pdf.cell(0, 5, texte_pdf("(aucune image déposée)"), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)
