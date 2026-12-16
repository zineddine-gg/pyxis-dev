"""Suite 6, tâche 48 : faux conseiller pour le thème 11 (sans carte graphique ni Ollama).

Remplace le service IA sur ses trois routes du conseiller (/conseil/conseiller, /conseil/anomalies,
/conseil/apres-exercice) et répond toujours de la même façon, à partir de ce que le serveur lui envoie :
- il ne propose que des actions de la liste fermée reçue, avec le décideur prévu et les faits reçus (F1, F2…) ;
- ses textes ne contiennent aucun chiffre ni aucun nom : rien d'inventé ;
- il ne fait rien d'autre que répondre (aucun appel à l'application).
Il garde les 50 dernières demandes reçues, lisibles sur GET /faux/recus : le script du thème 11 y vérifie qu'aucun
numéro de téléphone n'est parti au « modèle ».

Lancement (bibliothèque standard seulement) :
    py tests-ecran\\faux_modele_conseil.py            (port 8125)
puis dans backend\\.env : CONSEIL_IA_ACTIVE=true et CONSEIL_IA_URL=http://127.0.0.1:8125/conseil
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODELE = "faux-conseiller"
RECUS: deque = deque(maxlen=50)
_VERROU = threading.Lock()


def _faits(charge: dict) -> list[str]:
    return [f for f in charge.get("faits") or [] if isinstance(f, str)]


def _conseils(charge: dict, maximum: int = 3) -> list[dict]:
    """Un conseil par action permise, dans l'ordre reçu, tant que ses contraintes sont simples à tenir."""
    faits = _faits(charge)
    if not faits:
        return []
    modules = [m for m in charge.get("modules") or [] if isinstance(m, int)]
    conseils = []
    for action in charge.get("actions") or []:
        qui = (action.get("qui") or [None])[0]
        if qui is None:
            continue
        if action.get("module") == "obligatoire":
            if not modules:
                continue
            module = modules[0]
        else:
            module = None
        conseils.append({
            "action": action["code"], "module": module, "qui": qui, "urgence": "dans_l_heure",
            "raison": "Le dossier ne montre pas encore cette étape : à confirmer par le responsable.",
            "faits": [faits[len(conseils) % len(faits)]], "texte_officiel": None,
            "a_verifier": "Vérifier sur place ou par téléphone avant de décider.", "confiance": "moyenne",
        })
        if len(conseils) >= maximum:
            break
    return conseils


def repondre(route: str, charge: dict) -> dict:
    """Réponse du faux conseiller pour une route (« conseiller », « anomalies », « apres-exercice »)."""
    with _VERROU:
        RECUS.append({"route": route, "charge": charge})
    faits = _faits(charge)
    commun = {"manque": [], "retires": {}, "etapes": [], "modele": MODELE, "duree_ms": 5}
    if route == "anomalies":
        return {
            "classement": [{"cle": a["cle"], "rang": i, "groupe": "", "faits": faits[:1],
                            "explication": "Constat des règles de l'application, à confirmer sur place.",
                            "a_verifier": "Demander un point au poste de commandement concerné."}
                           for i, a in enumerate(charge.get("anomalies") or [], 1) if faits],
            "supposees": [{"texte": "Les modules mobilisés n'ont peut-être pas tous envoyé leur point.",
                           "faits": faits[:1], "a_verifier": "Regarder la liste des points de situation."}]
            if faits else [],
        }
    if route == "apres-exercice":
        if not faits:
            return {**commun, "constats": [], "manque": ["pas_assez_d_elements"]}
        return {**commun, "constats": [
            {"type": "point_fort", "texte": "Le plan a été déclenché et suivi dans l'application.",
             "faits": faits[:1], "texte_officiel": None},
            {"type": "a_ameliorer", "texte": "Les points de situation pourraient être plus réguliers.",
             "faits": faits[-1:], "texte_officiel": None},
        ]}
    if charge.get("cas") == "et_si":
        conseils = _conseils(charge, maximum=2)
        if not conseils:
            return {**commun, "options": [], "manque": ["pas_assez_d_elements"]}
        return {**commun, "options": [
            {"titre": "Option prudente", "hypothese": "La situation s'aggrave avant la fin de la journée.",
             "conseils": conseils},
            {"titre": "Option mesurée", "hypothese": "La situation reste stable.", "conseils": conseils[:1]},
        ]}
    conseils = _conseils(charge)
    return {**commun, "conseils": conseils, "manque": [] if conseils else ["pas_assez_d_elements"]}


class _Gestionnaire(BaseHTTPRequestHandler):
    def _envoyer(self, statut: int, donnees: object) -> None:
        corps = json.dumps(donnees, ensure_ascii=False).encode("utf-8")
        self.send_response(statut)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):  # noqa: N802
        if self.path.rstrip("/") == "/faux/recus":
            with _VERROU:
                self._envoyer(200, list(RECUS))
        elif self.path.rstrip("/") == "/health":
            self._envoyer(200, {"statut": "ok", "modele": MODELE})
        else:
            self._envoyer(404, {"detail": "inconnu"})

    def do_POST(self):  # noqa: N802
        route = self.path.rstrip("/").removeprefix("/conseil/")
        if route not in ("conseiller", "anomalies", "apres-exercice"):
            self._envoyer(404, {"detail": "inconnu"})
            return
        try:
            longueur = int(self.headers.get("Content-Length") or 0)
            charge = json.loads(self.rfile.read(longueur) or b"{}")
        except (ValueError, json.JSONDecodeError):
            self._envoyer(422, {"detail": "illisible"})
            return
        self._envoyer(200, repondre(route, charge if isinstance(charge, dict) else {}))

    def log_message(self, format, *args):  # noqa: A002
        sys.stderr.write("faux conseiller : " + (format % args) + "\n")


def demarrer(port: int = 0, hote: str = "127.0.0.1") -> ThreadingHTTPServer:
    """Démarre le serveur dans un fil à part (port 0 : port libre). Renvoie le serveur (`server_address`)."""
    serveur = ThreadingHTTPServer((hote, port), _Gestionnaire)
    threading.Thread(target=serveur.serve_forever, name="faux-conseiller", daemon=True).start()
    return serveur


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--port", type=int, default=8125)
    a = p.parse_args(argv)
    serveur = ThreadingHTTPServer(("127.0.0.1", a.port), _Gestionnaire)
    print(f"Faux conseiller prêt sur http://127.0.0.1:{a.port}/conseil (Ctrl+C pour arrêter).")
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
