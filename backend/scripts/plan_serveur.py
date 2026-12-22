"""Suite 8, tâche 57 : plan ORSEC du semestre en cours (S2 2026) de la commune d'El Kseur et de la wilaya de Béjaïa,
porté jusqu'à « en vigueur » par les services de l'application, comme dans la vraie vie.

À lancer après scripts/donnees_serveur.py, sur la même base (DATABASE_URL) :

    python scripts/plan_serveur.py

Pour chaque territoire, dans cet ordre :
1. le secrétaire général ouvre la rédaction ; chaque directeur (PCF) remplit sa fiche (lui-même responsable, ses deux
   suppléants, ses cinq agents, ses moyens, les missions du canevas rangées par phase) et la remet ; le SG la valide,
   écrit la synthèse des risques (« SPÉCIMEN ») et déclare « aucune catastrophe connue » si l'historique est vide ;
2. commission : convocation par le SG, accusé de lecture des 13 directeurs, 13 présents, remarques, PV rédigé par le
   secrétariat (Protection civile, module 1) puis relu et clos par le SG ;
3. soumission par le SG ;
4. chaque signataire dépose son cachet et sa signature (Mon profil) AVANT son acte : président de l'APC, wali, chef de la
   Protection civile (secrétariat) ;
5. commune : approbation du P/APC (arrêté), visa du wali, puis signature et cachet du secrétariat EN DERNIER ; wilaya :
   approbation du wali, puis le secrétariat ;
6. le plan est en vigueur, l'équipe du semestre est figée.

Cachets, signatures et scans : uniquement des images FICTIVES produites ici, barrées du mot « SPÉCIMEN », sans nom réel,
sans armoiries, sans imiter un vrai document. Numéros d'arrêté et de délibération : « SPÉCIMEN … ».
"""

from __future__ import annotations

import argparse
import io
import math
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
if str(DOSSIER) not in sys.path:
    sys.path.insert(0, str(DOSSIER))

import donnees_serveur as ds  # noqa: E402

MOT = "SPÉCIMEN"
ALGERIE = timezone(timedelta(hours=1))
ARRETE = "SPÉCIMEN 01/2026"
DELIBERATION = "SPÉCIMEN 01/2026"
TEXTE_PV = ("Procès-verbal d'essai (jeu de données du serveur, document fictif) : la commission a examiné le projet de "
            "plan ORSEC ; les treize modules étaient présents ; les remarques sont jointes ; aucune réserve.")
SYNTHESE = ("SPÉCIMEN : synthèse d'essai (jeu de données du serveur, document fictif). La vraie synthèse de l'analyse des "
            "risques est écrite ou jointe par le secrétaire général.")
REMARQUES = {
    2: "Remarque d'essai (donnée fictive) : numéros des suppléants vérifiés avec le module.",
    3: "Remarque d'essai (donnée fictive) : liste des agents à revoir au prochain semestre.",
}

# Unités : secrétaire général, autorité qui approuve, secrétariat (Protection civile, module 1), lieu de la commission.
UNITES = {
    "elkseur": {"sg": "sg.elkseur@cadm.dz", "autorite": "apc.elkseur@cadm.dz", "niveau": "commune",
                "lieu": "Siège de l'APC d'El Kseur (réunion d'essai)"},
    "wilaya": {"sg": "sg.wilaya@cadm.dz", "autorite": "wali@cadm.dz", "niveau": "wilaya",
               "lieu": "Siège de la wilaya de Béjaïa (réunion d'essai)"},
}
WALI = "wali@cadm.dz"


# ---------------------------------------------------------------------- images fictives


def _police(taille: int):
    from PIL import ImageFont

    return ImageFont.load_default(size=taille)


