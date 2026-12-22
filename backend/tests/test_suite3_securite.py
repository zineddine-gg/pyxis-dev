"""Suite 3, tâche 21 : audit de sécurité (docs-projet/AUDIT_SECURITE.md).

1. Inventaire de TOUTES les routes : chacune est publique et listée, vérifiée dans sa propre fonction (flux) ou protégée
   par un contrôle d'accès (connexion, rôle). Sans jeton ou avec un jeton faux : 401.
2. Matrice des rôles : pour plusieurs comptes, toute route réservée à des permissions qu'ils n'ont pas répond 403.
3. Routes ouvertes à tout compte connecté : liste relue, une raison par route ; balayage d'un compte citoyen avec des
   corps de requête valides : les routes qu'il atteint (ni 401, ni 403, ni 404) sont toutes dans une liste relue.
4. Jetons, secret, limite des connexions, en-têtes de sécurité, CORS, /metrics, envois de fichiers, journaux.
"""

from __future__ import annotations

import ast
import inspect
import logging
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.core import database, securite_http
from app.core.access.permissions import RoleCode
from app.core.config import get_settings
from app.core.securite_http import LimiteConnexions, SecretFaibleError, TropDeTentativesError, verifier_secret_jwt
from app.main import create_app
from tests.conftest import PNG, auth, create_signalement, login, register
from tests.test_access import PUBLIC

BACKEND = Path(__file__).resolve().parents[1]
RACINE = BACKEND.parent
ADMIN = ("admin@test.dz", "Test-Admin-2026!")

# Routes sans contrôle d'accès dans leurs dépendances : les routes publiques voulues (tests/test_access.py) et le flux
# des notifications, qui lit et vérifie lui-même le jeton (en-tête Authorization) avant d'ouvrir le flux.
CONTROLE_DANS_LA_ROUTE = {
    ("GET", "/api/notifications/flux"),
    # Suite 6, tâche 43 : flux d'un calcul de conseil (jeton, rôle, citoyen refusé, son calcul).
    ("GET", "/api/conseil/calculs/{calcul_id}/flux"),
    # Accusés des SMS renvoyés par le téléphone (ZSMS) : pas de compte, signature HMAC contrôlée dans la route.
    ("POST", "/api/sms/etat"),
}

