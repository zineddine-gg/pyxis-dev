"""Télécharge une fois les modèles de dictée (faster-whisper) dans backend/modeles/ ; ensuite tout fonctionne sans Internet.

    pip install -r requirements-dictee.txt
    python scripts/telecharger_modele_dictee.py small large-v3-turbo   # recommandé (≈ 480 Mo + 1,6 Go)
    python scripts/telecharger_modele_dictee.py                        # modèle « base » seul (≈ 145 Mo), poste léger

Rôles (dossiers modeles/whisper-<taille>, déjà ceux des réglages par défaut : rien à écrire dans .env) :
- large-v3-turbo (ou « turbo ») : transcription du français, de l'arabe et de l'anglais, 2 à 3 fois moins d'erreurs
  que small sur des voix réelles, mais plus lent sur processeur (DICTEE_MODELE_TURBO_DIR) ;
- small : reconnaissance automatique de la langue, aussi exacte, 3 à 5 fois plus rapide (DICTEE_MODELE_PRECIS_DIR) ;
- base : dernier repli si ni l'un ni l'autre n'est installé (DICTEE_MODELE_DIR).
- large-v3 (suite 8, tâche 59, serveur à carte de 24 Go) : Whisper large-v3 complet, à la place de turbo, dans
  modeles/whisper-large-v3 ; dans .env : DICTEE_MODELE_TURBO_DIR=modeles/whisper-large-v3 (gain non mesuré ici).
Plusieurs tailles peuvent être données à la suite. Si le téléchargement reste bloqué à 0 octet, relancer avec
HF_HUB_DISABLE_XET=1 devant la commande.
"""

import sys
from pathlib import Path

TAILLES = {"tiny", "base", "small", "medium", "large-v3-turbo", "large-v3"}
ALIAS = {"turbo": "large-v3-turbo"}
# Réglage qui lit chaque dossier (valeur par défaut de app/core/config.py).
REGLAGES = {
    "base": "DICTEE_MODELE_DIR",
    "small": "DICTEE_MODELE_PRECIS_DIR",
    "large-v3-turbo": "DICTEE_MODELE_TURBO_DIR",
}
# Tailles qui remplacent un modèle par défaut : la ligne à écrire dans .env.
REMPLACE = {"large-v3": "DICTEE_MODELE_TURBO_DIR"}


def main() -> None:
    tailles = [ALIAS.get(t, t) for t in sys.argv[1:]] or ["base"]
    inconnues = [t for t in tailles if t not in TAILLES]
    if inconnues:
        raise SystemExit(
            f"Taille inconnue : {', '.join(inconnues)} (choisir parmi {', '.join(sorted(TAILLES))} ; "
            "recommandé : small large-v3-turbo)."
        )
    try:
        from faster_whisper.utils import download_model
    except ImportError:
        raise SystemExit("Installez d'abord la dictée : pip install -r requirements-dictee.txt") from None
    for taille in dict.fromkeys(tailles):
        cible = Path(__file__).resolve().parents[1] / "modeles" / f"whisper-{taille}"
        cible.mkdir(parents=True, exist_ok=True)
        print(f"Téléchargement du modèle {taille} dans {cible} …")
        download_model(taille, output_dir=str(cible))
        reglage = REGLAGES.get(taille)
        if taille in REMPLACE:
            print(f"Terminé. Pour l'utiliser, dans backend/.env : {REMPLACE[taille]}=modeles/whisper-{taille}")
        elif reglage:
            print(f"Terminé : lu par {reglage}=modeles/whisper-{taille} (valeur par défaut, rien à ajouter dans .env).")
        else:
            print(f"Terminé. Pour l'utiliser, dans backend/.env : DICTEE_MODELE_DIR=modeles/whisper-{taille}")
    print("Redémarrer l'API pour charger les modèles.")


if __name__ == "__main__":
    main()
