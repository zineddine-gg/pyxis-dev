"""Suite 5 : écrans L1 à L6 en français et en arabe.

1. Le serveur donne le code du type de catastrophe à la page citoyenne (situation et situation publique, plans et
   alertes) : l'écran affiche le type dans la langue choisie au lieu du libellé français.
2. Les textes ajoutés par la suite 5 (application/i18n/traductions.ts) existent en français ET en arabe.
3. Terminologie arabe : relèvement = « التعافي », urgence = « الاستعجال », jamais « إعادة التأهيل » dans les textes
   de l'application.
4. Les libellés des contrôles du plan (CC-01 à CC-12) sont traduits par leur code ; en français, ce sont ceux du
   serveur.
5. Les écrans repris ne gardent plus les anciens textes français en dur.
"""

import re
from pathlib import Path

from app.modules.redaction.controles import LIBELLES
from tests.conftest import auth, evac_decl

FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"
I18N = FRONT / "application" / "i18n"
TRAD = I18N / "traductions.ts"

APC, CITOYEN = "apc.elkseur", "citoyen.elkseur"
ARABE = re.compile("[\u0600-\u06FF]")


def _dico(nom: str) -> dict[str, str]:
    """Clés et textes d'un dictionnaire `export const NOM = { "clé": "texte", ... }` de traductions.ts."""
    source = TRAD.read_text(encoding="utf-8")
    debut = source.index(f"export const {nom}")
    fin = source.index("\n};", debut)
    bloc = source[debut:fin]
    paires = re.findall(r'^\s*"([^"]+)":\s*("(?:[^"\\]|\\.)*"|`[^`]*`),?\s*$', bloc, re.M)
    return {cle: texte[1:-1] for cle, texte in paires}


# ---------------------------------------------------------------------- 1. code du type pour la page citoyenne


def test_page_citoyenne_recoit_le_code_du_type(client, demo):
    apc = demo(APC)
    res = client.post("/api/plans", headers=auth(apc),
                      json={**evac_decl("C2"), "type_code": "C2", "motif": "Crue de l'oued Soummam."})
    assert res.status_code in (200, 201), res.text
    alerte = client.post("/api/alertes-autorite", headers=auth(apc),
                         json={"type_code": "C3", "motif_code": "menace", "precision": ""})
    assert alerte.status_code == 201, alerte.text

    situation = client.get("/api/situation", headers=auth(demo(CITOYEN))).json()
    assert situation["type_code"] == "C2"
    assert {p["type_code"] for p in situation["plans"]} == {"C2"}
    assert [a["type_code"] for a in situation["alertes_autorite"]] == ["C3"]

    publique = client.get("/api/situation/publique").json()
    assert "C2" in {p["type_code"] for p in publique["plans"]}
    assert "C3" in {a["type_code"] for a in publique["alertes_autorite"]}


# ---------------------------------------------------------------------- 2. français ET arabe


def test_chaque_texte_existe_en_francais_et_en_arabe():
    fr, ar = _dico("TRAD_FR"), _dico("TRAD_AR")
    assert len(fr) > 300
    assert set(fr) == set(ar)
    vides = [cle for cle in fr if not fr[cle].strip() or not ar[cle].strip()]
    assert vides == []
    # Les variables {x} d'un texte sont les mêmes dans les deux langues.
    variables = re.compile(r"\{(\w+)\}")
    differentes = [cle for cle in fr if set(variables.findall(fr[cle])) != set(variables.findall(ar[cle]))]
    assert differentes == []
    # Le texte arabe est bien en arabe (au moins une lettre arabe), sauf les sigles laissés tels quels.
    sans_arabe = [cle for cle, texte in ar.items()
                  if not re.search(ARABE, texte) and re.search(r"[a-zà-ÿ]{4,}", variables.sub("", texte))]
    assert sans_arabe == []


def test_dictionnaire_enregistre():
    index = (I18N / "index.ts").read_text(encoding="utf-8")
    assert "...TRAD_FR" in index and "...TRAD_AR" in index


# ---------------------------------------------------------------------- 3. terminologie arabe