# Routes ouvertes à tout compte qui a un rôle (get_current_user) ou à tout compte, même sans rôle (get_own_account),
# relues une par une : le contrôle fin (son propre compte, son plan, son territoire, son module) est dans le service.
ROUTES_TOUT_COMPTE = {
    # Son propre compte et ses notifications (aussi pour un compte sans rôle).
    ("GET", "/api/auth/me"): "son profil",
    ("GET", "/api/designations/moi"): "ses désignations",
    ("GET", "/api/notifications"): "ses notifications",
    ("GET", "/api/notifications/compteur"): "ses notifications",
    ("POST", "/api/notifications/lues"): "ses notifications",
    ("POST", "/api/notifications/{notification_id}/lu"): "ses notifications (404 sinon)",
    ("PATCH", "/api/auth/me/commune"): "son profil (citoyen)",
    ("PATCH", "/api/auth/me/mot-de-passe"): "son mot de passe (ancien mot de passe exigé)",
    ("PATCH", "/api/auth/me/telephones"): "son profil",
    # Listes de référence sans donnée personnelle.
    ("GET", "/api/organismes"): "nom, sigle, module, territoire des organismes",
    ("GET", "/api/referentiel"): "modules et types de catastrophe",
    ("GET", "/api/periodes/etat"): "semestre ORSEC en cours",
    ("GET", "/api/situation"): "situation filtrée par le service selon le rôle et le territoire",
    # Outils de saisie : dictée et traduction locales, aide à la catégorie d'un signalement.
    ("GET", "/api/dictee/etat"): "état de la dictée",
    ("POST", "/api/dictee"): "dictée (taille et durée bornées)",
    ("GET", "/api/traduction/etat"): "état de la traduction",
    ("POST", "/api/traduction"): "traduction (longueur bornée)",
    ("POST", "/api/signalements/suggerer"): "suggestion de catégorie",
    ("POST", "/api/signalements/suggest"): "suggestion de catégorie (ancien nom)",
    # Signalement : auteur, ou agents et autorités du territoire (service).
    ("GET", "/api/signalements/{signalement_id}"): "auteur ou territoire (404 sinon)",
    ("GET", "/api/signalements/{signalement_id}/photo"): "mêmes droits que le signalement",
    # Analyse des photos (suite 5) : mêmes droits que la photo, sauf le citoyen ; avis et relance par le PCO du
    # module 1 ; statistiques par l'administrateur (403 sinon) ; tout est 404 quand le réglage est désactivé.
    ("GET", "/api/signalements/{signalement_id}/analyse-photo"): "lecteurs de la photo sauf le citoyen (404 sinon)",
    ("POST", "/api/signalements/{signalement_id}/analyse-photo/relancer"): "PCO du module 1 du territoire",
    ("PUT", "/api/signalements/{signalement_id}/analyse-photo/avis"): "PCO du module 1 du territoire",
    ("GET", "/api/analyses-photo/referentiel"): "listes fermées, sans donnée personnelle (pas le citoyen)",
    ("GET", "/api/analyses-photo/statistiques"): "administrateur seulement (403 sinon)",
    # Délégations (L2) : l'autorité délègue, le représentant voit les siennes.
    ("GET", "/api/delegations"): "les siennes seulement",
    ("GET", "/api/delegations/candidats"): "autorité du territoire seulement (403 sinon)",
    ("POST", "/api/delegations"): "autorité du territoire seulement",
    ("POST", "/api/delegations/{delegation_id}/revoquer"): "autorité qui a délégué",
    # Demandes internes PCO/PCF et ressources du PCF.
    ("GET", "/api/demandes-internes/a-traiter"): "celles de son poste",
    ("GET", "/api/demandes-pcf/ressources"): "directeur (PCF) seulement",
    ("GET", "/api/interventions/{intervention_id}/demandes-internes/options"): "intervenant du plan",
    ("POST", "/api/interventions/{intervention_id}/demandes-internes"): "intervenant du plan",
    ("POST", "/api/demandes-internes/{demande_id}/envoyer"): "destinataire de la demande",
    ("POST", "/api/demandes-internes/{demande_id}/refuser"): "destinataire de la demande",
    # Évacuations (OC-12 C2) : autorité, modules mobilisés et représentants (service).
    ("GET", "/api/evacuations"): "celles de son territoire et de son module",
    ("GET", "/api/evacuations/{evacuation_id}"): "même contrôle",
    ("GET", "/api/plans/evacuation-au-declenchement/options"): "autorité seulement",
    ("GET", "/api/plans/{plan_id}/anomalies-evacuation"): "acteurs du plan",
    ("GET", "/api/plans/{plan_id}/evacuations"): "acteurs du plan",
    ("GET", "/api/plans/{plan_id}/evacuations/options"): "acteurs du plan",
    ("POST", "/api/plans/{plan_id}/evacuations"): "acteurs du plan",
    # Suite 10, tâche 70 : zone proposée ; mêmes contrôles que l'acceptation de la demande et le formulaire d'évacuation.
    ("GET", "/api/zone-evacuation/demandes/{demande_id}"): "autorité de la demande",
    ("GET", "/api/zone-evacuation/plans/{plan_id}"): "acteurs du plan",
    ("GET", "/api/zone-evacuation/declenchement"): "autorité du territoire",
    ("POST", "/api/evacuations/{evacuation_id}/decider"): "autorité du plan",
    ("POST", "/api/evacuations/{evacuation_id}/refuser"): "autorité du plan",
    ("POST", "/api/evacuations/{evacuation_id}/lever"): "autorité du plan",
    ("POST", "/api/evacuations/{evacuation_id}/retirer"): "auteur de la proposition",
    ("POST", "/api/evacuations/{evacuation_id}/accuser-reception"): "module destinataire",
    ("POST", "/api/evacuations/{evacuation_id}/anomalies"): "module destinataire",
    ("POST", "/api/evacuations/anomalies/{anomalie_id}/traiter"): "autorité du plan",
    # Contrôle des évacuations par l'IA (IA3) : autorité du plan et Protection civile concernée (service).
    ("GET", "/api/anomalies-evacuation-ia"): "autorité et Protection civile de ses plans",
    ("POST", "/api/anomalies-evacuation-ia/{anomalie_id}/acquitter"): "PCF de la Protection civile ou autorité du plan",
    ("GET", "/api/plans/{plan_id}/anomalies-evacuation-ia"): "autorité et Protection civile du plan (liste vide sinon)",
    ("POST", "/api/plans/{plan_id}/anomalies-evacuation-ia/verifier"): "autorité et Protection civile du plan",
    ("POST", "/api/plans/{plan_id}/anomalies-evacuation-ia/non-faite"): "Protection civile du plan",
    # Plan « Inondations » : plans actifs visibles par le compte, démarches par les modules concernés.
    ("GET", "/api/inondation/plans"): "plans actifs visibles par le compte",
    ("GET", "/api/inondation/plans/{plan_id}"): "plan visible par le compte",
    ("POST", "/api/inondation/plans/{plan_id}/actions"): "module concerné du territoire",
    # Décisions et messages du PCF, relèvement.
    ("GET", "/api/plans/{plan_id}/decisions-pcf"): "acteurs du plan",
    ("POST", "/api/plans/{plan_id}/decisions-pcf"): "directeur (PCF) du plan",
    # Suite 9, tâche 66 : préparation des modules et demandes de la Protection civile (droits dans le service).
    ("GET", "/api/plans/{plan_id}/preparation"): "autorité, Protection civile et PCF des modules mobilisés",
    ("POST", "/api/plans/{plan_id}/preparation"): "PCF d'un module mobilisé",
    ("GET", "/api/plans/{plan_id}/demandes-pc"): "autorité, Protection civile et modules mobilisés",
    ("POST", "/api/plans/{plan_id}/demandes-pc"): "PCO ou PCF de la Protection civile du plan",
    ("POST", "/api/demandes-pc/{demande_id}/transmettre"): "PCF de la Protection civile",
    ("POST", "/api/demandes-pc/{demande_id}/refuser"): "PCF de la Protection civile",
    ("POST", "/api/demandes-pc/{demande_id}/engager"): "PCF du module demandé",
    ("POST", "/api/demandes-pc/{demande_id}/compte-rendu"): "PCF du module demandé",
    ("POST", "/api/demandes-pc/{demande_id}/annuler"): "Protection civile du plan",
    # Suite 9, tâche 67a : outils métier des modules 4, 7, 12, 2 et 8 ; situation du citoyen (droits dans le service).
    ("GET", "/api/plans/{plan_id}/outils/droits"): "lecteurs du plan",
    ("GET", "/api/plans/{plan_id}/communiques"): "autorité, Protection civile et module 4",
    ("POST", "/api/plans/{plan_id}/communiques"): "PCF ou PCO du module 4",
    ("POST", "/api/communiques/{communique_id}/valider"): "autorité du plan",
    ("POST", "/api/communiques/{communique_id}/refuser"): "autorité du plan",
    ("GET", "/api/plans/{plan_id}/axes"): "autorité, Protection civile et modules 2 et 8",
    ("POST", "/api/plans/{plan_id}/axes"): "PCF ou PCO des modules 2 et 8",
    ("POST", "/api/axes/{axe_id}/etat"): "module qui a saisi l'axe",
    ("GET", "/api/plans/{plan_id}/rotations"): "autorité, Protection civile et modules 12 et 7",
    ("POST", "/api/plans/{plan_id}/rotations"): "PCF ou PCO du module 12",
    ("POST", "/api/rotations/{rotation_id}/partir"): "PCF ou PCO du module 12",
    ("POST", "/api/rotations/{rotation_id}/arriver"): "PCF ou PCO du module 12",
    ("POST", "/api/rotations/{rotation_id}/annuler"): "PCF ou PCO du module 12",
    ("GET", "/api/plans/{plan_id}/evacuations-sites"): "autorité, Protection civile et modules 7 et 12",
    ("POST", "/api/plans/{plan_id}/hebergement/{site_id}/evacuations"): "PCF ou PCO du module 7 du site",
    ("POST", "/api/evacuations-sites/{lien_id}/retirer"): "PCF ou PCO du module 7 du site",
    ("GET", "/api/situation/outils"): "citoyen : sa commune, plans réels seulement",
    ("GET", "/api/plans/{plan_id}/reseaux"): "autorité, Protection civile, PCF et PCO des modules 6, 9 et 11",
    ("POST", "/api/plans/{plan_id}/reseaux"): "PCF ou PCO du module du réseau (électricité et gaz",
    ("POST", "/api/reseaux/{reseau_id}/etat"): "PCF ou PCO du module du réseau",
    ("GET", "/api/plans/{plan_id}/distributions"): "autorité, Protection civile, PCF et PCO des modules 5 et 9",
    ("POST", "/api/plans/{plan_id}/distributions"): "PCF ou PCO du module 5 (eau, vivres, produits non alimentaires) ou 9 (eau)",
    ("POST", "/api/distributions/{point_id}/etat"): "PCF ou PCO du module qui a ouvert le point",
    ("GET", "/api/plans/{plan_id}/sante"): "autorité, Protection civile, PCF et PCO du module 3 (des nombres seulement)",
    ("POST", "/api/plans/{plan_id}/sante/hopitaux"): "PCF ou PCO du module 3",
    ("POST", "/api/sante/hopitaux/{hopital_id}/places"): "PCF ou PCO du module 3",
    ("POST", "/api/plans/{plan_id}/sante/evacuations"): "PCF ou PCO du module 3",
    ("POST", "/api/sante/evacuations/{evacuation_id}/arriver"): "PCF ou PCO du module 3",
    ("GET", "/api/plans/{plan_id}/degats"): "autorité, Protection civile, PCF et PCO du module 13",
    ("POST", "/api/plans/{plan_id}/degats"): "PCF ou PCO du module 13",
    ("POST", "/api/degats/{degat_id}"): "PCF ou PCO du module 13",
    ("POST", "/api/plans/{plan_id}/degats/rapport"): "PCF ou PCO du module 13",
    ("GET", "/api/plans/{plan_id}/messages-pcf"): "acteurs du plan",
    ("POST", "/api/plans/{plan_id}/messages-pcf"): "acteurs du plan",
    ("GET", "/api/plans/{plan_id}/releve"): "acteurs du plan",
    ("PUT", "/api/plans/{plan_id}/releve/{mesure}"): "autorité ou module concerné",
    # Suite 13, tâche 104 : l'autorité qui conduit le plan (le service vérifie : 403/404/409).
    ("PUT", "/api/plans/{plan_id}/releve/{mesure}/module"): "autorité qui conduit le plan (403 sinon)",
    # Postes de commandement (L4).
    ("GET", "/api/postes-commandement"): "ceux de ses plans",
    ("GET", "/api/postes-commandement/accord-position"): "son propre accord",
    ("PUT", "/api/postes-commandement/accord-position"): "son propre accord",
    ("GET", "/api/plans/{plan_id}/postes"): "acteurs du plan",
    ("PUT", "/api/plans/{plan_id}/postes/fixe"): "autorité du plan (ou son représentant)",
    ("POST", "/api/plans/{plan_id}/postes/tentes"): "responsable (PCO) du plan",
    ("POST", "/api/plans/{plan_id}/postes/rejoindre"): "membre d'une équipe du plan",
    ("POST", "/api/postes-commandement/{poste_id}/deplacer"): "chef du poste",
    ("POST", "/api/postes-commandement/{poste_id}/fermer"): "chef du poste",
    ("POST", "/api/postes-commandement/{poste_id}/quitter"): "membre du poste",
    ("POST", "/api/postes-commandement/{poste_id}/rejoindre"): "membre de l'équipe",
    # Réquisitions (L4, tâche C) : autorité du plan.
    ("GET", "/api/plans/{plan_id}/requisitions"): "autorité du plan et représentant",
    ("POST", "/api/plans/{plan_id}/requisitions"): "autorité du plan et représentant",
    ("POST", "/api/requisitions/{requisition_id}/restituer"): "autorité du plan et représentant",
    # Suivi en direct (suite, tâche 13) : positions sur accord, carte et traces réservées.
    ("GET", "/api/suivi/etat"): "son propre état de partage",
    ("POST", "/api/suivi/positions"): "membre d'un poste d'un plan déclenché (409 sinon)",
    ("GET", "/api/suivi/agents-proches"): "autorité et chefs de poste du plan",
    ("GET", "/api/plans/{plan_id}/suivi"): "autorité, représentant, chefs de poste",
    ("GET", "/api/plans/{plan_id}/suivi/traces.{format_}"): "autorité du plan et représentant",
    # Suite 4, tâche 27 : ses propres données et ses demandes de droits (loi 25-11).
    ("GET", "/api/moi/donnees"): "ses données (son propre compte)",
    ("GET", "/api/moi/donnees/export"): "ses données (son propre compte)",
    ("GET", "/api/moi/demandes"): "ses demandes de droits",
    ("POST", "/api/moi/demandes"): "une demande sur son propre compte",
    # Suite 7, tâche 51 : cachet et signature scannés de l'autorité ; copies figées sur le plan.
    ("GET", "/api/cachets/moi"): "ses propres images seulement",
    ("POST", "/api/cachets/moi/{sorte}"): "P/APC, wali titulaire ou leur représentant (403 sinon)",
    ("DELETE", "/api/cachets/moi/{sorte}"): "ses propres images seulement (404 sinon)",
    ("GET", "/api/cachets/moi/{sorte}/image"): "ses propres images seulement (404 sinon)",
    ("GET", "/api/cachets/plans/{plan_id}/{acte}/{sorte}"): "mêmes droits que le plan entier, citoyen refusé",
    # Suite 6, tâches 40 à 43 : conseiller IA. Citoyen refusé pour toutes (compte_pro) ; droits du plan dans le service.
    ("GET", "/api/conseil/plans/{plan_id}/dossier"): "autorité ou module mobilisé du plan (403/404 sinon)",
    ("GET", "/api/conseil/plans/{plan_id}/anomalies"): "mêmes droits que le dossier du plan",
    ("GET", "/api/conseil/anomalies/choix"): "listes de motifs, citoyen refusé",
    ("POST", "/api/conseil/anomalies/{anomalie_id}/traiter"): "autorité ou module concerné (403/404 sinon)",
    ("POST", "/api/conseil/plans/{plan_id}/anomalies/classer"): "mêmes droits que le dossier du plan",
    ("GET", "/api/conseil/choix"): "listes de cas et d'hypothèses, citoyen refusé",
    ("POST", "/api/conseil/plans/{plan_id}/conseils"): "autorité, PCF ou PCO du plan (403/404/409 sinon)",
    ("POST", "/api/conseil/plans-orsec/{plan_orsec_id}/conseils"): "droits de rédaction du plan ORSEC (403/404/409)",
    ("POST", "/api/conseil/plans/{plan_id}/apres-exercice"): "autorité, exercice levé seulement (403/409)",
    ("GET", "/api/conseil/calculs/{calcul_id}"): "son propre calcul (404 sinon)",
    ("POST", "/api/conseil/calculs/{calcul_id}/arreter"): "son propre calcul (404 sinon)",
    ("POST", "/api/conseil/calculs/{calcul_id}/avis"): "son propre calcul (404 sinon), avis anonyme",
    ("GET", "/api/conseil/avis/statistiques"): "comptes anonymes, administrateur et autorités (403 sinon)",
    # Relecture des lots 0-1 : l'autorité du territoire de l'exercice l'interrompt (le service vérifie le droit).
    ("POST", "/api/exercices/{exercice_id}/interrompre"): "autorité du territoire de l'exercice (403 sinon)",
    # Suite 9, tâche 65 : bilan d'un exercice terminé (autorité, SG, pilote ; PCF et PCO : leur module) et notes du
    # module du PCF ou du PCO (le service vérifie : 403/404/409).
    ("GET", "/api/exercices/{exercice_id}/bilan"): "autorité, SG, pilote ; PCF et PCO pour leur module (403/404/409)",
    ("GET", "/api/exercices/notes/miennes"): "PCF et PCO d'un module seulement (403 sinon)",
    # Suite 13, tâche 102 : rapport d'un exercice terminé (autorité, SG, pilote, Protection civile, destinataire).
    ("GET", "/api/exercices/{exercice_id}/rapport"): "lecteurs du rapport d'exercice (404 sinon)",
    ("GET", "/api/exercices/{exercice_id}/rapport/pdf"): "lecteurs du rapport d'exercice (404 sinon)",
}

