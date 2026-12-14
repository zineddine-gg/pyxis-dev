"""Suite 3, tâche 23 : scénario Locust de l'essai de charge (docs-projet/TESTS_DE_CHARGE.md).

Préparer d'abord le serveur (charge/scenario.py), puis, par exemple :

    export CADM_CHARGE_MOT_DE_PASSE=...           # mot de passe des comptes de démonstration et d'essai
    export CADM_CHARGE_ESSAI=essai-charge.json    # fichier écrit par charge/scenario.py
    locust -f charge/locustfile.py --host http://127.0.0.1:8000 --headless -u 100 -r 10 --run-time 2m --csv essai

Quatre sortes d'utilisateurs, répartis par leur poids (choix de l'application, à ajuster) :
- Citoyen : signale (motif prédéfini et position sur la carte), relit ses signalements et la situation de sa commune ;
- Agent en service : envoie sa position (GPS avec son accord) toutes les 5 à 15 secondes, sur un des plans déclenchés ;
- Poste de commandement : relit la carte du suivi et le tableau de situation des plans de sa commune ;
- Écran ouvert : garde ouvert le flux en temps réel des notifications ; le délai jusqu'au premier événement est
  mesuré sous le nom « flux : premier événement ».
"""

from __future__ import annotations

import itertools
import json
import os
import random
import time
from pathlib import Path

from locust import HttpUser, between, events, task

from charge.scenario import corps_position, corps_signalement

ESSAI = json.loads(Path(os.environ.get("CADM_CHARGE_ESSAI", "essai-charge.json")).read_text(encoding="utf-8"))
MOT_DE_PASSE = os.environ.get("CADM_CHARGE_MOT_DE_PASSE", "")
# Durée pendant laquelle un écran garde le flux ouvert avant de le rouvrir (secondes, choix de l'application).
DUREE_FLUX_S = float(os.environ.get("CADM_CHARGE_DUREE_FLUX_S", "20"))

_citoyens = itertools.cycle(ESSAI["citoyens"])
_en_service = itertools.cycle([(slug, compte) for slug, c in ESSAI["communes"].items() for compte in c["en_service"]])
_lecteurs = itertools.cycle([(slug, email) for slug, c in ESSAI["communes"].items() for email in c["lecteurs"]])
_ecrans = itertools.cycle(ESSAI["citoyens"])


@events.test_start.add_listener
def _verifier_configuration(environment, **_kwargs):
    if not MOT_DE_PASSE:
        raise RuntimeError("CADM_CHARGE_MOT_DE_PASSE manquant")


class _Connecte(HttpUser):
    abstract = True

    def _connexion(self, email: str) -> None:
        self.alea = random.Random(f"{ESSAI['graine']}-{email}-{id(self)}")
        with self.client.post("/api/auth/login", json={"email": email, "mot_de_passe": MOT_DE_PASSE},
                              name="connexion", catch_response=True) as res:
            if res.status_code != 200:
                res.failure(f"connexion {res.status_code}")
                self.jeton = ""
                return
            self.jeton = res.json()["access_token"]
        self.client.headers["Authorization"] = f"Bearer {self.jeton}"


class Citoyen(_Connecte):
    weight = 6
    wait_time = between(5, 20)

    def on_start(self):
        compte = next(_citoyens)
        self.commune = ESSAI["communes"][compte["commune"]]
        self._connexion(compte["email"])

    @task(1)
    def signaler(self):
        with self.client.post("/api/signalements", data=corps_signalement(tuple(self.commune["centre"]), self.alea),
                              name="citoyen : signaler", catch_response=True) as res:
            if res.status_code != 201:
                res.failure(f"{res.status_code} {res.text[:120]}")

    @task(2)
    def mes_signalements(self):
        self.client.get("/api/signalements/mes", name="citoyen : mes signalements")

    @task(2)
    def situation(self):
        self.client.get("/api/situation", name="citoyen : situation")


class AgentEnService(_Connecte):
    weight = 3
    wait_time = between(5, 15)

    def on_start(self):
        slug, compte = next(_en_service)
        self.commune = ESSAI["communes"][slug]
        self.source = compte["source"]
        self._connexion(compte["email"])

    @task
    def envoyer_position(self):
        self.client.post("/api/suivi/positions", json=corps_position(tuple(self.commune["centre"]), self.source,
                                                                    self.alea), name="GPS : envoyer une position")


class PosteDeCommandement(_Connecte):
    weight = 2
    wait_time = between(10, 20)

    def on_start(self):
        slug, email = next(_lecteurs)
        self.commune = ESSAI["communes"][slug]
        self._connexion(email)

    @task(3)
    def carte_du_suivi(self):
        plan = self.alea.choice(self.commune["plans"])
        with self.client.get(f"/api/plans/{plan}/suivi", name="poste : carte du suivi", catch_response=True) as res:
            # Un poste ne lit que les plans où son module est mobilisé : 403 et 404 sont des refus attendus.
            if res.status_code in (403, 404):
                res.success()

    @task(1)
    def plans_actifs(self):
        self.client.get("/api/plans/actifs", name="poste : plans actifs")


class EcranOuvert(_Connecte):
    weight = 2
    wait_time = between(1, 3)

    def on_start(self):
        self._connexion(next(_ecrans)["email"])

    @task
    def flux(self):
        debut = time.perf_counter()
        premier = None
        erreur = None
        try:
            with self.client.get("/api/notifications/flux", stream=True, name="flux : ouverture",
                                 timeout=DUREE_FLUX_S + 30, catch_response=True) as res:
                if res.status_code != 200:
                    res.failure(f"flux {res.status_code}")
                    return
                res.success()
                fin = time.monotonic() + DUREE_FLUX_S
                for ligne in res.iter_lines():
                    if premier is None and ligne.startswith(b"event: notifications"):
                        premier = (time.perf_counter() - debut) * 1000
                    if time.monotonic() >= fin:
                        break
        except Exception as exc:  # noqa: BLE001 - toute coupure du flux est comptée comme un échec mesuré
            erreur = exc
        events.request.fire(request_type="SSE", name="flux : premier événement",
                            response_time=premier if premier is not None else (time.perf_counter() - debut) * 1000,
                            response_length=0, exception=erreur or (None if premier is not None else
                                                                   RuntimeError("aucun événement")),
                            context={})
