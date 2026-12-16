"""Démo B : fait bouger le PCO et les 4 agents de la Protection civile toutes les 10 s (le serveur garde au plus un point par 10 s), jusqu'à ARRETER-TEST.
Chaque agent a son trajet autour d'El Kseur (environ 120 à 180 m par pas). Points d'essai.
Usage : positions.py <dossier tests-ecran> [minutes]"""
import math, sys, time
sys.path.insert(0, sys.argv[1])
from datetime import UTC, datetime
from commun import Api, agent, pco

minutes = float(sys.argv[2]) if len(sys.argv) > 2 else 240
PAS_S = 10
# compte, centre (lat, lon), rayon en degrés, vitesse (radians par pas), source
TRAJETS = [
    (pco(1), (36.6845, 4.8525), 0.0040, 0.35, "gps"),
    (agent(1), (36.6860, 4.8560), 0.0060, 0.25, "carte"),
    (agent(1, rang=2), (36.6820, 4.8480), 0.0050, -0.30, "carte"),
    (agent(1, rang=3), (36.6880, 4.8470), 0.0070, 0.22, "carte"),
    (agent(1, rang=4), (36.6800, 4.8600), 0.0055, -0.28, "carte"),
]
api = Api()

# Les agents 2 à 4 confirment l'appel du plan (déjà fait pour l'agent 1) : sinon ils ne sont pas « en service ».
for compte, *_ in TRAJETS[2:]:
    try:
        for appel in api.get("/api/agents/moi/appels", compte):
            try:
                api.post(f"/api/participations/{appel['id']}/confirmer", compte)
            except Exception:
                pass  # déjà confirmé, ou plan sans appel ouvert
    except Exception as erreur:
        print(compte, erreur, flush=True)

fin, i, ok = time.monotonic() + minutes * 60, 0, 0
while time.monotonic() < fin:
    for n, (compte, (la, lo), r, w, source) in enumerate(TRAJETS):
        a = i * w + n
        p = {"latitude": round(la + r * math.sin(a), 6), "longitude": round(lo + r * 1.25 * math.cos(a), 6),
             "source": source, "releve_le": datetime.now(UTC).isoformat()}
        if source == "gps":
            p["precision_m"] = 15
        try:
            ok += api.post("/api/suivi/positions", compte, {"positions": [p]})["enregistrees"]
        except Exception as erreur:  # plan levé, jeton expiré, serveur relancé : on réessaie au tour suivant
            api._jetons.pop(compte, None)
            print(compte, erreur, flush=True)
    i += 1
    if i % 6 == 0:
        print(f"{ok} positions enregistrées", flush=True)
    time.sleep(PAS_S)
print(f"{ok} positions enregistrées")