# Routes qu'un compte citoyen atteint (réponse autre que 401, 403 ou 404) avec un corps de requête valide.
CITOYEN_ATTEINTES = {
    ("GET", "/api/auth/me"), ("PATCH", "/api/auth/me/commune"), ("PATCH", "/api/auth/me/mot-de-passe"),
    ("PATCH", "/api/auth/me/telephones"), ("GET", "/api/designations/moi"),
    ("GET", "/api/notifications"), ("GET", "/api/notifications/compteur"), ("POST", "/api/notifications/lues"),
    ("GET", "/api/organismes"), ("GET", "/api/referentiel"), ("GET", "/api/periodes/etat"), ("GET", "/api/situation"),
    # Suite 9, tâche 67a : outils métier qui concernent le citoyen (sa commune, plans réels seulement).
    ("GET", "/api/situation/outils"),
    ("GET", "/api/dictee/etat"), ("POST", "/api/dictee"), ("GET", "/api/traduction/etat"),
    ("POST", "/api/signalements/suggerer"), ("POST", "/api/signalements/suggest"),
    ("POST", "/api/signalements"), ("GET", "/api/signalements/mes"),  # ses signalements (permission du citoyen)
    ("GET", "/api/zones-risque"), ("GET", "/api/zones-risque/territoires"), ("GET", "/api/zones-risque/{zone_id}"),
    ("GET", "/api/inondation/referentiel"), ("GET", "/api/inondation/plans"),
    ("GET", "/api/delegations"), ("GET", "/api/postes-commandement"),
    ("GET", "/api/postes-commandement/accord-position"),
    ("PUT", "/api/postes-commandement/accord-position"),
    ("GET", "/api/demandes-internes/a-traiter"), ("GET", "/api/suivi/etat"),
    ("GET", "/api/moi/donnees"), ("GET", "/api/moi/donnees/export"), ("GET", "/api/moi/demandes"),
    ("POST", "/api/moi/demandes"),  # suite 4, tâche 27 : ses données et ses demandes de droits
    ("GET", "/api/cachets/moi"),  # suite 7, tâche 51 : ses images (aucune, qualité vide pour le citoyen)
}
# Pas appelées par le balayage : l'assistant IA (hors du champ de la suite 3, couvert par les tests 401) et la
# traduction (chargerait un modèle) ; le flux des notifications est vérifié à part, comme les accusés des SMS (signés
# par le téléphone, sans jeton : tests/test_suite6_sms.py).
NON_BALAYEES = ("/api/assistant", "/api/traduction", "/api/notifications/flux", "/api/sms/etat")


