"""Toutes les routes de l'API sont protégées côté serveur, sauf les routes publiques."""

import re

PUBLIC = {
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/login"),
    ("GET", "/api/health"),
    ("GET", "/api/situation/publique"),  # plans déclenchés et territoires en alerte : information de la population
    ("GET", "/api/territoires"),  # liste des communes, pour choisir la sienne à l'inscription
    ("GET", "/api/inondation/public"),  # sites d'hébergement, secours et voies inondées : information de la population
    # OC-12 C4 (D30) : carte publique des zones interdites (sans compte, sans donnée personnelle)
    ("GET", "/api/public/zones-interdites"),
    ("GET", "/api/public/risques-commune/{commune_id}"),  # L5 : risques de ma commune (citoyen, sans compte)
    ("GET", "/api/public/evacuations"),  # BV-03 : évacuations en cours, lieu et consignes seulement (sans compte)
    ("GET", "/api/public/consignes"),  # Suite 11, tâche 85 : consignes par type de risque (sans compte)
    # Suite 4, tâche 27 (loi 25-11) : notice « Confidentialité » (responsable, contact, durées) et motifs.
    ("GET", "/api/confidentialite"),
    ("GET", "/api/confidentialite/referentiel"),
}


def test_every_non_public_route_requires_authentication(client):
    # Le schéma OpenAPI liste toutes les routes déclarées, quelle que soit la version de FastAPI.
    paths = client.app.openapi()["paths"]
    checked = 0
    for route, operations in paths.items():
        url = re.sub(r"\{[^}]+\}", "1", route)
        for method in operations:
            method = method.upper()
            if (method, route) in PUBLIC:
                continue
            res = client.request(method, url)
            assert res.status_code == 401, f"{method} {route} répond {res.status_code} sans jeton"
            checked += 1
    assert checked >= 40


def test_out_of_scope_routes_are_no_longer_exposed(client):
    """OC-04 : missions, alertes, renforts et incidents sont retirés (les moyens matériels sont rebranchés)."""
    paths = client.app.openapi()["paths"]
    for prefix in ("/api/missions", "/api/alertes", "/api/renforts", "/api/incidents"):
        assert not any(p == prefix or p.startswith(prefix + "/") for p in paths), prefix
