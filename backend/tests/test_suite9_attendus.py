"""Suite 9, tâche 64 : référentiel des actions attendues par type (C1 à C10), module (1 à 13) et phase (urgence,
relèvement), ses sources, ses déroulés types et ses routes en lecture seule."""

import re
from pathlib import Path

import pytest

from app.modules.exercices import attendus as A
from app.modules.plans.models import Parametres
from tests.conftest import auth

RACINE = Path(__file__).resolve().parents[2]
REFERENCES = RACINE / "references"
ATT = "/api/exercices/attendus"
TYPES = [f"C{i}" for i in range(1, 11)]


# ---------------------------------------------------------------------- contenu


def test_chaque_type_a_une_action_par_module_mobilise_et_par_phase():
    for type_code in TYPES:
        for phase in A.PHASES:
            modules = A.modules_du_type(type_code, phase)
            assert modules, (type_code, phase)
            for module in modules:
                actions = A.attendus(type_code, module, phase)
                assert actions, (type_code, module, phase)
                # Au moins une mission propre au module (pas seulement le socle commun).
                assert [a for a in actions if not A.est_socle(a)], (type_code, module, phase)
            # La chaîne d'alerte et l'autorité sont dans chaque type.
            assert [a for a in A.attendus(type_code, phase=phase) if a.module is None]


def test_un_module_non_prevu_pour_le_type_n_a_aucune_action():
    # Décision 1 du 18/12 : seuls les modules de la table du type sont mobilisés.
    assert A.attendus("C2", 4, A.URGENCE) == []
    assert A.attendus("C8", 3, A.URGENCE) == []
    assert A.attendus("C1", 1, A.RELEVEMENT) == []  # la Protection civile ne participe pas au relèvement
    assert A.demandes_possibles(4, "C2") == []
    # Les actions propres à un type ne sortent pas pour un autre type.
    codes_c1 = {a.code for a in A.attendus("C1")}
    assert "U-M08-11" in codes_c1 and "U-M08-41" not in codes_c1 and "U-M08-21" not in codes_c1


def test_la_table_type_modules_est_lue_sans_etre_modifiee():
    """Décision 2 du 18/12 : la table n'est pas modifiée dans cette suite (comparaison au canevas dans le rapport)."""
    tous = list(range(1, 14))
    rehab = [4, 6, 7, 8, 9, 11, 12, 13]
    assert A.table_des_types() == {
        "C1": (tous, rehab),
        "C2": ([1, 2, 3, 5, 6, 7, 8, 9, 12], [6, 7, 8, 9, 12]),
        "C3": (tous, rehab),
        "C4": ([1, 2, 3, 4, 7, 8, 10, 12, 13], [4, 7, 8, 12, 13]),
        "C5": ([1, 2, 3, 4, 6, 7, 8, 9, 10, 12, 13], [4, 6, 7, 8, 9, 12, 13]),
        "C6": ([1, 2, 3, 4, 6, 7, 8, 9, 10, 12, 13], [4, 6, 7, 9, 12, 13]),
        "C7": ([1, 2, 3, 4, 5, 6, 9, 12, 13], [4, 6, 9, 12, 13]),
        "C8": ([1, 2, 4, 6, 12, 13], [4, 6, 9, 12, 13]),
        "C9": ([1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13], [4, 6, 9, 11, 12, 13]),
        "C10": ([1, 2, 3, 4, 6, 7, 8, 10, 11, 12, 13], rehab),
    }


def test_toutes_les_sources_citees_existent_dans_les_references():
    textes: dict[str, str] = {}
    citees = 0
    for action in A.tous():
        for source in action.sources:
            chemin = REFERENCES / source.fichier
            assert chemin.parent.name in ("textes", "canevas"), source.fichier
            assert chemin.is_file(), source.fichier
            if source.fichier not in textes:
                textes[source.fichier] = A.normaliser(chemin.read_text(encoding="utf-8"))
            assert A.normaliser(source.repere) in textes[source.fichier], (action.code, source.repere)
            citees += 1
    assert citees > 100
    # Les trois sources demandées sont bien utilisées : canevas, décret 19-59, loi 24-04.
    assert set(textes) == {"canevas/canevas_orsec_commune_2022.txt", "textes/decret_19-59.txt", "textes/loi_24-04.txt"}


def test_ce_qui_n_est_ecrit_nulle_part_est_marque_choix_de_l_application():
    for action in A.tous():
        if not action.sources:
            assert action.choix and A.CHOIX_APPLICATION in action.choix, action.code
        if action.choix:
            assert A.CHOIX_APPLICATION in action.choix or "choix du 10/12" in action.choix or "pilote" in action.choix
            assert action.choix_application
        # Jamais « la loi dit » pour un choix.
        assert "la loi dit" not in (action.choix or "")
    # Les délais indicatifs sont tous des choix de l'application : toute action avec un délai le dit.
    assert all(a.choix_application for a in A.tous() if a.delai)