# ---------------------------------------------------------------------- inventaire des routes


def _routes(routes):
    for route in routes:
        if hasattr(route, "original_router"):  # FastAPI récent : routeurs inclus
            yield from _routes(route.original_router.routes)
        else:
            yield route


def _appels(dependant, out):
    if dependant.call is not None:
        out.append(dependant.call)
    for sous in dependant.dependencies:
        _appels(sous, out)
    return out


def inventaire(app) -> dict[tuple[str, str], tuple[str, frozenset]]:
    """(méthode, chemin) -> (nature du contrôle, permissions exigées)."""
    resultat = {}
    for route in _routes(app.routes):
        if not isinstance(route, APIRoute):
            continue
        appels = _appels(route.dependant, [])
        perms: set = set()
        nature = None
        for f in appels:
            nom = getattr(f, "__qualname__", "")
            if nom.startswith(("require_permission.", "require_permission_ou_preparation.")):
                perms |= set(inspect.getclosurevars(f).nonlocals.get("perms", ()))
                nature = "permission" if nom.startswith("require_permission.") else "preparation"
        noms = {getattr(f, "__name__", "") for f in appels}
        if nature is None:
            if "acces_metrics" in noms:
                nature = "admin"
            elif "get_current_user" in noms:
                nature = "connecte"
            elif "get_own_account" in noms:
                nature = "profil"
            else:
                nature = "aucun"
        chemin = re.sub(r"\{(\w+):\w+\}", r"{\1}", route.path)  # {source:path} -> {source}, comme OpenAPI
        for methode in route.methods - {"HEAD", "OPTIONS"}:
            resultat[(methode, chemin)] = (nature, frozenset(perms))
    return resultat