def barrer(image, mot: str = MOT) -> dict:
    """Barre l'image du mot SPÉCIMEN, en rouge, en travers de toute la largeur. Renvoie la boîte du mot (pour le test).

    La police intégrée de Pillow n'a pas toujours le « É » : le mot est écrit sans accent et l'accent aigu est tracé
    au-dessus du E, ce qui donne le même rendu sur tout serveur, sans dépendre d'une police installée."""
    from PIL import Image, ImageDraw

    largeur, hauteur = image.size
    calque = Image.new("RGBA", image.size, (0, 0, 0, 0))
    dessin = ImageDraw.Draw(calque)
    sans_accent = mot.replace("É", "E")
    taille = max(12, largeur // 6)
    police = _police(taille)
    boite = dessin.textbbox((0, 0), sans_accent, font=police)
    while boite[2] - boite[0] < largeur * 0.8 and taille < largeur:
        taille += 4
        police = _police(taille)
        boite = dessin.textbbox((0, 0), sans_accent, font=police)
    x = (largeur - (boite[2] - boite[0])) // 2 - boite[0]
    y = (hauteur - (boite[3] - boite[1])) // 2 - boite[1]
    rouge, blanc = (200, 0, 0, 255), (255, 255, 255, 255)
    dessin.rectangle((0, hauteur // 2 - 3, largeur, hauteur // 2 + 3), fill=(200, 0, 0, 230))
    dessin.text((x, y), sans_accent, font=police, fill=rouge, stroke_width=2, stroke_fill=blanc)
    rang = mot.find("É")
    if rang >= 0:
        debut = dessin.textbbox((x, y), sans_accent[:rang], font=police)[2]
        fin = dessin.textbbox((x, y), sans_accent[:rang + 1], font=police)[2]
        haut = dessin.textbbox((x, y), sans_accent, font=police)[1]
        epaisseur = max(3, taille // 12)
        milieu = (debut + fin) / 2
        dessin.line((milieu - taille * 0.08, haut - epaisseur, milieu + taille * 0.12, haut - taille * 0.22),
                    fill=rouge, width=epaisseur)
    image.alpha_composite(calque)
    return {"mot": mot, "largeur_mot": boite[2] - boite[0], "largeur": largeur}


def cachet_specimen(legende: str) -> tuple[bytes, dict]:
    """Cachet rond fictif : deux cercles, une légende générique (aucun nom, aucune armoirie), barré de SPÉCIMEN."""
    from PIL import Image, ImageDraw

    cote = 400
    image = Image.new("RGBA", (cote, cote), (0, 0, 0, 0))
    dessin = ImageDraw.Draw(image)
    bleu = (30, 60, 160, 255)
    dessin.ellipse((10, 10, cote - 10, cote - 10), outline=bleu, width=8)
    dessin.ellipse((60, 60, cote - 60, cote - 60), outline=bleu, width=4)
    police = _police(26)
    # Texte sans accent : la police intégrée de Pillow n'a pas toujours les lettres accentuées.
    for i, ligne in enumerate(("CACHET FICTIF", legende, "JEU D'ESSAI")):
        boite = dessin.textbbox((0, 0), ligne, font=police)
        dessin.text(((cote - (boite[2] - boite[0])) / 2, (95, 262, 300)[i]), ligne, font=police, fill=bleu)
    info = barrer(image)
    sortie = io.BytesIO()
    image.save(sortie, "PNG")
    return sortie.getvalue(), info


def signature_specimen(graine: int) -> tuple[bytes, dict]:
    """Signature fictive : un trait ondulé tiré d'une graine, sans lettre ni nom, barré de SPÉCIMEN."""
    from PIL import Image, ImageDraw

    largeur, hauteur = 500, 200
    image = Image.new("RGBA", (largeur, hauteur), (0, 0, 0, 0))
    dessin = ImageDraw.Draw(image)
    points = [(30 + x, hauteur / 2 + 45 * math.sin(x / (18 + graine % 7)) * math.cos(x / (55 + graine % 11)))
              for x in range(0, largeur - 60, 4)]
    dessin.line(points, fill=(20, 20, 90, 255), width=5, joint="curve")
    info = barrer(image)
    sortie = io.BytesIO()
    image.save(sortie, "PNG")
    return sortie.getvalue(), info


def scan_specimen(titre: str) -> bytes:
    """« Scan » fictif du plan signé (PDF d'une page) : seulement le mot SPÉCIMEN et la mention document fictif."""
    from fpdf import FPDF

    pdf = FPDF(format="A4")
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 72)
    pdf.set_text_color(200, 0, 0)
    pdf.cell(0, 60, "SPECIMEN", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 14)
    pdf.set_text_color(0, 0, 0)
    texte = (f"Document fictif - jeu de données d'essai du serveur.\n{titre}\n"
             "Ce n'est pas un scan d'un document réel : aucune signature ni aucun cachet véritable.")
    pdf.multi_cell(0, 8, texte.encode("latin-1", "replace").decode("latin-1"), align="C")
    return bytes(pdf.output())


# ---------------------------------------------------------------------- étapes


class Etapes:
    def __init__(self, api: ds.Api, mot_de_passe: str, dire=print) -> None:
        self.api, self.mdp, self.dire = api, mot_de_passe, dire

    def j(self, email: str) -> str:
        return self.api.jeton(email, self.mdp)

    def get(self, chemin: str, qui: str):
        return self.api.appel("GET", chemin, self.j(qui))

    def post(self, chemin: str, qui: str, corps: dict | None = None, attendu=(200, 201)):
        return self.api.appel("POST", chemin, self.j(qui), attendu=attendu, json=corps if corps is not None else {})

    def fichier(self, chemin: str, qui: str, nom: str, contenu: bytes, media: str):
        return self.api.appel("POST", chemin, self.j(qui), files={"fichier": (nom, contenu, media)})

    # 1. rédaction
    def plan_du_territoire(self, unite: str) -> dict | None:
        plans = self.get("/api/plans-orsec", UNITES[unite]["sg"])
        retenus = [p for p in plans if p["etat"] not in ("archive",)]
        return max(retenus, key=lambda p: p["id"]) if retenus else None

    def remplir(self, unite: str) -> dict:
        from app.modules.organismes.autorites import titre_autorite

        sg = UNITES[unite]["sg"]
        plan = self.plan_du_territoire(unite) or self.post("/api/plans-orsec", sg, {}, attendu=(201,))
        if plan["etat"] != "en_redaction":
            return plan
        plan = self.get(f"/api/plans-orsec/{plan['id']}", sg)
        for fiche in sorted(plan["fiches"], key=lambda f: f["module_numero"]):
            n = fiche["module_numero"]
            pcf = ds.adresse_pcf(n, unite)
            if fiche["etat"] == "validee":
                continue
            url = f"/api/fiches/{fiche['id']}"
            if fiche["etat"] != "remise":
                comptes = {c["email"]: c for c in self.get(f"{url}/comptes", pcf)}
                detail = self.get(url, pcf)
                responsable = dict(comptes[pcf], fonction=titre_autorite(n, UNITES[unite]["niveau"]) or comptes[pcf].get("fonction", ""))
                suppleants = [comptes[ds.adresse_pco(n, unite, r)] for r in range(1, ds.NB_PCO + 1)]
                agents = [comptes[ds.adresse_agent(n, unite, r)] for r in range(1, ds.NB_AGENTS + 1)]
                moyens = self.get(f"{url}/moyens", pcf)
                urgence, releve = ranger_missions(n, detail.get("missions") or [], detail.get("missions_releve") or [])
                self.api.appel("PATCH", url, self.j(pcf), json={
                    "responsable": responsable, "suppleants": suppleants, "membres": agents,
                    "missions": urgence, "missions_releve": releve, **({"moyens": moyens} if moyens else {})})
                self.post(f"{url}/remettre", pcf)
            self.post(f"{url}/revue", sg, {"valider": True})
        self.preparer(plan["id"], sg)
        controles = self.get(f"/api/plans-orsec/{plan['id']}/controles", sg)
        rouges = [c["code"] for c in controles if not c["ok"]]
        if rouges:
            raise ds.Refus(f"Plan {plan['id']} : contrôles non satisfaits : {', '.join(rouges)}.")
        return self.get(f"/api/plans-orsec/{plan['id']}", sg)

    def preparer(self, pid: int, sg: str) -> None:
        """Suite 13, tâche 100 (décret 19-59, art. 9) : synthèse des risques et historique, exigés pour soumettre. Rien
        n'est remplacé si le SG les a déjà remplis. Les zones à risque viennent du référentiel de l'application."""
        etat = self.get(f"/api/plans-orsec/{pid}/preparation", sg)
        url = f"/api/plans-orsec/{pid}/preparation"
        if not etat["synthese"] and not etat["piece"]:
            self.api.appel("PUT", f"{url}/synthese", self.j(sg), json={"texte": SYNTHESE})
        if not etat["evenements"] and not etat["aucune_catastrophe_le"]:
            self.api.appel("PUT", f"{url}/aucune-catastrophe", self.j(sg), json={"declare": True})

    # 2. commission
    def commission(self, unite: str, plan: dict) -> None:
        if plan["etat"] != "en_redaction":
            return
        sg, pid = UNITES[unite]["sg"], plan["id"]
        etat = self.get(f"/api/plans-orsec/{pid}/commission", sg)
        if etat["pv_clos"]:
            return
        ouverte = next((r for r in etat["reunions"] if r["etat"] == "convoquee"), None)
        if ouverte is None:
            maintenant = datetime.now(ALGERIE).replace(tzinfo=None, second=0, microsecond=0)
            ouverte = self.post(f"/api/plans-orsec/{pid}/commission/reunions", sg, {
                "date_reunion": maintenant.isoformat(), "lieu": UNITES[unite]["lieu"], "points": ["examen_projet"]},
                attendu=(201,))
        rid = ouverte["id"]
        base = f"/api/plans-orsec/{pid}/commission/reunions/{rid}"
        fiches = {f["module_numero"]: f["id"] for f in etat["fiches"]}
        for n in sorted(fiches):
            directeur = ds.adresse_pcf(n, unite)
            self.post(f"{base}/lecture", directeur)
            self.post(f"{base}/presence", directeur)
        reunion = self.get(base, sg)
        deja = {r.get("texte") for r in reunion.get("remarques") or []}
        for n, texte in REMARQUES.items():
            if texte not in deja:
                self.post(f"{base}/remarques", ds.adresse_pcf(n, unite), {"texte": texte, "fiche_id": fiches[n]},
                          attendu=(201,))
        secretariat = ds.adresse_pcf(1, unite)
        self.api.appel("PUT", f"{base}/texte-pv", self.j(secretariat), json={"texte": TEXTE_PV})
        # Le SG relit le brouillon du secrétariat et clôt le PV (sans texte : le brouillon enregistré).
        self.post(f"{base}/cloturer", sg)

    # 3 à 6. soumission, cachets, actes
    def deposer_cachet(self, qui: str, legende: str, graine: int) -> None:
        etat = self.get("/api/cachets/moi", qui)
        if not etat.get("cachet"):
            png, _ = cachet_specimen(legende)
            self.fichier("/api/cachets/moi/cachet", qui, "cachet.png", png, "image/png")
        if not etat.get("signature"):
            png, _ = signature_specimen(graine)
            self.fichier("/api/cachets/moi/signature", qui, "signature.png", png, "image/png")

    def approuver(self, unite: str, plan: dict) -> dict:
        u, pid = UNITES[unite], plan["id"]
        if plan["etat"] == "en_redaction":
            plan = self.post(f"/api/plans-orsec/{pid}/soumettre", u["sg"])
        if plan["etat"] == "soumis":
            legende = "P/APC" if unite == "elkseur" else "WALI"
            self.deposer_cachet(u["autorite"], legende, 3 if unite == "elkseur" else 5)
            self.fichier(f"/api/plans-orsec/{pid}/scan-plan", u["autorite"], "plan-specimen.pdf",
                         scan_specimen(f"Plan ORSEC - {u['niveau']} - scan d'essai"), "application/pdf")
            self.fichier(f"/api/plans-orsec/{pid}/scans-actes/deliberation", u["autorite"], "deliberation-specimen.pdf",
                         scan_specimen("Délibération - scan d'essai"), "application/pdf")
            jour = datetime.now(ALGERIE).date().isoformat()
            plan = self.post(f"/api/plans-orsec/{pid}/decision", u["autorite"], {
                "approuver": True, "arrete_numero": ARRETE, "deliberation_numero": DELIBERATION,
                "deliberation_date": jour})
        if plan["etat"] == "vise_attente":
            self.deposer_cachet(WALI, "WALI", 5)
            self.fichier(f"/api/plans-orsec/{pid}/scan-visa", WALI, "visa-specimen.pdf",
                         scan_specimen("Plan ORSEC communal visé - scan d'essai"), "application/pdf")
            plan = self.post(f"/api/plans-orsec/{pid}/visa", WALI, {"viser": True})
        secretariat = ds.adresse_pcf(1, unite)
        if not any(c["acte"] == "secretariat" for c in plan.get("cachets") or []):
            self.deposer_cachet(secretariat, "PROTECTION CIVILE", 7 if unite == "elkseur" else 9)
            plan = self.post(f"/api/plans-orsec/{pid}/visa-secretariat", secretariat)
        return plan

    def unite(self, unite: str) -> dict:
        self.dire(f"{unite} : fiches")
        plan = self.remplir(unite)
        self.dire(f"{unite} : commission")
        self.commission(unite, plan)
        self.dire(f"{unite} : soumission, approbation, visa, secrétariat")
        return self.approuver(unite, self.get(f"/api/plans-orsec/{plan['id']}", UNITES[unite]["sg"]))


# Missions types du canevas (MISSIONS_TYPE) que le jeu de données range en phase de relèvement, une par module, pour que
# le contrôle CC-12 passe. Choix du jeu de données d'essai d'après le libellé, pas un texte : le PCF les reclasse.
MISSIONS_RELEVE: dict[int, str] = {
    1: "Évacuer les sinistrés vers les lieux sûrs",
    2: "Protéger les zones sinistrées et évacuées",
    3: "Assurer le soutien psychologique des sinistrés",
    4: "Tenir la main courante de l'information",
    5: "Accompagner les familles sinistrées",
    6: "Sécuriser les installations énergétiques",
    7: "Tenir le registre des personnes hébergées",
    8: "Rétablir les réseaux routiers",
    9: "Gérer l'assainissement",
    10: "Suivre l'emploi et la restitution des matériels",
    11: "Rétablir les réseaux de télécommunication",
    12: "Mettre à disposition les moyens de transport",
    13: "Évaluer les dommages",
}


def ranger_missions(numero: int, urgence: list[str], releve: list[str]) -> tuple[list[str], list[str]]:
    """Missions de la fiche gardées telles quelles ; si aucune n'est encore en relèvement, la mission de MISSIONS_RELEVE
    y passe quand la fiche l'a (aucun texte n'est ajouté ni modifié)."""
    if releve:
        return list(urgence), list(releve)
    cible = MISSIONS_RELEVE.get(numero)
    if cible not in urgence:
        return list(urgence), []
    return [m for m in urgence if m != cible], [cible]


def porter_en_vigueur(client, mot_de_passe: str, dire=print) -> dict[str, dict]:
    from app.core import database

    ds.refuser_si_activite(database.get_engine())
    etapes = Etapes(ds.Api(client), mot_de_passe, dire)
    return {unite: etapes.unite(unite) for unite in ("elkseur", "wilaya")}


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    mdp = ds.lire_env("DONNEES_MOT_DE_PASSE")
    erreurs = ds.verifier_mots_de_passe(mdp, ds.lire_env("SEED_ADMIN_PASSWORD"))
    if erreurs:
        for e in erreurs:
            print(f"Refus : {e}", file=sys.stderr)
        return 2
    os.environ["SEED_DEMO_DATA"] = "false"
    os.environ["TACHES_PERIODIQUES"] = "false"
    from app.core import database
    from app.core.config import get_settings

    get_settings.cache_clear()
    engine = database.configure(get_settings().database_url)
    try:
        ds.refuser_si_activite(engine)
        from fastapi.testclient import TestClient

        from app.main import create_app

        with TestClient(create_app()) as client:
            plans = porter_en_vigueur(client, mdp)
    except ds.Refus as e:
        print(f"Refus : {e}", file=sys.stderr)
        return 1
    for unite, plan in plans.items():
        actes = [c["acte"] for c in plan.get("cachets") or []]
        print(f"{plan['libelle']} : {plan['etat']} ; actes : {', '.join(actes)}")
    return 0 if all(p["etat"] == "en_vigueur" for p in plans.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
