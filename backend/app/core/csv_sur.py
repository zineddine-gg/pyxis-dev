"""Suite 12, tâche 97 (audit de sécurité) : cellules de fichiers CSV sans formule.

Un texte saisi qui commence par « = », « + », « - », « @ », une tabulation ou un retour chariot est lu comme une
formule par Excel ou LibreOffice à l'ouverture du fichier (injection de formule, OWASP « CSV injection ») : une
apostrophe est ajoutée devant, il s'affiche alors tel quel. À utiliser pour les textes saisis (noms, fonctions…),
pas pour les nombres écrits par le serveur.
"""

DEBUTS_FORMULE = ("=", "+", "-", "@", "\t", "\r")


def cellule(valeur: object) -> object:
    if isinstance(valeur, str) and valeur.startswith(DEBUTS_FORMULE):
        return "'" + valeur
    return valeur