def _url(chemin: str) -> str:
    return re.sub(r"\{format_\}", "csv", re.sub(r"\{(?!format_)[^}]+\}", "1", chemin))


def test_inventaire_couvre_toutes_les_routes(client):
    routes = inventaire(client.app)
    openapi = {(m.upper(), p) for p, ops in client.app.openapi()["paths"].items() for m in ops}
    assert openapi <= set(routes), openapi - set(routes)
    assert routes[("GET", "/metrics")][0] == "admin"  # hors du schéma OpenAPI, mais dans l'inventaire
    assert len(routes) >= 300


def test_routes_sans_controle_sont_les_routes_publiques_listees(client):
    sans = {cle for cle, (nature, _) in inventaire(client.app).items() if nature == "aucun"}
    assert sans == PUBLIC | CONTROLE_DANS_LA_ROUTE


def test_routes_ouvertes_a_tout_compte_sont_relues(client):
    ouvertes = {cle for cle, (nature, _) in inventaire(client.app).items() if nature in ("connecte", "profil")}
    assert ouvertes == set(ROUTES_TOUT_COMPTE), (ouvertes ^ set(ROUTES_TOUT_COMPTE))
    assert all(raison for raison in ROUTES_TOUT_COMPTE.values())


def _jetons_faux() -> dict[str, str]:
    maintenant = datetime.now(UTC)
    secret = get_settings().jwt_secret
    dans_une_heure = maintenant + timedelta(hours=1)
    return {
        "illisible": "pas-un-jeton",
        "expire": jwt.encode({"sub": "1", "iat": maintenant - timedelta(hours=9),
                              "exp": maintenant - timedelta(hours=1)}, secret, algorithm="HS256"),
        "autre secret": jwt.encode({"sub": "1", "exp": dans_une_heure}, "x" * 40, algorithm="HS256"),
        "sans signature": jwt.encode({"sub": "1", "exp": dans_une_heure}, None, algorithm="none"),
        "compte inconnu": jwt.encode({"sub": "999999", "exp": dans_une_heure}, secret, algorithm="HS256"),
        "sans sub": jwt.encode({"exp": dans_une_heure}, secret, algorithm="HS256"),
    }


def test_toute_route_protegee_refuse_un_jeton_absent_ou_faux(client):
    jetons = _jetons_faux()
    verifiees = 0
    for (methode, chemin), (nature, _) in inventaire(client.app).items():
        if (methode, chemin) in PUBLIC:
            continue
        url = _url(chemin)
        assert client.request(methode, url).status_code == 401, f"{methode} {chemin} sans jeton"
        for nom, jeton in jetons.items():
            code = client.request(methode, url, headers=auth(jeton)).status_code
            assert code == 401, f"{methode} {chemin} avec un jeton {nom} : {code}"
        verifiees += 1
    assert verifiees >= 290


# ---------------------------------------------------------------------- matrice des rôles


def _comptes(client, demo):
    """Jetons et comptes de plusieurs rôles (jeu de test)."""
    from app.modules.auth.repository import UserRepository
    from app.modules.designations.service import DesignationService

    jetons = {nom: demo(nom) for nom in ("citoyen.a", "agent1.m1.a", "resp.m1.a", "apc.a")}
    jetons[ADMIN[0]] = login(client, *ADMIN)
    with database.new_session() as session:
        comptes = {}
        for nom in jetons:
            user = UserRepository(session).get_by_email(nom if "@" in nom else f"{nom}@cadm.dz")
            comptes[nom] = (
                {p for p in _toutes_permissions() if user.has_permission(p)},
                DesignationService(session).directeur_prevu(user) is not None,
                user.role_code,
            )
    return jetons, comptes


def _toutes_permissions():
    from app.core.access.permissions import Perm

    return list(Perm)


