"""Import de la liste des agents d'une fiche (EQ02-148).

Le fichier ne crée personne dans la fiche : chaque ligne désigne un compte existant du module sur le territoire
du plan, par son e-mail (ou, à défaut, par son nom et son prénom). Le nom, le prénom et les numéros viennent du
compte ; le fichier apporte la fonction dans le module et la catégorie (cadre, agent de maîtrise, agent
d'exécution). Une ligne sans compte, avec nom, prénom et deux numéros, rejoint la liste des comptes à créer :
le PCF peut la télécharger et demander leur création à l'administrateur. Chaque ligne est vérifiée avant tout
enregistrement (aperçu, puis application).
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata

from app.core.exceptions import BusinessRuleError

TAILLE_MAX = 512 * 1024  # 512 Ko
LIGNES_MAX = 500
ENTETES = ["email", "nom", "prenom", "fonction", "categorie", "telephone", "telephone2"]
_ALIAS = {"e-mail": "email", "mail": "email", "courriel": "email", "prénom": "prenom", "catégorie": "categorie",
          "fonction dans le module": "fonction", "téléphone": "telephone", "telephone 1": "telephone", "téléphone 1": "telephone",
          "telephone1": "telephone", "téléphone 2": "telephone2", "telephone 2": "telephone2"}
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CATEGORIES = {"cadre": "cadre", "cadres": "cadre", "maitrise": "maitrise", "agent de maitrise": "maitrise",
               "execution": "execution", "agent d'execution": "execution", "agent d execution": "execution"}


def sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn").lower().strip()


def categorie(valeur: str) -> str | None:
    """« Agent de maîtrise » → maitrise ; vide → None (catégorie par défaut du compte) ; inconnue → ''."""
    brut = sans_accents(valeur or "")
    if not brut:
        return None
    return _CATEGORIES.get(brut, "")


def modele_csv() -> str:
    """Modèle téléchargeable : un agent qui a un compte (e-mail), un agent sans compte (nom, prénom, deux numéros)."""
    lignes = [
        ";".join(ENTETES),
        "agent.m1.elkseur@cadm.dz;;;Chef d'équipe;maitrise;;",
        ";Haddad;Amine;Secouriste;execution;0555 12 34 56;0661 12 34 56",
    ]
    return "\n".join(lignes) + "\n"


def _decoder(contenu: bytes) -> str:
    for encodage in ("utf-8-sig", "cp1252"):
        try:
            return contenu.decode(encodage)
        except UnicodeDecodeError:
            continue
    raise BusinessRuleError("Encodage du fichier non reconnu (enregistrez-le en UTF-8).")


def lire(contenu: bytes) -> tuple[list[dict], list[dict]]:
    """Lecture et contrôles de forme. Renvoie (lignes, erreurs) ; une ligne = {ligne, email, nom, prenom,
    fonction, categorie, telephone, telephone2}, une erreur = {ligne, message}. Les comptes sont vérifiés
    ensuite par le service."""
    if not contenu:
        raise BusinessRuleError("Le fichier est vide.")
    if len(contenu) > TAILLE_MAX:
        raise BusinessRuleError("Fichier trop volumineux (512 Ko au plus).")
    texte = _decoder(contenu)
    premiere = texte.splitlines()[0] if texte.splitlines() else ""
    separateur = ";" if premiere.count(";") >= premiere.count(",") else ","
    lecteur = csv.DictReader(io.StringIO(texte), delimiter=separateur)
    if lecteur.fieldnames is None:
        raise BusinessRuleError("En-têtes absents : téléchargez le modèle CSV.")
    colonnes = {f: _ALIAS.get(f.strip().lower(), f.strip().lower()) for f in lecteur.fieldnames if f}
    if "email" not in colonnes.values() and not {"nom", "prenom"} <= set(colonnes.values()):
        raise BusinessRuleError("Colonnes « email » ou « nom » et « prenom » manquantes : téléchargez le modèle CSV.")

    lignes, erreurs, vus = [], [], set()
    for numero_ligne, brut in enumerate(lecteur, start=2):
        if numero_ligne - 1 > LIGNES_MAX:
            erreurs.append({"ligne": numero_ligne, "message": f"Au-delà de {LIGNES_MAX} lignes : ignoré."})
            break
        donnees = {colonnes[k]: " ".join(str(v or "").split()) for k, v in brut.items() if k in colonnes}
        if not any(donnees.values()):
            continue
        email = donnees.get("email", "").lower()
        nom, prenom = donnees.get("nom", ""), donnees.get("prenom", "")
        if not email and not (nom and prenom):
            erreurs.append({"ligne": numero_ligne, "message": "E-mail du compte ou nom et prénom manquants."})
            continue
        if email and not _EMAIL.match(email):
            erreurs.append({"ligne": numero_ligne, "message": f"E-mail invalide : {email[:60]}."})
            continue
        cle = email or f"{sans_accents(nom)}|{sans_accents(prenom)}"
        if cle in vus:
            erreurs.append({"ligne": numero_ligne, "message": "Doublon dans le fichier."})
            continue
        cat = categorie(donnees.get("categorie", ""))
        if cat == "":
            erreurs.append({"ligne": numero_ligne, "message": "Catégorie inconnue : cadre, maitrise ou execution."})
            continue
        if len(donnees.get("fonction", "")) > 120:
            erreurs.append({"ligne": numero_ligne, "message": "Fonction trop longue (120 caractères au plus)."})
            continue
        vus.add(cle)
        lignes.append({"ligne": numero_ligne, "email": email, "nom": nom, "prenom": prenom, "fonction": donnees.get("fonction", ""),
                       "categorie": cat, "telephone": donnees.get("telephone", ""), "telephone2": donnees.get("telephone2", "")})
    return lignes, erreurs
