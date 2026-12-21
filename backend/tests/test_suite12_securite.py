"""Suite 12, tâche 97 : audit de sécurité (XSS signalé par l'enseignant), corrections et leurs tests.

- aucun texte avec une balise HTML ou une adresse « javascript: » n'est accepté par l'API (JSON et formulaires) ;
- les mots de passe ne sont jamais contrôlés (n'importe quel caractère) ;
- fichiers CSV sans formule (injection de formule dans Excel) ;
- site servi par « vite preview » et par nginx : CSP, refus d'encadrement, adresse du visiteur transmise ;
- mots de passe de démonstration jamais compilés hors mode démo.
"""

from pathlib import Path

import pytest

from app.core.csv_sur import cellule
from app.core.securite_http import contient_balise
from tests.conftest import auth, create_signalement, register

RACINE = Path(__file__).resolve().parents[2]

ATTAQUES = [
    "<script>alert(1)</script>",
    "<img src=x onerror=alert(1)>",
    "Bonjour <svg/onload=alert(1)>",
    "< script>alert(1)</ script>",
    "<  img src=x onerror=alert(1)>",
    "< /script>",
    "</textarea><b>gras</b>",
    "<!-- commentaire -->",
    "javascript:alert(1)",
    "JavaScript : alert(1)",
    "data:text/html,<p>x</p>",
    "vbscript:msgbox(1)",
]
TEXTES_NORMAUX = [
    "L'eau monte dans la rue principale.",
    "Distance < 5 km du pont, niveau <3 m",
    "Route coupée -> déviation par Amizour",
    "ارتفاع المياه في الشارع الرئيسي",
    "Prix : 5 < 10 et 10 > 5",
    "Niveau de l'eau < seuil d'alerte",
    "منسوب المياه < عتبة الإنذار",
    "Article 3, alinéa 2 : le wali décide.",
]


@pytest.mark.parametrize("texte", ATTAQUES)
def test_markup_is_detected(texte):
    assert contient_balise(texte)
    assert contient_balise({"a": [{"b": texte}]})


@pytest.mark.parametrize("texte", TEXTES_NORMAUX)
def test_normal_french_and_arabic_text_passes(texte):
    assert not contient_balise(texte)


def test_password_fields_are_never_checked():
    assert not contient_balise({"email": "a@b.dz", "mot_de_passe": "<script>P4ss"})
    assert not contient_balise({"actuel": "<a", "nouveau": "</b>javascript:"})
    assert contient_balise({"email": "<b>a@b.dz", "mot_de_passe": "x"})


def test_signalement_with_html_is_refused_in_french_and_arabic(client):
    token = register(client, "xss@test.dz")
    res = create_signalement(client, token, description="<img src=x onerror=alert(document.cookie)> au secours")
    assert res.status_code == 422
    assert "balise HTML" in res.json()["detail"] and res.json()["detail_ar"]
    assert client.get("/api/signalements/mes", headers=auth(token)).json() == []
    # Un texte normal (avec « < 5 km ») passe toujours.
    ok = create_signalement(client, token, description="L'eau monte à < 5 km du pont, rue principale.")
    assert ok.status_code == 201, ok.text


def test_json_body_with_html_is_refused(client):
    res = client.post("/api/auth/register", json={
        "nom_complet": "<script>alert(1)</script>", "email": "x@test.dz", "mot_de_passe": "MotDePasse1",
        "role": "citoyen", "notice_lue": True, "majeur_ou_accord": True,
    })
    assert res.status_code == 422 and res.json()["detail_ar"]
    assert res.headers["X-Content-Type-Options"] == "nosniff"  # les en-têtes de sécurité restent posés


def test_login_with_odd_password_is_not_blocked_by_the_filter(client):
    register(client, "mdp@test.dz", password="Mot<script>1")
    res = client.post("/api/auth/login", json={"email": "mdp@test.dz", "mot_de_passe": "Mot<script>1"})
    assert res.status_code == 200, res.text


def test_csv_cells_never_start_a_formula():
    assert cellule("=HYPERLINK(\"http://x\",\"clic\")") == "'=HYPERLINK(\"http://x\",\"clic\")"
    assert cellule("+213550") == "'+213550"
    assert cellule("@SUM(A1)") == "'@SUM(A1)"
    assert cellule("Haddad") == "Haddad" and cellule(3) == 3 and cellule("0550112233") == "0550112233"


def test_site_headers_and_forwarded_address_in_vite_config():
    vite = (RACINE / "frontend" / "vite.config.ts").read_text(encoding="utf-8")
    assert "xfwd: true" in vite
    assert "headers: ENTETES_SITE" in vite
    for directive in ("default-src 'self'", "script-src 'self'", "object-src 'none'", "frame-ancestors 'none'"):
        assert directive in vite
    assert "'unsafe-eval'" not in vite and "script-src 'self' 'unsafe-inline'" not in vite


@pytest.mark.parametrize("conf", ["frontend/nginx.production.conf", "deploiement/nginx-cadm.conf",
                                  "deploiement/nginx-cadm-https.conf"])
def test_nginx_pages_have_csp_and_frame_refusal(conf):
    texte = (RACINE / conf).read_text(encoding="utf-8")
    assert "Content-Security-Policy \"default-src 'self'; script-src 'self';" in texte
    assert 'X-Frame-Options "DENY"' in texte


def test_demo_passwords_are_read_only_in_demo_mode():
    texte = (RACINE / "frontend/src/presentation/pages/auth/DemoAccounts.tsx").read_text(encoding="utf-8")
    assert 'MODE_DEMO ? (import.meta.env.VITE_DEMO_PASSWORD ?? "") : ""' in texte
    assert 'MODE_DEMO ? (import.meta.env.VITE_ADMIN_PASSWORD ?? "") : ""' in texte