def test_matrice_des_roles_403_sans_la_permission(client, demo):
    jetons, comptes = _comptes(client, demo)
    assert {r for _, _, r in comptes.values()} >= {RoleCode.CITOYEN, RoleCode.ADMIN, RoleCode.AGENT_MODULE}
    routes = inventaire(client.app)
    controles = 0
    for nom, jeton in jetons.items():
        perms_compte, directeur_prevu, _ = comptes[nom]
        for (methode, chemin), (nature, perms) in routes.items():
            if nature not in ("permission", "preparation") or perms & perms_compte:
                continue
            if nature == "preparation" and directeur_prevu:
                continue
            code = client.request(methode, _url(chemin), headers=auth(jeton)).status_code
            assert code == 403, f"{nom} : {methode} {chemin} répond {code} sans la permission"
            controles += 1
        # /metrics : administrateur seulement.
        attendu = 200 if comptes[nom][2] == RoleCode.ADMIN else 403
        assert client.get("/metrics", headers=auth(jeton)).status_code == attendu
    assert controles > 500


# ---------------------------------------------------------------------- balayage d'un compte citoyen


def exemple(schema: dict, defs: dict, profondeur: int = 0):
    """Valeur minimale valide pour un schéma OpenAPI (corps et paramètres obligatoires)."""
    if profondeur > 8:
        return None
    if "$ref" in schema:
        return exemple(defs[schema["$ref"].split("/")[-1]], defs, profondeur + 1)
    for cle in ("anyOf", "oneOf", "allOf"):
        if cle in schema:
            options = [s for s in schema[cle] if s.get("type") != "null"]
            return exemple(options[0], defs, profondeur + 1) if options else None
    if "enum" in schema:
        return schema["enum"][0]
    if "const" in schema:
        return schema["const"]
    if schema.get("default") is not None:
        return schema["default"]
    nature = schema.get("type")
    if nature == "object" or "properties" in schema:
        requis = schema.get("required", [])
        return {k: exemple(v, defs, profondeur + 1) for k, v in schema.get("properties", {}).items() if k in requis}
    if nature == "array":
        return [exemple(schema.get("items", {}), defs, profondeur + 1) for _ in range(schema.get("minItems", 0))]
    if nature == "integer":
        return max(1, schema.get("minimum", 1))
    if nature == "number":
        bas = schema.get("minimum", schema.get("exclusiveMinimum", 1))
        haut = schema.get("maximum", bas + 10)
        return (bas + haut) / 2
    if nature == "boolean":
        return False
    if nature == "string":
        formats = {"date": "2026-12-14", "date-time": "2026-12-14T10:00:00Z", "email": "x@test.dz"}
        if schema.get("format") in formats:
            return formats[schema["format"]]
        longueur = min(max(schema.get("minLength", 1), 12), schema.get("maxLength", 12))
        return "Essai de sécurité"[:longueur].ljust(schema.get("minLength", 0), "x")
    return None


def test_balayage_citoyen_n_atteint_que_les_routes_relues(client, demo):
    jeton = demo("citoyen.a")
    api = client.app.openapi()
    defs = api.get("components", {}).get("schemas", {})
    atteintes = set()
    for chemin, operations in api["paths"].items():
        if chemin.startswith(NON_BALAYEES):
            continue
        for methode, op in operations.items():
            methode = methode.upper()
            if (methode, chemin) in PUBLIC:
                continue
            params = {p["name"]: exemple(p.get("schema", {}), defs) for p in op.get("parameters", [])
                      if p["in"] == "query" and p.get("required")}
            contenu = op.get("requestBody", {}).get("content", {})
            options: dict = {"headers": auth(jeton), "params": params}
            if "application/json" in contenu:
                options["json"] = exemple(contenu["application/json"]["schema"], defs)
            elif contenu:
                corps = exemple(next(iter(contenu.values()))["schema"], defs) or {}
                options["data"] = {k: str(v) for k, v in corps.items()}
            code = client.request(methode, _url(chemin), **options).status_code
            assert code != 401, f"{methode} {chemin} refuse un jeton valide"
            if code not in (403, 404):
                atteintes.add((methode, chemin))
    assert atteintes <= CITOYEN_ATTEINTES, atteintes - CITOYEN_ATTEINTES
    assert ("GET", "/api/auth/me") in atteintes and ("GET", "/api/situation") in atteintes


# ---------------------------------------------------------------------- jetons et secret


def test_jeton_duree_et_secret_depuis_la_configuration(client):
    reponse = client.post("/api/auth/login", json={"email": ADMIN[0], "mot_de_passe": ADMIN[1]})
    contenu = jwt.decode(reponse.json()["access_token"], get_settings().jwt_secret, algorithms=["HS256"])
    assert contenu["exp"] - contenu["iat"] == get_settings().access_token_minutes * 60 <= 8 * 3600
    assert get_settings().jwt_secret == "secret-de-test-suffisamment-long-pour-hs256"  # lu dans l'environnement


@pytest.mark.parametrize("secret", ["change-moi-en-production", "change-moi-en-production-avec-une-valeur-longue",
                                    "remplacer-par-une-cle-openssl-rand-hex-32", "court", "a" * 31])
def test_secret_exemple_ou_court_refuse(secret):
    with pytest.raises(SecretFaibleError):
        verifier_secret_jwt(secret)


def test_secret_fort_accepte_et_derogation_de_developpement(caplog):
    verifier_secret_jwt("0123456789abcdef" * 4)
    with caplog.at_level(logging.WARNING, logger="cadm"):
        verifier_secret_jwt("court", autoriser_faible=True)
    assert "JWT_SECRET_FAIBLE_AUTORISE" in caplog.text


