"""Suite 2, tâche 15 : tout le reste en arabe.

Serveur : chaque message (erreurs, notifications, motifs de rejet, raisons de levée, détails des contrôles CC) garde son
texte français (clients et messages déjà en base) et reçoit sa version arabe (`detail_ar`, `message_ar`,
`levee_raison_ar`, `details_ar`), calculée à la lecture : aucune colonne ajoutée, les anciennes notifications sont
traduites aussi.

Écrans : menu pro, alertes du module, administration, comptes, comptes de démonstration, contacts et textes « À quoi
sert cet écran ? » en français et en arabe (contrôles sur les fichiers du front)."""

import re
from pathlib import Path

from app.core.messages_ar import MESSAGES_AR
from app.core.traduction import traduire_ar
from app.modules.notifications.models import Notification
from app.modules.redaction import controles as cc
from tests.conftest import EVAC_DECL, auth
from tests.extraction_messages import textes_serveur

FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"
I18N = FRONT / "application" / "i18n"
ARABE = re.compile(r"[؀-ۿ]")
TROU = re.compile(r"\{(\w+)\}")


def _lire(chemin: Path) -> str:
    return chemin.read_text(encoding="utf-8-sig")


# ------------------------------------------------------------------ messages du serveur


def test_chaque_message_du_serveur_a_sa_version_arabe_avec_les_memes_trous():
    """Tous les textes que le serveur peut renvoyer (exceptions, notifications, HTTPException) sont dans le
    dictionnaire arabe, avec les mêmes valeurs à insérer ; seuls les gabarits sans aucune lettre en sont dispensés."""
    manquants, trous = [], []
    for texte in textes_serveur():
        if not re.search(r"[A-Za-zÀ-ÿ]", TROU.sub("", texte)):
            continue
        ar = MESSAGES_AR.get(texte)
        if ar is None:
            manquants.append(texte)
        elif sorted(TROU.findall(texte)) != sorted(TROU.findall(ar)):
            trous.append(texte)
        elif not ARABE.search(ar):
            trous.append(texte)
    assert manquants == [] and trous == []
    assert len(MESSAGES_AR) > 900


def test_traduction_exacte_par_gabarit_et_prefixe_exercice():
    assert traduire_ar("Plan introuvable.") == "المخطط غير موجود."
    # Exercice : le préfixe français devient le préfixe arabe.
    assert traduire_ar("[EXERCICE] Plan introuvable.") == "[تمرين] المخطط غير موجود."
    # Gabarit : la valeur insérée (codes des contrôles) est gardée telle quelle.
    assert traduire_ar("Contrôles non satisfaits : CC-01, CC-03.") == "ضوابط غير مستوفاة: CC-01, CC-03."
    # Texte inconnu : pas de traduction inventée.
    assert traduire_ar("Phrase qui n'existe nulle part.") is None


def test_erreurs_404_403_422_ont_leur_version_arabe(client, demo):
    apc = demo("apc.elkseur")
    introuvable = client.get("/api/plans/999999", headers=auth(apc))
    assert introuvable.status_code == 404
    assert introuvable.json() == {"detail": "Plan introuvable.", "detail_ar": "المخطط غير موجود."}

    interdit = client.post("/api/plans", headers=auth(demo("citoyen.elkseur")),
                           json={"type_code": "C4", "motif": "Essai d'un citoyen.", "evacuation": EVAC_DECL})
    assert interdit.status_code == 403
    corps = interdit.json()
    assert corps["detail"] and ARABE.search(corps["detail_ar"])

    # Validation (corps incomplet) : le champ est nommé, le message a sa version arabe.
    invalide = client.post("/api/auth/login", json={"email": "x@cadm.dz"})
    assert invalide.status_code == 422
    corps = invalide.json()
    assert "mot_de_passe" in corps["detail"] and "mot_de_passe" in corps["detail_ar"] and ARABE.search(corps["detail_ar"])


def test_notification_deja_en_base_est_traduite_a_la_lecture(client, demo, db):
    """Une notification enregistrée avant la tâche (texte français seul) reçoit sa version arabe à la lecture ;
    la colonne `message` n'est pas modifiée."""
    from app.modules.auth.repository import UserRepository

    apc = demo("apc.elkseur")
    compte = UserRepository(db).get_by_email("apc.elkseur@cadm.dz")
    db.add(Notification(destinataire_id=compte.id, evenement="PLAN_DECLENCHE", message="[EXERCICE] Plan introuvable."))
    db.add(Notification(destinataire_id=compte.id, evenement="PLAN_DECLENCHE", message="Texte libre d'une ancienne version."))
    db.commit()
    lignes = {n["message"]: n for n in client.get("/api/notifications", headers=auth(apc)).json()}
    assert lignes["[EXERCICE] Plan introuvable."]["message_ar"] == "[تمرين] المخطط غير موجود."
    # Texte inconnu : pas de version arabe (l'écran garde le français) plutôt qu'une traduction inventée.
    assert lignes["Texte libre d'une ancienne version."]["message_ar"] is None