def test_champs_valides_codes_uniques_francais_et_arabe():
    codes = [a.code for a in A.tous()]
    assert len(codes) == len(set(codes))
    colonnes = set(Parametres.__table__.columns.keys())
    for a in A.tous():
        assert re.fullmatch(r"[UR]-(AU|M(0[1-9]|1[0-3]))-[0-9A-Z]{2}", a.code), a.code
        assert a.code[0] == ("U" if a.phase == A.URGENCE else "R")
        assert a.phase in A.PHASES and a.acteur in A.ACTEURS and a.controle in A.CONTROLES
        assert a.depuis is None or a.depuis in A.DEPUIS
        assert a.delai is None or (a.delai in colonnes and (a.delai in A.DELAIS_NOUVEAUX or a.delai in A.DELAIS_EXISTANTS))
        assert a.types is None or a.types <= set(TYPES)
        assert a.module is None or 1 <= a.module <= 13
        assert a.fr.strip() and re.search(r"[\u0600-\u06FF]", a.ar), a.code
        # Un délai part d'un fait.
        assert a.delai is None or a.depuis is not None, a.code
    # Les délais ajoutés sont des colonnes des paramètres, avec la même valeur par défaut.
    for nom, (defaut, _, _) in A.DELAIS_NOUVEAUX.items():
        assert Parametres.__table__.columns[nom].default.arg == defaut


def test_qui_agit_la_protection_civile_intervient_les_autres_modules_a_sa_demande():
    """Décision 6 du 18/12 : en urgence, aucun module autre que la PC n'a de tâche de terrain autonome."""
    for a in A.tous():
        if a.phase != A.URGENCE or a.module in (None, 1) or A.est_socle(a):
            continue
        assert a.acteur in ("pc_demande", "pcf"), a.code
        if a.acteur == "pcf":
            assert a.module in (4, 13), a.code  # information (validée par l'autorité) et bilan
        else:
            assert a.controle in ("demande_pc_executee", "interdiction_prise"), a.code
    # La liste fermée de chaque module (tâche 66) : exemples de la consigne.
    assert "Couper le gaz du secteur" in [a.fr for a in A.demandes_possibles(6)]
    assert "Apporter des citernes d'eau potable" in [a.fr for a in A.demandes_possibles(9)]
    assert "Envoyer un engin pour dégager un axe" in [a.fr for a in A.demandes_possibles(8)]
    # Rien dans la liste fermée d'un module ne relève d'un autre module.
    for module in range(2, 14):
        assert all(a.module == module for a in A.demandes_possibles(module))


@pytest.mark.parametrize("type_code", A.TYPES_DEROULE_COMPLET)
def test_deroule_complet_du_signalement_a_la_levee(type_code):
    etapes = A.deroule(type_code)
    codes = [e.code for e in etapes]
    assert len(codes) == len(A.attendus(type_code))  # complet : toutes les actions attendues
    chaine = ["U-M01-01", "U-M01-02", "U-M01-07", "U-M01-08", "U-AU-01", "U-AU-04", "R-AU-03", "R-AU-04"]
    rangs = [codes.index(c) for c in chaine]
    assert rangs == sorted(rangs)
    assert codes[0] == "U-M01-01" and codes[-1] == "R-AU-04"
    assert [e.rang for e in etapes] == list(range(1, len(etapes) + 1))
    # Module par module : chaque module mobilisé apparaît dans chaque phase.
    for phase in A.PHASES:
        modules = {e.module for e in etapes if e.phase == phase and e.module}
        assert modules == set(A.modules_du_type(type_code, phase))
    # Les actions propres au type sont dans le déroulé.
    propres = {"C1": "U-M08-11", "C2": "U-M02-21", "C4": "U-M08-41"}
    assert propres[type_code] in codes


def test_deroule_court_pour_les_autres_types():
    for type_code in set(TYPES) - set(A.TYPES_DEROULE_COMPLET):
        etapes = A.deroule(type_code)
        assert len(etapes) < len(A.attendus(type_code))
        codes = [e.code for e in etapes]
        assert codes[0] == "U-M01-01" and codes[-1] == "R-AU-04"
        for phase in A.PHASES:
            for module in A.modules_du_type(type_code, phase):
                propres = [e for e in etapes if e.module == module and e.phase == phase
                           and not A.est_socle(A.par_code(e.code))]
                assert len(propres) == 1 or module == 1, (type_code, module, phase)


