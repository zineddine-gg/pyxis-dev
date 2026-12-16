"""Suite 6, tâche 39 : écran de l'assistant (questions proposées, blocs affichés, export sans numéro)."""
from pathlib import Path

import pytest

from app.modules.assistant_ia.base.suggestions import PAR_ROLE, SITUATION
from tests.conftest import auth, plan_sans_evacuation
from tests.test_suite6_recherche import demander

RACINE = Path(__file__).resolve().parents[2]
FRONT = RACINE / "frontend/src"

COMPTES = {
    "citoyen": "citoyen.elkseur", "agent_module": "agent.m1.elkseur", "responsable_module": "resp.m1.elkseur",
    "directeur_module": "pcf.elkseur", "president_apc": "apc.elkseur", "secretaire_general": "sg.elkseur",
    "wali": "wali", "admin": "admin@test.dz",
}


@pytest.mark.parametrize("role", sorted(COMPTES))
@pytest.mark.parametrize("langue", ["fr", "ar"])
def test_chaque_question_proposee_donne_une_reponse_des_donnees(client, demo, db, role, langue):
    """Une question proposée ne mène jamais à un refus ni vers les documents."""
    phrases = PAR_ROLE[role] + SITUATION.get(role, [])
    for fr, ar in phrases:
        phrase = ar if langue == "ar" else fr
        reponse = demander(db, COMPTES[role], phrase, langue=langue)
        assert reponse is not None, (role, phrase)
        assert reponse.origine == "base", (role, phrase)
        texte = reponse.reponse.lower()
        assert "pas accessible" not in texte and "غير متاح بهذا الحساب" not in texte, (role, phrase)
        assert "je n'ai pas trouvé" not in texte and "لم أفهم" not in texte, (role, phrase)


def test_route_des_questions_proposees_selon_le_role_et_la_situation(client, demo):
    jeton = demo("pcf.elkseur")
    r = client.get("/api/assistant/base/suggestions", headers=auth(jeton))
    assert r.status_code == 200
    assert r.json()["plan_en_cours"] is False
    assert r.json()["questions"][0] == "agents disponibles"
    assert len(r.json()["questions"]) <= 4
    plan_sans_evacuation("apc.elkseur@cadm.dz", "C1", "Séisme ressenti à El Kseur.")
    r = client.get("/api/assistant/base/suggestions", headers=auth(jeton))
    assert r.json()["plan_en_cours"] is True
    assert r.json()["questions"][:2] == ["plans en cours", "bilan des victimes"]
    r = client.get("/api/assistant/base/suggestions?langue=ar", headers=auth(jeton))
    assert r.json()["questions"][0] == "المخططات الجارية"
    citoyen = client.get("/api/assistant/base/suggestions", headers=auth(demo("citoyen.elkseur")))
    assert citoyen.status_code == 200 and citoyen.json()["plan_en_cours"] is False
    assert client.get("/api/assistant/base/suggestions").status_code == 401


def test_suggestions_exercice_seul(client, demo):
    plan_sans_evacuation("apc.elkseur@cadm.dz", "C1", "Exercice séisme à El Kseur.", exercice=True)
    r = client.get("/api/assistant/base/suggestions", headers=auth(demo("pcf.elkseur")))
    assert r.json()["plan_en_cours"] is False and r.json()["exercice"] is True


# --- Écran : lecture des fichiers du frontend (pas de navigateur en CI) -------------------------------------------

COMPOSANTS = FRONT / "presentation/components/assistant"
PAGE = FRONT / "presentation/pages/citizen/AssistantPage.tsx"


def _cles(fichier: Path, nom: str) -> set[str]:
    import re

    texte = fichier.read_text(encoding="utf-8")
    debut = texte.index(f"export const {nom}")
    fin = texte.index("\n};", debut)
    return set(re.findall(r'"(s6\.[^"]+)":', texte[debut:fin]))


def test_textes_de_l_ecran_en_francais_et_en_arabe():
    fichier = FRONT / "application/i18n/suite6.ts"
    fr, ar = _cles(fichier, "S6_FR"), _cles(fichier, "S6_AR")
    assert fr == ar, fr ^ ar
    utilisees = set()
    import re

    for f in [*COMPOSANTS.glob("*.tsx"), PAGE]:
        utilisees |= set(re.findall(r't\("(s6\.[^"]+)"', f.read_text(encoding="utf-8")))
    assert utilisees, "les composants utilisent les textes s6"
    assert utilisees <= fr, utilisees - fr


def test_composants_de_l_ecran_et_leurs_regles():
    base = (COMPOSANTS / "ReponseBase.tsx").read_text(encoding="utf-8")
    assert 'href={action.valeur}' in base and 'startsWith("tel:")' in base, "bouton d'appel en tel:"
    assert "aria-pressed" in base and "disabled={props.choixFermes}" in base, "choix au clavier, fermés ensuite"
    assert "setInterval" not in base and "setTimeout" not in base, "pas d'effet de frappe"
    css = (COMPOSANTS / "ReponseBase.css").read_text(encoding="utf-8")
    assert "@media" in css and "max-width" in css, "tableaux lisibles sur téléphone"
    source = (COMPOSANTS / "SourceReponse.tsx").read_text(encoding="utf-8")
    for cle in ("s6.source.base", "s6.source.documents", "s6.source.conseil", "s6.exercice"):
        assert cle in source, cle
    dictee = (COMPOSANTS / "DicteeAssistant.tsx").read_text(encoding="utf-8")
    assert "navigator.onLine" in dictee and "s6.dictee.horsLigne" in dictee, "message clair sans réseau"


def test_la_page_affiche_la_source_les_questions_et_masque_les_numeros_a_l_export():
    page = PAGE.read_text(encoding="utf-8")
    assert "<ContenuReponse" in page and "<SuggestionsAssistant" in page and "<DicteeAssistant" in page
    debut = page.index("function exportConversation")
    assert "masquerTelephones(" in page[debut:debut + 800], "l'export ne garde aucun numéro"
    # les choix ne restent ouverts que sous la dernière réponse
    assert "choixFermes={index < messages.length - 1" in page


def test_le_masquage_du_frontend_suit_celui_du_serveur():
    """Même motif des deux côtés : on le vérifie sur les mêmes exemples avec l'expression du frontend."""
    import re

    from app.modules.assistant_ia.base.normalisation import masquer_telephones

    texte = (FRONT / "data/assistantBaseApi.ts").read_text(encoding="utf-8")
    motif = re.search(r"const TELEPHONE = /(.+)/g;", texte).group(1)
    exemples = ["Appeler le 0550 12 34 56", "tel +213 34 21 00 00", "Plan 2026 du 12/03", "Code 1234"]
    for ex in exemples:
        front = re.sub(motif, "X", ex)
        assert (front != ex) == (masquer_telephones(ex) != ex), ex
