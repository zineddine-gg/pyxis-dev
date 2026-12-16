"""Suite 6, tâche 38 : forme des réponses de la recherche dans la base.

Chaque réponse est une liste de blocs typés (`texte`, `choix`, `fiche`, `tableau`, `lien`) ; chaque bloc porte aussi
son équivalent en texte (`texte`), pour le flux SSE, la lecture à voix haute et l'historique. Les listes donnent
toujours le total, les 10 premières lignes et un lien « Voir tout » : rien n'est coupé sans le dire.
Aucune action ne modifie une donnée : appeler, ouvrir une page, voir sur la carte.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.modules.assistant_ia.base.normalisation import masquer_telephones
from app.modules.assistant_ia.base.textes import t

LIMITE_LISTE = 10
FUSEAU = ZoneInfo("Africa/Algiers")


def maintenant() -> datetime:
    return datetime.now(UTC)


def heure_locale(moment: datetime | None = None, langue: str = "fr") -> str:
    """« 18 h 20 » (heure d'Alger) ; en arabe « 18:20 »."""
    moment = (moment or maintenant()).astimezone(FUSEAU)
    if langue == "ar":
        return f"{moment.hour}:{moment.minute:02d}"
    return f"{moment.hour} h {moment.minute:02d}"


def date_locale(moment: datetime | date | None) -> str:
    if moment is None:
        return ""
    if isinstance(moment, datetime):
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        local = moment.astimezone(FUSEAU)
        return f"{local:%d/%m/%Y} {local.hour} h {local.minute:02d}"
    return f"{moment:%d/%m/%Y}"


@dataclass
class Reponse:
    """Réponse d'une lecture : blocs à l'écran, texte équivalent, et la requête à rejouer (« Afficher à nouveau »)."""

    blocs: list[dict] = field(default_factory=list)
    exercice: bool = False
    total: int | None = None
    refuse: bool = False
    requete: dict | None = None
    hypotheses: list[str] = field(default_factory=list)

    @property
    def texte(self) -> str:
        return "\n".join(b["texte"] for b in self.blocs if b.get("texte"))

    def texte_historique(self, langue: str) -> str:
        """Ce qui est gardé dans l'historique : la réponse sans aucun numéro de téléphone (loi 18-07)."""
        return masquer_telephones(self.texte, t("numero_masque", langue))

    def ajouter(self, *blocs: dict) -> Reponse:
        self.blocs.extend(blocs)
        return self


def bloc_texte(texte: str) -> dict:
    return {"type": "texte", "texte": texte}


def bloc_choix(question: str, choix: list[dict]) -> dict:
    """`choix` : [{id, libelle}] ; la réponse se fait par toucher, par « 1 » / « le premier » ou à la voix."""
    lignes = [question] + [f"{i}. {c['libelle']}" for i, c in enumerate(choix, start=1)]
    return {"type": "choix", "question": question,
            "choix": [{"id": c["id"], "libelle": c["libelle"]} for c in choix], "texte": "\n".join(lignes)}


def bloc_lien(libelle: str, lien: str) -> dict:
    return {"type": "lien", "libelle": libelle, "lien": lien, "texte": f"{libelle} : {lien}"}


def bloc_fiche(titre: str, lignes: list[tuple[str, str]], actions: list[dict] | None = None) -> dict:
    texte = "\n".join([titre] + [f"{libelle} : {valeur}" for libelle, valeur in lignes if valeur])
    return {"type": "fiche", "titre": titre, "lignes": [{"libelle": a, "valeur": b} for a, b in lignes],
            "actions": actions or [], "texte": texte}


def bloc_tableau(titre: str, colonnes: list[str], lignes: list[list[str]], langue: str,
                 lien: str | None = None) -> dict:
    """Total + 10 premières lignes + « Voir tout » (lien vers la page de l'application, si le compte peut l'ouvrir)."""
    total = len(lignes)
    visibles = lignes[:LIMITE_LISTE]
    if total > LIMITE_LISTE:
        resume = t("premiers", langue, n=total, k=LIMITE_LISTE)
    else:
        resume = t("total", langue, n=total)
    voir_tout = {"libelle": t("voir_tout", langue, n=total), "lien": lien} if lien else None
    texte_lignes = [titre, resume] + [" — ".join(c for c in ligne if c) for ligne in visibles]
    if voir_tout and total > LIMITE_LISTE:
        texte_lignes.append(f"{voir_tout['libelle']} : {lien}")
    return {"type": "tableau", "titre": titre, "colonnes": colonnes, "lignes": visibles, "total": total,
            "voir_tout": voir_tout, "texte": "\n".join(texte_lignes)}


def action_appeler(langue: str, numero: str) -> dict:
    return {"type": "appeler", "libelle": t("appeler", langue), "valeur": f"tel:{numero.replace(' ', '')}"}


def action_ouvrir(langue: str, lien: str, cle: str = "ouvrir_page") -> dict:
    return {"type": "ouvrir", "libelle": t(cle, langue), "lien": lien}


def action_carte(langue: str, lien: str) -> dict:
    return {"type": "carte", "libelle": t("voir_carte", langue), "lien": lien}


def pas_accessible(langue: str) -> Reponse:
    """Refus sans dire si la donnée existe."""
    return Reponse(blocs=[bloc_texte(t("pas_accessible", langue))], refuse=True, total=0)


def pas_enregistre(langue: str, qui: str) -> Reponse:
    return Reponse(blocs=[bloc_texte(f"{t('pas_enregistre', langue)} {t('qui_saisit', langue, qui=t(qui, langue))}")],
                   total=0)