# ------------------------------------------------------------------ levée et contrôles CC


def test_raison_de_la_levee_en_arabe_dans_la_console_et_dans_le_refus(client, demo):
    apc = demo("apc.elkseur")
    pid = client.post("/api/plans", headers=auth(apc),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux sur le Djebel Arbalou."}).json()["id"]
    vue = client.get(f"/api/plans/{pid}", headers=auth(apc)).json()
    assert vue["levee_possible"] is False
    assert "relèvement" in vue["levee_raison"] and "التعافي" in vue["levee_raison_ar"]

    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    vue = client.get(f"/api/plans/{pid}", headers=auth(apc)).json()
    assert all("module_nom_arabe" in c for c in vue["comptes_rendus"])
    assert any(ARABE.search(c["module_nom_arabe"]) for c in vue["comptes_rendus"])
    refus = client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."})
    assert refus.status_code == 409
    corps = refus.json()
    assert "compte(s) rendu(s)" in corps["detail"]
    assert corps["detail_ar"].startswith("الرفع غير ممكن:") and "المقياس 4" in corps["detail_ar"]
    assert "مرحلة الاستعجال" in corps["detail_ar"] and "مرحلة التعافي" in corps["detail_ar"]


def test_details_des_controles_cc_en_arabe(client, demo):
    sg = demo("sg.elkseur")
    plan = next(p for p in client.get("/api/plans-orsec", headers=auth(sg)).json() if p["etat"] == "en_redaction")
    controles = client.get(f"/api/plans-orsec/{plan['id']}/controles", headers=auth(sg)).json()
    for c in controles:
        assert len(c["details_ar"]) == len(c["details"])
    cc01 = next(c for c in controles if c["code"] == "CC-01")
    assert cc01["ok"] is False and all(ARABE.search(d) for d in cc01["details_ar"])


def test_detail_ar_des_formes_connues_et_inconnues():
    assert cc.detail_ar("M3 — suppléant 2 Ali Ben : un seul numéro") == "المقياس 3 — المستخلف 2 Ali Ben: رقم واحد فقط"
    assert cc.detail_ar("M2 — responsable sans nom : pas un compte actif de la plateforme") == (
        "المقياس 2 — المسؤول بدون اسم: ليس حسابًا نشطًا في المنصة")
    assert cc.detail_ar("M5 : 1 suppléant(s) sur 2") == "المقياس 5: 1 مستخلف من أصل 2"
    assert cc.detail_ar("Module 9 : aucune fiche") == "المقياس 9: لا توجد أي بطاقة"
    assert cc.detail_ar("M7 — agent Said Amrani") == "المقياس 7 — العون Said Amrani"
    assert cc.detail_ar("0555123456 : Ali et Said") == "0555123456: Ali وSaid"
    # Forme inconnue : rendue telle quelle (jamais de texte inventé).
    assert cc.detail_ar("Autre chose.") == "Autre chose."


def test_fiche_incomplete_refusee_avec_sa_liste_en_arabe(client, demo):
    sg = demo("sg.bejaia")
    plan = client.post("/api/plans-orsec", headers=auth(sg), json={"echeance": None})
    assert plan.status_code in (200, 201), plan.text
    pcf = demo("pcf.m2.bejaia")
    fiche = next(f for f in client.get("/api/fiches/mon-module", headers=auth(pcf)).json() if f["plan_id"] == plan.json()["id"])
    refus = client.post(f"/api/fiches/{fiche['id']}/remettre", headers=auth(pcf))
    assert refus.status_code == 422
    corps = refus.json()
    assert corps["detail"].startswith("Fiche incomplète, impossible de la remettre : ")
    assert corps["detail_ar"].startswith("البطاقة ناقصة، يستحيل تسليمها: ") and "المقياس 2" in corps["detail_ar"]


# ------------------------------------------------------------------ écrans (fichiers du front)


def _code(chemin: Path) -> str:
    """Le fichier sans ses commentaires : seuls les textes affichés comptent."""
    texte = re.sub(r"/\*.*?\*/", "", _lire(chemin), flags=re.S)
    texte = re.sub(r"\{/\*.*?\*/\}", "", texte, flags=re.S)
    return re.sub(r"^\s*//.*$", "", texte, flags=re.M)


def _cles(nom: str, texte: str) -> dict[str, str]:
    bloc = re.search(rf"export const {nom}: Record<string, string> = \{{(.*?)\n\}};", texte, re.S)
    assert bloc, nom
    return dict(re.findall(r'^\s*("(?:[^"\\]|\\.)*")\s*:\s*("(?:[^"\\]|\\.)*"),?$', bloc.group(1), re.M))


def test_dictionnaires_de_la_tache_15_complets_et_branches():
    texte = _lire(I18N / "suite2Arabe.ts")
    fr, ar = _cles("S2A_FR", texte), _cles("S2A_AR", texte)
    assert fr.keys() == ar.keys() and len(fr) > 250
    for cle in fr:
        assert sorted(TROU.findall(fr[cle])) == sorted(TROU.findall(ar[cle])), cle
        # Arabe, ou seulement des sigles et des valeurs insérées (ex. « PCF: {nom} »).
        assert ARABE.search(ar[cle]) or not re.search(r"[a-zà-ÿ]{2,}", TROU.sub("", ar[cle])), cle
    index = _lire(I18N / "index.ts")
    assert "...S2A_FR" in index and "...S2A_AR" in index
    contenu = _lire(I18N / "contenu.ts")
    assert "S2_MENU_AR[text]" in contenu


def test_menu_pro_entierement_en_arabe():
    """Chaque libellé, libellé court et description du menu pro a sa traduction arabe (dictionnaires de contenu, dont
    celui du menu de la suite 2) : `tc` la trouve à l'affichage."""
    noms = ("CONTENT_AR", "MENU_AR", "ECH_MENU_AR", "DES_MENU_AR", "COM_MENU_AR", "SUIVI_MENU_AR", "PSUP_MENU_AR",
            "S2_MENU_AR")
    cles: set[str] = set()
    for fichier in I18N.glob("*.ts"):
        texte = _lire(fichier)
        for nom in noms:
            bloc = re.search(rf"export const {nom}\b[^=]*=\s*\{{(.*?)\n\}};", texte, re.S)
            if bloc:
                cles |= {k.replace('\\"', '"') for k in re.findall(r'^\s*"((?:[^"\\]|\\.)*)"\s*:', bloc.group(1), re.M)}
                cles |= {k.replace("\\'", "'") for k in re.findall(r"^\s*'((?:[^'\\]|\\.)*)'\s*:", bloc.group(1), re.M)}
                cles |= set(re.findall(r"^\s*([A-Za-zÀ-ÿ_][\wÀ-ÿ]*)\s*:", bloc.group(1), re.M))
    menu = _lire(FRONT / "presentation" / "pro" / "menu.ts")
    textes = set(re.findall(r'\b(?:label|description|court)\s*:\s*"((?:[^"\\]|\\.)*)"', menu))
    assert len(textes) > 100
    assert sorted(t for t in textes if t and t not in cles) == []


def test_ecrans_de_la_tache_15_sans_texte_francais_en_dur():
    pages = FRONT / "presentation"
    comptes = _code(pages / "pro" / "pages" / "AccountsPage.tsx")
    for texte in ("Créer un compte", "Tous les rôles", "Aucun compte ne correspond", "Nouveau mot de passe",
                  "Téléphone 2 (urgence)", "Le ministre est rattaché", "(vous)", "Page {safePage}"):
        assert texte not in comptes, texte
    assert 't("s2a.role.' in comptes or "s2a.role.${code}" in comptes
    demo = _code(pages / "pages" / "auth" / "DemoAccounts.tsx")
    assert "Secrétaire général —" not in demo and "Commandement et autorités" not in demo
    assert "El Kseur" in demo and "Béjaïa" in demo  # noms de communes gardés tels quels
    admin = _code(pages / "pro" / "pages" / "AdminPages.tsx")
    for texte in ("Ajouter une commune", "Retour à la liste", "Données de test"):
        assert f">{texte}<" not in admin and f'"{texte}"' not in admin, texte
    alertes = _lire(pages / "pro" / "pages" / "AlertesModulePage.tsx")
    assert alertes.count('t("s2a.al.') > 20
    # Contacts : textes passés par la traduction de contenu ; les numéros d'urgence ne sont pas traduits.
    contacts = _lire(pages / "pages" / "citizen" / "ContactsPage.tsx")
    assert "tc(group.title)" in contacts and "tc(c.role)" in contacts and '{ tel: "14", display: "14" }' in contacts


def test_les_erreurs_du_serveur_s_affichent_dans_la_langue_de_l_ecran():
    http = _lire(FRONT / "data" / "http.ts")
    assert "detail_ar" in http and "ecranEnArabe" in http
    orsec = _lire(FRONT / "domain" / "orsec.ts")
    assert "message_ar" in orsec and "levee_raison_ar" in orsec
    redaction = _lire(FRONT / "presentation" / "pro" / "pages" / "RedactionPage.tsx")
    assert "details_ar" in redaction
