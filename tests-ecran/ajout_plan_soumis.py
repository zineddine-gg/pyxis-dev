"""Démo A (suite 7, tâche 51) : le plan d'El Kseur passe la commission (13 présents, PV) et est soumis au P/APC,
pour qu'il dépose son cachet et sa signature SPÉCIMEN puis approuve à l'écran, et que le wali vise."""
from datetime import datetime, timedelta, timezone

from commun import SG, pcf

ALGERIE = timezone(timedelta(hours=1))


def plan_soumis(api, plan_id: int) -> str:
    api.etape("plan d'El Kseur : commission convoquée, 13 modules présents, PV clos, plan soumis au P/APC")
    maintenant = datetime.now(ALGERIE).replace(tzinfo=None, second=0, microsecond=0)
    reunion = api.post(f"/api/plans-orsec/{plan_id}/commission/reunions", SG, {
        "date_reunion": maintenant.isoformat(), "lieu": "Siège de l'APC", "points": ["examen_projet"]})
    rid = reunion["id"]
    secretariat = pcf(1)
    api.post(f"/api/plans-orsec/{plan_id}/commission/reunions/{rid}/presence", secretariat)
    commission = api.get(f"/api/plans-orsec/{plan_id}/commission", SG)
    for fiche in commission["fiches"]:
        if fiche.get("module_numero") != 1:
            api.post(f"/api/plans-orsec/{plan_id}/commission/reunions/{rid}/presence/{fiche['id']}", secretariat)
    api.post(f"/api/plans-orsec/{plan_id}/commission/reunions/{rid}/cloturer", SG, {
        "texte_pv": "La commission a examiné le projet de plan ORSEC de la commune ; aucune réserve n'a été formulée."})
    plan = api.post(f"/api/plans-orsec/{plan_id}/soumettre", SG, {})
    return plan["etat"]