def test_fichiers_exemples_ne_donnent_pas_un_secret_accepte():
    valeurs = []
    for fichier, cle in ((BACKEND / ".env.example", "JWT_SECRET"), (RACINE / ".env.example", "SECRET_KEY")):
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            if ligne.startswith(f"{cle}="):
                valeurs.append(ligne.split("=", 1)[1])
    assert len(valeurs) == 2
    for valeur in valeurs:
        with pytest.raises(SecretFaibleError):
            verifier_secret_jwt(valeur)


def test_le_serveur_ne_demarre_pas_avec_un_secret_d_exemple(monkeypatch):
    engine = database.configure("sqlite:///:memory:")
    monkeypatch.setattr(get_settings(), "jwt_secret", "change-moi-en-production-avec-une-valeur-longue")
    try:
        with pytest.raises(SecretFaibleError):
            with TestClient(create_app()):
                pass
    finally:
        engine.dispose()


# ---------------------------------------------------------------------- limite des tentatives de connexion


def _connexion(client, email, mot_de_passe):
    return client.post("/api/auth/login", json={"email": email, "mot_de_passe": mot_de_passe})


def test_limite_des_echecs_par_adresse_email(client):
    for _ in range(5):
        assert _connexion(client, ADMIN[0], "mauvais").status_code == 401
    bloque = _connexion(client, ADMIN[0], ADMIN[1])  # même le bon mot de passe attend la fin de la fenêtre
    assert bloque.status_code == 429
    assert "Trop de tentatives" in bloque.json()["detail"] and bloque.json()["detail_ar"]
    assert _connexion(client, "ADMIN@test.dz", ADMIN[1]).status_code == 429  # casse ignorée
    # Une autre adresse n'est pas touchée.
    assert _connexion(client, "autre@test.dz", "mauvais").status_code == 401


def test_connexion_reussie_efface_les_echecs(client):
    for _ in range(4):
        _connexion(client, ADMIN[0], "mauvais")
    assert _connexion(client, ADMIN[0], ADMIN[1]).status_code == 200
    for _ in range(4):
        assert _connexion(client, ADMIN[0], "mauvais").status_code == 401
    assert _connexion(client, ADMIN[0], ADMIN[1]).status_code == 200


def test_limite_des_echecs_par_adresse_ip(client):
    for i in range(20):
        assert _connexion(client, f"inconnu{i}@test.dz", "mauvais").status_code == 401
    assert _connexion(client, "encore@test.dz", "mauvais").status_code == 429


def test_limite_fenetre_glissante():
    temps = [0.0]
    limite = LimiteConnexions(max_email=2, max_ip=100, fenetre_s=60, horloge=lambda: temps[0])
    limite.echec("a@x.dz", "1.1.1.1")
    limite.echec("a@x.dz", "1.1.1.1")
    with pytest.raises(TropDeTentativesError) as erreur:
        limite.verifier("a@x.dz", "1.1.1.1")
    assert erreur.value.status_code == 429 and 1 <= erreur.value.secondes <= 61
    temps[0] = 61
    limite.verifier("a@x.dz", "1.1.1.1")  # échecs sortis de la fenêtre


def test_adresse_inconnue_coute_un_calcul_de_mot_de_passe(client, monkeypatch):
    from app.modules.auth import service

    appels = []
    vrai = service.verify_password
    monkeypatch.setattr(service, "verify_password", lambda mdp, h: appels.append(h) or vrai(mdp, h))
    assert _connexion(client, "personne@test.dz", "mauvais").status_code == 401
    assert len(appels) == 1 and appels[0].startswith("$2")


# ---------------------------------------------------------------------- en-têtes, CORS, /metrics


def test_entetes_de_securite_sur_les_reponses(client):
    for reponse in (client.get("/api/health"), client.get("/api/auth/me")):
        assert reponse.headers["X-Content-Type-Options"] == "nosniff"
        assert reponse.headers["X-Frame-Options"] == "DENY"
        assert reponse.headers["Referrer-Policy"] == "no-referrer"
        assert "default-src 'none'" in reponse.headers["Content-Security-Policy"]
        assert "Strict-Transport-Security" not in reponse.headers  # HSTS=false par défaut (HTTP local)
    assert "Content-Security-Policy" not in client.get("/docs").headers  # Swagger charge ses scripts


def test_hsts_quand_l_api_est_servie_en_https(monkeypatch):
    engine = database.configure("sqlite:///:memory:")
    monkeypatch.setattr(get_settings(), "hsts", True)
    try:
        with TestClient(create_app()) as c:
            assert c.get("/api/health").headers["Strict-Transport-Security"].startswith("max-age=31536000")
    finally:
        engine.dispose()


def test_cors_seulement_pour_les_origines_listees(client):
    demande = {"Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"}
    permise = client.options("/api/health", headers={"Origin": "http://localhost:5173", **demande})
    assert permise.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-credentials" not in permise.headers  # jeton dans l'en-tête, pas de cookie
    refusee = client.options("/api/health", headers={"Origin": "https://pirate.example", **demande})
    assert "access-control-allow-origin" not in refusee.headers
    simple = client.get("/api/health", headers={"Origin": "https://pirate.example"})
    assert "access-control-allow-origin" not in simple.headers


def test_metrics_reservees(client, demo, monkeypatch):
    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers=auth(demo("citoyen.a"))).status_code == 403
    assert client.get("/metrics", headers=auth(login(client, *ADMIN))).status_code == 200
    monkeypatch.setattr(get_settings(), "metrics_token", "jeton-collecteur-de-test-0123456789")
    assert client.get("/metrics", headers=auth("jeton-collecteur-de-test-0123456789")).status_code == 200
    assert client.get("/metrics", headers=auth("jeton-collecteur-faux")).status_code == 401


# ---------------------------------------------------------------------- envois de fichiers, chemins, SQL


