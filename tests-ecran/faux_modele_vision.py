"""Suite 5, tâche 36 : faux modèle de vision pour le thème 8, sans carte graphique ni Ollama.

Petit serveur HTTP (bibliothèque standard de Python seulement) qui répond à `POST /vision/analyser` comme le service
IA. Il ne regarde pas l'image : il reconnaît les dessins de `images_essai.py` à leur largeur (une par dessin, `MOTS`) et
rend une réponse fixée (`ai-service/eval/vision/faux_modele.py`). Toute autre image donne la réponse « rien ». Le dessin
`illisible` donne une erreur 422 (image illisible), pour voir l'état « analyse impossible » et le bouton Relancer.

Ses réponses ne mesurent rien : elles servent seulement à voir les écrans.

    py tests-ecran\\faux_modele_vision.py            (port 8124 ; option --port)

Puis, dans backend\\.env (ou l'environnement) avant de lancer l'API :
    ANALYSE_PHOTO_ACTIVE=true
    ANALYSE_PHOTO_URL=http://127.0.0.1:8124/vision/analyser
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "ai-service" / "eval" / "vision"))

from faux_modele import reponse_pour  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))

from images_essai import LARGEUR, MOTS  # noqa: E402

PORT_PAR_DEFAUT = 8124
DEBUT_PNG = b"\x89PNG\r\n\x1a\n"  # puis longueur et type du premier bloc (8 octets), puis la largeur (4 octets)
TAILLE_MAX = 12 * 1024 * 1024


def mot_d_essai(corps: bytes) -> str:
    debut = corps.find(DEBUT_PNG)
    largeur = corps[debut + 16:debut + 20] if debut >= 0 else b""
    rang = struct.unpack(">I", largeur)[0] - LARGEUR if len(largeur) == 4 else -1
    return MOTS[rang] if 0 <= rang < len(MOTS) else "rien"


def repondre(corps: bytes) -> tuple[int, dict]:
    mot = mot_d_essai(corps)
    if mot == "illisible":
        return 422, {"detail": "illisible"}
    return 200, {"analyse": reponse_pour(mot), "modele": "faux-modele", "duree_ms": 50}


class _Gestionnaire(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802 (nom imposé par http.server)
        if self.path.split("?")[0] != "/vision/analyser":
            self._envoyer(404, {"detail": "introuvable"})
            return
        longueur = int(self.headers.get("Content-Length") or 0)
        if longueur <= 0 or longueur > TAILLE_MAX:
            self._envoyer(422, {"detail": "vide" if longueur <= 0 else "trop_grande"})
            return
        statut, reponse = repondre(self.rfile.read(longueur))
        self._envoyer(statut, reponse)

    def _envoyer(self, statut: int, corps: dict) -> None:
        donnees = json.dumps(corps, ensure_ascii=False).encode("utf-8")
        self.send_response(statut)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(donnees)))
        self.end_headers()
        self.wfile.write(donnees)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        sys.stderr.write("faux modèle de vision : " + (format % args) + "\n")


def demarrer(port: int = 0, hote: str = "127.0.0.1") -> ThreadingHTTPServer:
    """Démarre le serveur dans un fil à part (port 0 : port libre). Renvoie le serveur (`server_address`)."""
    serveur = ThreadingHTTPServer((hote, port), _Gestionnaire)
    threading.Thread(target=serveur.serve_forever, name="faux-modele-vision", daemon=True).start()
    return serveur


def principal(arguments: list[str] | None = None) -> int:
    parseur = argparse.ArgumentParser(description="Faux modèle de vision pour le thème 8 (ne mesure rien).")
    parseur.add_argument("--port", type=int, default=PORT_PAR_DEFAUT)
    args = parseur.parse_args(arguments)
    serveur = ThreadingHTTPServer(("127.0.0.1", args.port), _Gestionnaire)
    print(f"Faux modèle de vision sur http://127.0.0.1:{args.port}/vision/analyser (Ctrl+C pour arrêter).", flush=True)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
