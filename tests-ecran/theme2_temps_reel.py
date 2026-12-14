"""Thème 2 : temps réel et suivi GPS (El Kseur, plan C4).

Prépare : un plan C4 déclenché, le module 2 engagé, l'agent du module 1 qui a confirmé sa participation, l'accord du
PCO du module 1 pour le GPS, et une courte trace (positions espacées de 15 s) pour le PCO et le PCF du module 1, le PCO
du module 2 et l'agent. Sur la carte du suivi, l'autorité voit les PCO et les PCF, le PCF du module 1 voit son agent. L'autorité (P/APC) télécharge les traces (CSV et GPX) : le script
vérifie que l'export répond.

Option --en-direct MINUTES : après la préparation, le script continue d'envoyer une position toutes les 12 s pour le
PCO du module 1 et l'agent (les marqueurs bougent à l'écran) et crée un signalement de citoyen toutes les 2 minutes
(la notification arrive par le flux en direct, sans recharger la page). Ctrl+C l'arrête.

Positions : points d'essai autour d'El Kseur, sans donnée des autorités.
"""

import argparse
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from commun import APC, CITOYEN, Api, ErreurPreparation, agent, lancer, pcf, pco  # noqa: E402

TITRE = "thème 2, temps réel et suivi GPS (El Kseur, plan C4)"
EVACUATION = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400, "motif_code": "autre",
              "precision": "Zone d'essai évacuée au déclenchement."}
# Point de départ et pas de chaque compte suivi (environ 30 m par pas).
DEPARTS = {
    "pco1": (36.6840, 4.8510, 0.00025, 0.00010),
    "pcf1": (36.6855, 4.8480, 0.0, 0.0),
    "pco2": (36.6820, 4.8540, -0.00015, 0.00025),
    "agent1": (36.6830, 4.8500, 0.00020, 0.00030),
}


def _point(cle: str, pas: int, source: str = "carte", quand: datetime | None = None) -> dict:
    lat, lon, dlat, dlon = DEPARTS[cle]
    point = {"latitude": round(lat + dlat * pas, 6), "longitude": round(lon + dlon * pas, 6), "source": source}
    if source == "gps":
        point["precision_m"] = 15
    if quand is not None:
        point["releve_le"] = quand.isoformat()
    return point


def _trace(api: Api, compte: str, cle: str, source: str = "carte") -> int:
    """Huit positions espacées de 15 s, la dernière maintenant (le serveur accepte jusqu'à 2 min avant le plan)."""
    maintenant = datetime.now(UTC)
    points = [_point(cle, pas, source, maintenant - timedelta(seconds=15 * (7 - pas))) for pas in range(8)]
    return api.post("/api/suivi/positions", compte, {"positions": points})["enregistrees"]


def preparer(api: Api) -> dict:
    api.verifier_base_propre(APC)
    api.etape("plan C4 déclenché par le P/APC")
    plan_id = api.post("/api/plans", APC, {"type_code": "C4", "motif": "Essai : feu de forêt, suivi des équipes.",
                                           "evacuation": EVACUATION, "exercice": False})["id"]
    api.etape("module 2 engagé par son PCF ; l'agent du module 1 confirme sa participation")
    api.post(f"/api/plans/{plan_id}/modules/2/engager", pcf(2), {"motif_code": "besoin_pc"})
    appels = [a for a in api.get("/api/agents/moi/appels", agent(1)) if a["plan"]["id"] == plan_id]
    if not appels:
        raise ErreurPreparation("l'agent du module 1 n'a pas reçu l'appel du plan.")
    api.post(f"/api/participations/{appels[0]['id']}/confirmer", agent(1))

    api.etape("accord du PCO du module 1 pour le GPS, puis traces des comptes en service")
    api.put("/api/postes-commandement/accord-position", pco(1), {"accord": True})
    positions = {
        "PCO module 1 (GPS)": _trace(api, pco(1), "pco1", "gps"),
        "PCF module 1": _trace(api, pcf(1), "pcf1"),
        "PCO module 2": _trace(api, pco(2), "pco2"),
        "agent module 1": _trace(api, agent(1), "agent1"),
    }
    # L'autorité voit les PCO et les PCF ; le PCF d'un module voit ses agents (règles du serveur).
    if len(api.get(f"/api/plans/{plan_id}/suivi", APC)["positions"]) < 3:
        raise ErreurPreparation("la carte du suivi de l'autorité ne montre pas les PCO et le PCF en service.")
    if not api.get(f"/api/plans/{plan_id}/suivi", pcf(1))["positions"]:
        raise ErreurPreparation("la carte du suivi du PCF du module 1 ne montre pas son agent.")

    api.etape("export des traces par l'autorité (CSV et GPX)")
    csv_ = api.get(f"/api/plans/{plan_id}/suivi/traces.csv", APC, brut=True).decode("utf-8-sig")
    gpx = api.get(f"/api/plans/{plan_id}/suivi/traces.gpx", APC, brut=True).decode("utf-8")
    if len(csv_.strip().splitlines()) < 2 or "<trkpt" not in gpx:
        raise ErreurPreparation("l'export des traces est vide.")
    return {"plan": f"n° {plan_id} (C4, El Kseur)",
            "positions enregistrées": ", ".join(f"{k} : {v}" for k, v in positions.items()),
            "lignes du CSV exporté": len(csv_.strip().splitlines()) - 1}


def en_direct(api: Api, minutes: float, pause_s: float = 12.0, signalement_toutes_s: float = 120.0) -> int:
    """Positions toutes les `pause_s` secondes et un signalement toutes les `signalement_toutes_s` secondes, pendant
    `minutes` minutes. Renvoie le nombre de positions envoyées (le serveur ignore celles à moins de 10 s de la
    précédente du même compte)."""
    commune_id = api.territoire("El Kseur")["id"]
    fin = time.monotonic() + minutes * 60
    dernier_signalement = time.monotonic()
    pas, envoyees = 8, 0
    while time.monotonic() < fin:
        for compte, cle, source in ((pco(1), "pco1", "gps"), (agent(1), "agent1", "carte")):
            api.post("/api/suivi/positions", compte, {"positions": [_point(cle, pas, source)]})
            envoyees += 1
        if time.monotonic() - dernier_signalement >= signalement_toutes_s:
            api.post("/api/signalements", CITOYEN, form={
                "categorie": "incendie_foret", "description": "Essai en direct : nouvelle fumée vue depuis la route.",
                "commune_id": str(commune_id), "latitude": "36.684", "longitude": "4.853", "source_position": "manuelle"})
            api.etape("nouveau signalement envoyé (notification en direct)")
            dernier_signalement = time.monotonic()
        pas += 1
        time.sleep(pause_s)
    return envoyees


if __name__ == "__main__":
    options = argparse.ArgumentParser(description=TITRE)
    options.add_argument("--en-direct", type=float, default=0, metavar="MINUTES",
                         help="continuer d'envoyer des positions et des signalements pendant ce nombre de minutes")
    arguments = options.parse_args()
    code = lancer(TITRE, preparer)
    if code == 0 and arguments.en_direct > 0:
        print(f"En direct pendant {arguments.en_direct:g} minute(s) ; Ctrl+C pour arrêter.", flush=True)
        try:
            print(f"Positions envoyées : {en_direct(Api(), arguments.en_direct)}", flush=True)
        except KeyboardInterrupt:
            print("Arrêté.", flush=True)
        except ErreurPreparation as erreur:
            print(f"ÉCHEC : {erreur}", file=sys.stderr, flush=True)
            code = 1
    sys.exit(code)