def test_types_invalides_refuses_a_la_construction():
    with pytest.raises(ValueError):
        A._demande("U-M06-99", 6, "x", "س", (), "ceci n'est pas un type")  # type: ignore[arg-type]


# ---------------------------------------------------------------------- routes et réglages


def test_route_lecture_seule_droits(client, demo, admin_token):
    for compte in ("apc.elkseur", "sg.elkseur", "pcf.m2.elkseur", "wali"):
        res = client.get(ATT, headers=auth(demo(compte)), params={"type_code": "C1"})
        assert res.status_code == 200, (compte, res.text)
    assert client.get(ATT, headers=auth(admin_token)).status_code == 200
    for compte in ("resp.m1.elkseur", "agent.m1.elkseur", "citoyen.a"):
        assert client.get(ATT, headers=auth(demo(compte))).status_code == 403, compte
    assert client.get(ATT).status_code == 401
    # Lecture seule : aucune écriture.
    assert client.post(ATT, headers=auth(admin_token), json={}).status_code in (404, 405, 422)


def test_route_filtres_et_erreurs(client, demo):
    pcf = auth(demo("pcf.m2.elkseur"))
    res = client.get(ATT, headers=pcf, params={"type_code": "C2", "module": 6, "phase": "urgence"})
    assert res.status_code == 200
    lignes = res.json()
    assert lignes and {l["module"] for l in lignes} == {6} and {l["phase"] for l in lignes} == {"urgence"}
    gaz = next(l for l in lignes if l["code"] == "U-M06-01")
    assert gaz["acteur"] == "pc_demande" and gaz["choix_application"] and gaz["sources"] == []
    assert gaz["delai"] == "delai_demande_pc_minutes" and gaz["delai_minutes"] == 30
    assert "قطع الغاز" in gaz["ar"]
    # Module non prévu pour le type : rien.
    assert client.get(ATT, headers=pcf, params={"type_code": "C2", "module": 4}).json() == []
    res = client.get(ATT, headers=pcf, params={"type_code": "C99"})
    assert res.status_code == 404 and "Type de catastrophe inconnu" in res.text
    assert client.get(ATT, headers=pcf, params={"phase": "evaluation"}).status_code == 422
    assert client.get(ATT, headers=pcf, params={"module": 14}).status_code == 422
    # Une action sourcée donne sa citation.
    tout = client.get(ATT, headers=pcf).json()
    levee = next(l for l in tout if l["code"] == "R-AU-03")
    assert [s["citation"] for s in levee["sources"]][0].startswith("décret 19-59, art. 40")
    assert levee["choix_application"] is False


def test_deroule_route(client, demo):
    apc = auth(demo("apc.elkseur"))
    res = client.get(f"{ATT}/deroule/C4", headers=apc)
    assert res.status_code == 200, res.text
    corps = res.json()
    assert corps["complet"] is True and corps["modules_urgence"] == [1, 2, 3, 4, 7, 8, 10, 12, 13]
    assert corps["etapes"][0]["code"] == "U-M01-01" and corps["etapes"][-1]["code"] == "R-AU-04"
    assert client.get(f"{ATT}/deroule/C7", headers=apc).json()["complet"] is False
    assert client.get(f"{ATT}/deroule/C11", headers=apc).status_code == 404
    assert client.get(f"{ATT}/deroule/C1", headers=auth(demo("citoyen.a"))).status_code == 403
    # La route du programme reste celle d'un exercice par numéro.
    assert client.get("/api/exercices/999999", headers=apc).status_code == 404


def test_delais_reglables_par_l_administrateur(client, demo, admin_token):
    res = client.get("/api/admin/parametres", headers=auth(admin_token))
    assert res.status_code == 200
    for nom, (defaut, _, _) in A.DELAIS_NOUVEAUX.items():
        assert res.json()[nom] == defaut
    res = client.patch("/api/admin/parametres", headers=auth(admin_token), json={"delai_confirmation_minutes": 12})
    assert res.status_code == 200 and res.json()["delai_confirmation_minutes"] == 12
    lignes = client.get(ATT, headers=auth(demo("sg.elkseur")), params={"module": 1, "phase": "urgence"}).json()
    assert next(l for l in lignes if l["code"] == "U-M01-01")["delai_minutes"] == 12
    for nom, (_, minimum, maximum) in A.DELAIS_NOUVEAUX.items():
        assert client.patch("/api/admin/parametres", headers=auth(admin_token), json={nom: minimum - 1}).status_code == 422
        assert client.patch("/api/admin/parametres", headers=auth(admin_token), json={nom: maximum + 1}).status_code == 422
    # Seul l'administrateur règle les délais.
    assert client.patch("/api/admin/parametres", headers=auth(demo("apc.elkseur")),
                        json={"delai_confirmation_minutes": 5}).status_code == 403
