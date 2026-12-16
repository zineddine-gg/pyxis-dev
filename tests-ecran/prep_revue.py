"""Démo A : plans ORSEC remplis (thème 5), tableau de bord rempli (thème 6), puis les 3 numéros de sms.env sur le
citoyen, le PCO du module 1 et le PCF du module 2 d'El Kseur. Le feu de forêt (C4) reste à déclencher à l'écran."""
import os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import theme5_plan_orsec, theme6_kpi  # noqa: E402,E401
from commun import CITOYEN, SG, lancer, pcf, pco  # noqa: E402
from ajout_plan_soumis import plan_soumis  # noqa: E402

CONSIGNE = "Protégez-vous du feu et de la fumée. Nos équipes sont là pour vous sauver."
ECHANGE = {"C4": "C2", "C2": "C4"}


def preparer(api):
    r = theme5_plan_orsec.preparer(api)
    # Suite 7 (tâche 51) : plan d'El Kseur soumis ; le P/APC l'approuve à l'écran avec son cachet SPÉCIMEN.
    commune = next(p for p in api.get("/api/plans-orsec", SG) if p.get("niveau") == "commune")
    r["plan d'El Kseur"] = plan_soumis(api, commune["id"])
    # Le thème 6 déclenche un vrai C4 et un exercice C2 : on échange les types, le vrai C4 est pour la démonstration.
    origine = api.post
    api.post = lambda chemin, compte=None, corps=None, **kw: origine(
        chemin, compte, {**corps, "type_code": ECHANGE[corps["type_code"]]} if chemin == "/api/plans" else corps, **kw)
    r.update(theme6_kpi.preparer(api))
    api.post = origine
    api.etape("consigne aux citoyens pour le feu de forêt (C4)")
    api.patch("/api/admin/types/C4", api.admin_email, {"consignes": CONSIGNE})
    if os.environ.get("SMS_CITOYEN"):
        api.etape("numéros de sms.env sur le citoyen, le PCO du module 1 et le PCF du module 2")
        for compte, cle in ((CITOYEN, "SMS_CITOYEN"), (pco(1), "SMS_PCO_M1"), (pcf(2), "SMS_PCF_M2")):
            api.patch("/api/auth/me/telephones", compte, {"telephone": os.environ[cle], "telephone2": None})
    if os.environ.get("SMS_AUTRES"):
        api.etape("12 comptes de citoyens sans numéro (revue01 à revue12)")
        commune = api.territoire("El Kseur")["id"]
        for i in range(1, 13):
            api.post("/api/utilisateurs", api.admin_email, {
                "nom_complet": f"Citoyen Revue {i:02d}", "email": f"revue{i:02d}.elkseur@cadm.dz",
                "role_code": "citoyen", "mot_de_passe": api.mot_de_passe, "territoire_id": commune})
    return r


if __name__ == "__main__":
    sys.exit(lancer("démo A", preparer))