def test_photo_renommee_refusee_par_sa_signature(client):
    jeton = register(client, "photo.securite@test.dz")
    faux = create_signalement(client, jeton, latitude="36.6797", longitude="4.8522", source_position="gps",
                              files={"photo": ("p.png", b"<html>pas une image</html>", "image/png")})
    assert faux.status_code == 422 and "ne correspond pas" in faux.json()["detail"]
    assert faux.json()["detail_ar"]


def test_signatures_des_photos():
    from app.modules.signalements.storage import signature_concorde

    assert signature_concorde(".png", PNG[:12])
    assert signature_concorde(".jpg", b"\xff\xd8\xff\xe0" + b"\x00" * 8)
    assert signature_concorde(".webp", b"RIFF\x10\x00\x00\x00WEBP")
    assert not signature_concorde(".webp", b"RIFF\x10\x00\x00\x00AVI ")
    assert not signature_concorde(".jpg", PNG[:12])


def test_stockages_refusent_les_chemins_hors_du_dossier(tmp_path):
    from app.modules.redaction.scans import ScanStorage
    from app.modules.signalements.storage import PhotoStorage

    (tmp_path / "secret.txt").write_text("x")
    photos = PhotoStorage(tmp_path / "photos", 1)
    (tmp_path / "photos").mkdir()
    scans = ScanStorage(tmp_path, 1)
    for nom in ("../secret.txt", "/etc/passwd", "..\\secret.txt", "sous/../../secret.txt"):
        assert photos.path(nom) is None and scans.path(nom) is None


def test_pas_de_sql_compose_avec_une_valeur_de_requete():
    """Les seuls SQL écrits à la main avec une f-string composent des noms fixes (colonnes ajoutées, base de la
    configuration) ; toute autre valeur passe par des paramètres liés (SQLAlchemy)."""
    autorises = {("app/core/database.py", "CREATE DATABASE"), ("app/core/database.py", "ALTER TABLE")}
    trouves = set()
    for fichier in (BACKEND / "app").rglob("*.py"):
        relatif = fichier.relative_to(BACKEND).as_posix()
        for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8-sig"))):
            if (isinstance(noeud, ast.Call) and getattr(noeud.func, "id", getattr(noeud.func, "attr", "")) == "text"
                    and noeud.args and isinstance(noeud.args[0], ast.JoinedStr)):
                debut = "".join(v.value for v in noeud.args[0].values if isinstance(v, ast.Constant))
                trouves.add((relatif, " ".join(debut.split()[:2])))
    assert trouves == autorises


# ---------------------------------------------------------------------- journaux


def test_journal_d_acces_masque_gps_et_recherche():
    assert securite_http.masquer_chemin("/api/suivi/agents-proches?plan_id=3&latitude=36.75&longitude=5.06") == (
        "/api/suivi/agents-proches?plan_id=3&latitude=***&longitude=***")
    assert securite_http.masquer_chemin("/api/utilisateurs?q=Benali&limit=5") == "/api/utilisateurs?q=***&limit=5"
    assert securite_http.masquer_chemin("/api/health") == "/api/health"
    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                               ("1.2.3.4:5", "GET", "/api/x?lat=36.1&lon=4.2", "1.1", 200), None)
    assert securite_http.FiltreJournalAcces().filter(record)
    assert "36.1" not in record.getMessage() and "lat=***" in record.getMessage()


def test_filtre_installe_sur_le_journal_d_uvicorn(client):
    assert any(isinstance(f, securite_http.FiltreJournalAcces) for f in logging.getLogger("uvicorn.access").filters)


ATTRIBUTS_PERSONNELS = {"email", "telephone", "telephone_fixe", "telephones", "nom_complet", "latitude", "longitude",
                        "lat", "lng", "mot_de_passe", "mot_de_passe_hash"}


def test_pas_de_donnee_personnelle_dans_les_appels_au_journal():
    """Aucun appel log.info/warning/… du serveur ne reçoit un attribut personnel (e-mail, téléphone, nom, GPS)."""
    fautes = []
    for fichier in (BACKEND / "app").rglob("*.py"):
        for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8-sig"))):
            if not (isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Attribute)
                    and noeud.func.attr in {"debug", "info", "warning", "error", "exception", "critical"}
                    and getattr(noeud.func.value, "id", "") in {"log", "logger", "logging", "journal"}):
                continue
            for arg in ast.walk(ast.Tuple(elts=list(noeud.args), ctx=ast.Load())):
                if isinstance(arg, ast.Attribute) and arg.attr in ATTRIBUTS_PERSONNELS:
                    fautes.append(f"{fichier.relative_to(BACKEND)}:{noeud.lineno}")
    assert fautes == []


def test_migration_oc04_journalise_sans_adresse_email(db, caplog):
    from app.core.security import hash_password
    from app.migrations import migrer
    from app.modules.auth.models import Role, User

    if db.get(Role, "agriculteur") is None:
        db.add(Role(code="agriculteur", libelle="agriculteur", groupe="", description=""))
    db.add(User(nom_complet="Agri", email="agri.secret@old.dz", mot_de_passe_hash=hash_password("Ancien123!"),
                role_code="agriculteur", actif=True))
    db.commit()
    with caplog.at_level(logging.WARNING):
        rapport = migrer(db)
    assert any(r["email"] == "agri.secret@old.dz" for r in rapport)  # le rapport rendu à l'admin la garde
    assert "Migration OC-04" in caplog.text and "agri.secret@old.dz" not in caplog.text


# ---------------------------------------------------------------------- dépendances


def test_react_router_hors_des_versions_vulnerables():
    """npm audit (14/12/2026) : react-router 8.0.0 à 8.5.0 (GHSA-2rq8-3rm6-2w8f, GHSA-qhgm-jj2j-75wj) ; corrigé par
    `npm audit fix` dans package-lock.json."""
    import json

    verrou = json.loads((RACINE / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    version = tuple(int(x) for x in verrou["packages"]["node_modules/react-router"]["version"].split(".")[:3])
    assert version > (8, 5, 0)
