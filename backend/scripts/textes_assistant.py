"""Textes du guide et consignes lus par l'assistant (ai-service/textes/), refaits depuis les sources de l'application.

Après une modification du guide, des numéros utiles ou des consignes d'un type de catastrophe :
    cd backend && python scripts/textes_assistant.py            # dit ce qui a changé (code 1 si un texte est en retard)
    cd backend && python scripts/textes_assistant.py --ecrire   # refait les 6 fichiers
Il faut Node et frontend/node_modules (npm ci). Les textes de loi ne sont pas concernés : voir ai-service/textes/LISEZMOI.md.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "backend"))

from app.core.messages_ar import MESSAGES_AR  # noqa: E402
from app.seed import TYPES  # noqa: E402

DOSSIER = RACINE / "ai-service" / "textes"


def _une_ligne(texte: str) -> str:
    return re.sub(r"\s+", " ", texte).strip()


def _etape(e: dict, langue: str) -> str:
    fr = langue == "fr"
    texte = e["titre"][langue] + (" : " if fr else ": ") + e["texte"][langue]
    if e.get("ou"):
        texte += (" Où : " if fr else " أين: ") + e["ou"][langue]
    if e.get("aSavoir"):
        texte += (" À savoir : " if fr else " للعلم: ") + e["aSavoir"][langue]
    return texte


def composer(guide: dict, langue: str) -> dict[str, list[str]]:
    """{nom du fichier: lignes}. L'ordre et le nombre de lignes sont les mêmes en français et en arabe."""
    fr, suffixe = langue == "fr", "" if langue == "fr" else "_ar"
    virgule = ", " if fr else "، "
    mission, limites = ("mission", "ne fait pas") if fr else ("المهمة", "ما لا يفعله")
    moments = {cle: x[langue] for cle, x in guide["TITRES_MOMENTS"].items()}
    moments["wilaya"] = "À l'échelle de la wilaya" if fr else "على مستوى الولاية"

    def ligne(texte: str, *etiquette: str) -> str:
        return f"[{virgule.join(etiquette)}] {_une_ligne(texte)}"

    def fiche(f: dict, etapes: list[tuple[str, dict]], *qui: str) -> list[str]:
        lignes = [ligne(f["mission"][langue], *qui, mission)]
        lignes += [ligne(_etape(e, langue), *qui, moments[moment]) for moment, e in etapes]
        if f["limites"]:
            lignes.append(ligne(" ".join(x[langue] for x in f["limites"]), *qui, limites))
        return lignes

    titre = "Guide CADM" if fr else "دليل CADM"
    comptes: list[str] = []
    for r in guide["ROLES"]:
        comptes += fiche(r, [(e["moment"], e) for e in r["etapes"]], titre, r["nom"][langue])
    comptes += [ligne(f"{p['titre'][langue]}: {p['texte'][langue]}", titre, "principes" if fr else "المبادئ")
                for p in guide["PRINCIPES"] + guide["COMMUN"]]
    comptes.append(ligne(" ; ".join(f"{c['qui'][langue]} : {c['fait'][langue]}" for c in guide["CHAINE"]),
                         titre, "qui fait quoi" if fr else "من يفعل ماذا"))
    comptes += [ligne(f"{g['mot'][langue]}: {g['sens'][langue]}", titre, "glossaire" if fr else "المصطلحات")
                for g in guide["GLOSSAIRE"]]

    modules: list[str] = []
    for m in guide["modules"]:
        numero = f"module {m['numero']}" if fr else f"المقياس {m['numero']}"
        nom = guide["NOMS_MODULES"][m["numero"] - 1]["nom"][langue]
        modules.append(ligne(nom + (" : " if fr else ": ") + m["mission"][langue], titre, numero))
        for role, f in m["fiches"].items():
            etapes = [(moment, e) for moment, es in f["moments"].items() for e in es]
            modules += fiche(f, etapes, titre, numero, guide["NOMS_ROLES"][role]["nom"][langue])

    def t(texte: str) -> str:
        if fr:
            return texte
        arabe = guide["CONTENT_AR"].get(texte) or MESSAGES_AR.get(texte)
        if not arabe:
            raise SystemExit(f"Pas de traduction arabe : {texte}")
        return arabe

    consigne, numeros = ("Consignes aux citoyens", "Numéros utiles") if fr else ("إرشادات للمواطنين", "أرقام مفيدة")
    consignes = [ligne(t(texte), consigne, t(nom)) for nom, texte, *_ in TYPES.values()]
    consignes += [ligne(" ".join([t(x["intro"]), *(t(s) for s in x["steps"])]), consigne, t(x["risk"]))
                  for x in guide["consignes"]]
    for groupe in guide["numeros"]:
        for c in groupe["contacts"]:
            texte = f"{t(c['name'])} : {' / '.join(n['tel'] for n in c['numbers'])}. {t(c['role'])}"
            consignes.append(ligne(texte + (f" {t(c['note'])}" if c.get("note") else ""), numeros, t(c["name"])))
    return {f"Guide_comptes{suffixe}.txt": comptes, f"Guide_modules{suffixe}.txt": modules,
            f"Consignes_citoyens{suffixe}.txt": consignes}


def textes() -> dict[str, list[str]]:
    with tempfile.TemporaryDirectory() as dossier:
        sortie = Path(dossier) / "guide.json"
        subprocess.run(["node", str(Path(__file__).with_name("guide_en_json.mjs")), str(sortie)], check=True, timeout=120)
        guide = json.loads(sortie.read_text(encoding="utf-8"))
    return {**composer(guide, "fr"), **composer(guide, "ar")}


def en_retard(attendus: dict[str, list[str]]) -> dict[str, list[str]]:
    """{fichier: lignes attendues qui n'y sont pas encore}, pour les fichiers différents de leurs sources."""
    retard = {}
    for nom, lignes in attendus.items():
        fichier = DOSSIER / nom
        actuelles = fichier.read_text(encoding="utf-8").splitlines() if fichier.exists() else []
        if actuelles != lignes:
            retard[nom] = [x for x in lignes if x not in set(actuelles)]
    return retard


def main() -> int:
    attendus = textes()
    retard = en_retard(attendus)
    for nom, lignes in retard.items():
        print(f"{nom} : {len(lignes)} ligne(s) à refaire")
        for x in lignes[:5]:
            print("   ", x[:160])
    if not retard:
        print("Les textes de l'assistant suivent le guide.")
        return 0
    if "--ecrire" not in sys.argv[1:]:
        return 1
    for nom in retard:
        (DOSSIER / nom).write_text("\n".join(attendus[nom]) + "\n", encoding="utf-8", newline="\n")
    print("Fichiers refaits. Au prochain lancement du service IA, seuls les textes changés sont recalculés.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