def test_terminologie_arabe_des_phases():
    ar = _dico("TRAD_AR")
    assert ar["dom.phase.urgence"] == "الاستعجال"
    assert ar["dom.phase.rehabilitation"] == "التعافي"
    assert "التعافي" in ar["dom.phaseNom.rehabilitation"]
    # Aucun texte de l'application ne dit « إعادة التأهيل » pour le relèvement (le canevas officiel du plan, dans
    # ConsultationPlanPage, reste tel qu'il est écrit).
    fautifs = [f.name for f in I18N.glob("*.ts") if "إعادة التأهيل" in f.read_text(encoding="utf-8")]
    assert fautifs == []


# ---------------------------------------------------------------------- 4. contrôles du plan


def test_controles_du_plan_traduits_par_leur_code():
    fr, ar = _dico("TRAD_FR"), _dico("TRAD_AR")
    for code, libelle in LIBELLES.items():
        assert fr[f"cc.{code}"] == libelle, code
        assert ARABE.search(ar[f"cc.{code}"]), code
    redaction = (FRONT / "presentation" / "pro" / "pages" / "RedactionPage.tsx").read_text(encoding="utf-8")
    assert "t(`cc.${c.code}`)" in redaction


# ---------------------------------------------------------------------- 5. plus de textes en dur


ANCIENS_TEXTES = {
    "presentation/pro/renforts.tsx": ["Demander des renforts", "Missions proposées"],
    "presentation/pro/orsecBits.tsx": ["Hors de contrôle", "Demander le plan ORSEC au maire", "confirmé(s) sur"],
    "presentation/pro/pages/AgentPages.tsx": ["Je confirme ma participation", "Alerter mon PCO", "Mes tâches"],
    "presentation/pro/pages/InterventionsPage.tsx": ["Situations remontées", "Aucun agent affecté.", "Agents affectés"],
    "presentation/pro/pages/HomePage.tsx": ["Plan ORSEC actif", "Voir la situation", "Accès rapide"],
    "presentation/pro/pages/MoyensPage.tsx": ["Moyens matériels", "Aucun moyen."],
    "presentation/pro/HorsLigne.tsx": ["Numéros utiles", "Hors ligne"],
    "presentation/pro/pages/PlanConsolePage.tsx": ["Lever le plan"],
    "domain/recommandations.ts": ["Comptes rendus manquants", "Demande acceptée"],
}


def test_les_ecrans_repris_n_ont_plus_les_anciens_textes():
    restes = []
    for fichier, textes in ANCIENS_TEXTES.items():
        source = (FRONT / fichier).read_text(encoding="utf-8")
        # Les commentaires peuvent citer un texte : on ne regarde que le code.
        code = re.sub(r"//[^\n]*|/\*.*?\*/", "", source, flags=re.S)
        restes += [(fichier, t) for t in textes if f'"{t}' in code or f">{t}" in code or f"`{t}" in code
                   or re.search(rf"^\s*{re.escape(t)}", code, re.M)]
    assert restes == []


def test_les_libelles_francais_des_listes_ne_sont_plus_affiches_directement():
    # Les listes du domaine (PHASES, GRAVITES…) restent en français pour le serveur et les PDF ; les écrans repris
    # passent par les clés dom.* traduites.
    listes = re.compile(r"\b(PHASES|PHASE_NOM|NIVEAUX_ALERTE|ETATS_AFFECTATION|ETATS_PARTICIPATION|ETATS_MISSION|"
                        r"ETATS_DEMANDE|ETATS_RENFORT|GRAVITES|TYPES_MOYEN)\[")
    fichiers = ["presentation/pro/renforts.tsx", "presentation/pro/orsecBits.tsx", "presentation/pro/ui.tsx",
                "presentation/pro/pages/AgentPages.tsx", "presentation/pro/pages/InterventionsPage.tsx",
                "presentation/pro/pages/HomePage.tsx", "presentation/pro/pages/FicheModulePage.tsx",
                "presentation/pro/pages/PlanConsolePage.tsx", "presentation/pro/pages/TableauSituationPage.tsx",
                "presentation/pro/pages/SituationPage.tsx", "presentation/pro/pages/DemandesPage.tsx"]
    restes = [f for f in fichiers if listes.search((FRONT / f).read_text(encoding="utf-8"))]
    assert restes == []
