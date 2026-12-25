"""Textes de référence de l'assistant (25/12) : lois, guide de l'application et consignes, en français et en arabe.

- Un article de loi, ou une étape du guide, est toujours donné ENTIER au modèle (avant : des morceaux de 900 caractères
  coupés au milieu d'un article). Un texte du guide trop long garde les étapes qui répondent à la question.
- Le sens (bge-m3) et les mots (BM25) sont réunis en une seule note ; une question en arabe lit les textes arabes.
- Le compte de la personne et son module comptent : le PCO du module 5 et le citoyen ne lisent pas les mêmes étapes.

Mesuré sur la station avec le même modèle : 223 bonnes réponses sur 249, contre 103 avec l'ancienne recherche. Les
poids ci-dessous ont été réglés sur les questions d'entraînement, jamais sur celles du test.

Seul l'assistant s'en sert. Les scénarios, les actions et les comptes rendus gardent la recherche de `store.py`, qui
sert aussi de secours tant que l'index n'est pas prêt. Rien n'est écrit dans la base : l'index vit en mémoire, et ses
vecteurs sont gardés dans un fichier (INDEX_DIR) pour ne pas être recalculés à chaque démarrage.
"""
from __future__ import annotations

import hashlib
import logging
import math
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from app.core.config import EMBED_MODEL, INDEX_DIR, TEXTES_BUDGET, TEXTES_DIR, TEXTES_RECHERCHE
from app.rag.embeddings import embed, embed_many
from app.rag.mots import en_arabe, mots_ar, mots_fr, reference_ar, reference_fr, sans_accents, synonymes

log = logging.getLogger("cadm.textes")

FICHIERS = ("Decret_19-59", "Loi_24-04", "Loi_25-11", "Guide_comptes", "Guide_modules", "Consignes_citoyens")
LIGNE = re.compile(r"^\[([^\]]+)\]\s*(.*)$")
MAX_MORCEAU = 900  # un long article est cherché par morceaux, mais rendu entier
MAX_TEXTE = 2600
MAX_FAMILLE = 7  # au plus 7 articles de loi, ou 7 passages du guide
MAX_DEPOTS, DEPOT_PROCHE = 3, 0.55

# Compte de l'application -> nom dans le guide. Les autres comptes (administrateur…) n'ont ni bonus ni malus.
COMPTES = {
    "citoyen": "Citoyen", "president_apc": "Président de l'APC", "wali": "Wali", "secretaire_general": "Secrétaire général",
    "ministre": "Ministre",
}
COMPTES_MODULE = {"agent_module": "Agent", "responsable_module": "PCO", "directeur_module": "PCF"}
REPRESENTANT = "Représentant de l'autorité"
# Ce que lit le modèle sur la personne : (français, arabe).
TITRES = {
    "citoyen": ("Citoyen", "مواطن"),
    "president_apc": ("Président de l'APC (maire)", "رئيس المجلس الشعبي البلدي"),
    "wali": ("Wali", "الوالي"),
    "secretaire_general": ("Secrétaire général", "الأمين العام"),
    "ministre": ("Ministre", "الوزير"),
    "agent_module": ("Agent du module {m}", "عون في المقياس {m}"),
    "responsable_module": ("PCO du module {m}", "PCO في المقياس {m}"),
    "directeur_module": ("PCF du module {m}", "PCF في المقياس {m}"),
}
TITRE_REPRESENTANT = ("Représentant de l'autorité", "ممثل السلطة")

# Nom montré sous la réponse, à la place du nom du fichier.
NOMS = {
    "Decret_19-59": ("Décret 19-59", "المرسوم 19-59"),
    "Loi_24-04": ("Loi 24-04", "القانون 24-04"),
    "Loi_25-11": ("Loi 25-11", "Loi 25-11"),
    "Guide_comptes": ("Guide CADM", "دليل CADM"),
    "Guide_modules": ("Guide CADM", "دليل CADM"),
    "Consignes_citoyens": ("Consignes et numéros utiles", "الإرشادات والأرقام المفيدة"),
}


@dataclass(frozen=True)
class Poids:
    mots: float = 0.2
    module_nomme: float = 0.06
    mon_module: float = 0.06
    metier: float = 0.08
    autre_module: float = -0.12
    mon_role: float = 0.05
    autre_role: float = -0.08
    mon_compte: float = 0.1
    autre_compte: float = -0.15
    consignes: float = 0.1
    interdit: float = 0.1
    loi: float = 0.06
    texte_nomme: float = 0.05


POIDS = Poids()

# « Est-ce que je peux… », « c'est à moi de… » : la fiche « ne fait pas » du compte passe devant.
PEUT = re.compile(
    r"\b(je|j|on|moi|nous)\b.*\b(peux|peut|dois|doit|moi)\b|c.est (a )?moi|a moi de|\bmoi.meme|^هل|يمكنني|يحق لي", re.I)
MODULE_NOMME = re.compile(r"(?:module|mod\.?|المقياس|مقياس)\s*(?:رقم\s*)?(?:n[°o]\s*)?(\d{1,2})\b")
# Un module nommé par son métier plutôt que par son numéro.
METIERS = {n: re.compile(motif) for n, motif in {
    1: r"protection civile|pompier|الحماية المدنية",
    2: r"\bpolice|securite|gendarm|barrage|الامن|الحاجز",
    3: r"\bsante\b|hopita|medec|infirm|الصحة|المستشفى",
    4: r"communiqu|module com\b|journalist|الاتصال|البيان",
    5: r"solidarit|ravitaill|denree|التضامن|التموين",
    6: r"energie|electricite|\bgaz\b|الطاقة|الكهرباء|الغاز",
    7: r"hebergement|\babris?\b|الايواء",
    8: r"travaux publics|decombre|pelle mecanique|الاشغال|الانقاض",
    9: r"\beau\b|citerne|الماء",
    10: r"materiels|inventaire|requisition|العتاد|تسخير",
    11: r"telecom|\bradios?\b|antenne|reseau telephon|الهاتف|الراديو",
    12: r"\bbus\b|transport|chauffeur|حافلة|النقل",
    13: r"expertise|degats|fissure|الاضرار|الخبرة",
}.items()}
# Le texte nommé, ou reconnu à ses mots.
TEXTES_NOMMES = (
    ("Loi 25-11", re.compile(
        r"25.?11|18.?07|donnees? (perso|a caractere)|vie privee|autorite nationale|anpdp|\bgps\b|fichier|fuite de donn|"
        r"cle usb|(mes|ses|leurs|des) (infos|donnees)|infos? de sante|numeros? des gens|liste des (sinistres|habitants|"
        r"victimes)|consentement|معطيات|البيانات|الخصوصية")),
    ("Loi 24-04", re.compile(r"24.?04|\bla loi\b|القانون")),
    ("Décret 19-59", re.compile(r"19.?59|\bdecret\b|المرسوم")),
)


@dataclass
class Texte:
    """Un article de loi entier, ou une étape du guide avec toutes ses lignes."""

    etiquette: str  # en français, la même dans les deux langues
    affichee: str
    fichier: str
    lignes: list[str]
    n: int = 0

    @property
    def loi(self) -> bool:
        return self.etiquette.startswith(("Décret", "Loi"))

    def contenu(self, sens: np.ndarray | None = None) -> str:
        """Le texte entier. Trop long : pour le guide, les étapes les plus proches de la question (`sens`, une note par
        ligne), dans leur ordre ; pour un article de loi, son début."""
        lignes = [f"[{self.affichee}] {x}" for x in self.lignes]
        t = "\n".join(lignes)
        if len(t) <= MAX_TEXTE:
            return t
        if not self.loi and sens is not None:
            gardees, taille = [], 0
            for i in np.argsort(-sens):
                if taille + len(lignes[i]) < MAX_TEXTE:
                    gardees.append(int(i))
                    taille += len(lignes[i]) + 1
            if gardees:
                return "\n".join(lignes[i] for i in sorted(gardees))
        return t[:MAX_TEXTE].rsplit(" ", 1)[0] + " …"

    def morceaux(self) -> list[str]:
        """Ce qu'on compare à la question : le guide ligne par ligne, un long article par morceaux."""
        if not self.loi:
            return [f"{self.affichee} : {x}" for x in self.lignes]
        sortie, tampon = [], ""
        for x in self.lignes:
            if tampon and len(tampon) + len(x) > MAX_MORCEAU:
                sortie.append(tampon)
                tampon = ""
            tampon = f"{tampon} {x}".strip()
        return [f"{self.affichee} : {x}" for x in [*sortie, tampon]]


def _lignes(chemin: Path) -> list[tuple[str, str]]:
    trouvees = (LIGNE.match(x) for x in chemin.read_text(encoding="utf-8").splitlines() if x.strip())
    return [(m[1], m[2].strip()) for m in trouvees if m and m[2].strip()]


def charger(dossier: Path) -> dict[str, list[Texte]]:
    """Textes par langue. Un fichier `x_ar.txt` a les mêmes lignes que `x.txt` (guide) ou les mêmes articles (lois)."""
    textes: dict[str, list[Texte]] = {"fr": [], "ar": []}
    for nom in FICHIERS:
        francais = _lignes(dossier / f"{nom}.txt")
        for langue, suffixe in (("fr", ""), ("ar", "_ar")):
            chemin = dossier / f"{nom}{suffixe}.txt"
            if not chemin.exists():
                continue  # loi 25-11 : pas encore de texte arabe
            lignes = _lignes(chemin)
            groupes: dict[str, Texte] = {}
            if nom.startswith(("Decret", "Loi")):
                for affichee, contenu in lignes:
                    if "visas" in affichee or "التأشيرات" in affichee:
                        continue
                    etiquette = affichee
                    if langue == "ar":
                        numero = re.search(r"(\d+)$", affichee)
                        etiquette = f"{NOMS[nom][0]}, art. {numero[1] if numero else '1er'}"
                    groupes.setdefault(affichee, Texte(etiquette, affichee, chemin.name, [])).lignes.append(contenu)
            else:
                if len(francais) != len(lignes):
                    raise ValueError(f"{chemin.name} : {len(lignes)} lignes au lieu de {len(francais)}")
                for (affichee, contenu), (etiquette, _) in zip(lignes, francais):
                    groupes.setdefault(etiquette, Texte(etiquette, affichee, chemin.name, [])).lignes.append(contenu)
            textes[langue].extend(groupes.values())
    for liste in textes.values():
        for i, t in enumerate(liste):
            t.n = i
    return textes


class Vecteurs:
    """Vecteurs des textes, gardés dans un fichier : seuls les textes changés sont recalculés."""

    def __init__(self, chemin: Path):
        self.chemin, self.connus = chemin, {}
        if chemin.exists():
            try:
                with np.load(chemin) as d:
                    self.connus = dict(zip(d["cles"].tolist(), d["vecteurs"]))
            except Exception as exc:  # fichier coupé ou d'un autre format : on recalcule
                log.warning("Vecteurs illisibles (%s), recalcul : %s", chemin, exc)

    @staticmethod
    def cle(texte: str) -> str:
        return hashlib.sha1(f"{EMBED_MODEL}\n{texte}".encode()).hexdigest()

    def lire(self, textes: list[str]) -> np.ndarray:
        manque = [t for t in dict.fromkeys(textes) if self.cle(t) not in self.connus]
        if manque:
            for t, v in zip(manque, embed_many(manque)):
                self.connus[self.cle(t)] = normer(v)
        return np.stack([self.connus[self.cle(t)] for t in textes])

    def garder(self, textes: list[str]) -> None:
        """Écrit seulement les vecteurs utiles, d'un coup (jamais un fichier à moitié écrit)."""
        utiles = {k: self.connus[k] for k in {self.cle(t) for t in textes}}
        try:
            self.chemin.parent.mkdir(parents=True, exist_ok=True)
            provisoire = self.chemin.with_suffix(".tmp.npz")
            np.savez_compressed(provisoire, cles=np.array(list(utiles)), vecteurs=np.stack(list(utiles.values())))
            provisoire.replace(self.chemin)
        except OSError as exc:
            log.warning("Vecteurs non gardés (%s) : ils seront recalculés au prochain démarrage.", exc)


def normer(vecteur) -> np.ndarray:
    v = np.asarray(vecteur, dtype=np.float32)
    return v / max(float(np.linalg.norm(v)), 1e-9)


@dataclass
class IndexLangue:
    textes: list[Texte]
    de: np.ndarray  # morceau -> texte
    vecteurs: np.ndarray
    documents: list[tuple[int, dict[str, int], int]]  # texte, mots comptés, longueur
    moyenne: float
    idf: dict[str, float] = field(default_factory=dict)


class Index:
    def __init__(self, dossier: Path, vecteurs: Vecteurs):
        self.langues: dict[str, IndexLangue] = {}
        tous: list[str] = []
        for langue, textes in charger(dossier).items():
            morceaux = [(i, m) for i, t in enumerate(textes) for m in t.morceaux()]
            decouper = mots_ar if langue == "ar" else mots_fr
            documents, presence = [], {}
            for i, t in enumerate(textes):
                for contenu in ([" ".join(t.lignes)] if t.loi else t.lignes):
                    mots = decouper(f"{t.affichee} {contenu}")
                    compte: dict[str, int] = {}
                    for m in mots:
                        compte[m] = compte.get(m, 0) + 1
                    for m in compte:
                        presence[m] = presence.get(m, 0) + 1
                    documents.append((i, compte, len(mots)))
            n = len(documents)
            self.langues[langue] = IndexLangue(
                textes=textes, de=np.array([i for i, _ in morceaux]), vecteurs=vecteurs.lire([m for _, m in morceaux]),
                documents=documents, moyenne=sum(d[2] for d in documents) / max(n, 1),
                idf={m: math.log(1 + (n - d + 0.5) / (d + 0.5)) for m, d in presence.items()})
            tous += [m for _, m in morceaux]
        vecteurs.garder(tous)

    @staticmethod
    def _sens(proches: np.ndarray, index: IndexLangue) -> np.ndarray:
        note = np.full(len(index.textes), -1.0)
        np.maximum.at(note, index.de, proches)
        return note

    def _mots(self, question: str, langue: str, index: IndexLangue) -> np.ndarray:
        poids: dict[str, float] = {}
        for mot in (mots_ar if langue == "ar" else mots_fr)(question):
            poids[mot] = 1.0
            for proche in synonymes(langue).get(mot, []):
                poids[proche] = max(poids.get(proche, 0), 0.6)
        note = np.zeros(len(index.textes))
        for i, compte, longueur in index.documents:
            s = 0.0
            for mot, p in poids.items():
                if tf := compte.get(mot):
                    s += p * index.idf[mot] * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * longueur / index.moyenne))
            note[i] = max(note[i], s)
        return note / max(note.max(initial=0), 1e-6)

    def chercher(self, question: str, k: int, role: str | None = None, module: int | None = None,
                 representant: bool = False, vecteur=None) -> list[dict]:
        """Textes qui répondent le mieux, entiers, dans la limite du budget. `module` est celui du compte."""
        langue = "ar" if en_arabe(question) else "fr"
        index, p = self.langues[langue], POIDS
        proches = index.vecteurs @ normer(embed(question) if vecteur is None else vecteur)  # une note par morceau
        note = self._sens(proches, index)
        note = note + p.mots * self._mots(question, langue, index)
        simple = sans_accents(question)
        nomme = MODULE_NOMME.search(question.lower())
        nommes = {int(nomme[1])} if nomme else set()
        metiers = {n for n, motif in METIERS.items() if motif.search(simple)}
        texte_nomme = next((t for t, motif in TEXTES_NOMMES if motif.search(simple)), None)
        peut = bool(PEUT.search(simple))
        mon_nom = REPRESENTANT if representant else COMPTES.get(role)
        mon_role = None if representant else COMPTES_MODULE.get(role)
        connu = bool(mon_nom or mon_role)
        for i, t in enumerate(index.textes):
            e = t.etiquette
            if t.loi:
                note[i] += p.loi + (p.texte_nomme if texte_nomme and e.startswith(texte_nomme) else 0)
                continue
            mien = False
            if m := re.match(r"Guide CADM, module (\d+)(?:, (\w+))?", e):
                n = int(m[1])
                mien = n == module and mon_role is not None
                if n in nommes:
                    note[i] += p.module_nomme
                elif n in metiers:
                    note[i] += p.metier
                elif n == module:
                    note[i] += p.mon_module
                elif module or nommes or metiers or mon_nom:
                    note[i] += p.autre_module
                if mon_role and m[2]:
                    note[i] += p.mon_role if m[2] == mon_role else p.autre_role
            elif e.startswith("Guide CADM") and mon_nom and mon_nom in e:
                note[i] += p.mon_compte
                mien = True
            elif re.match(r"Guide CADM, .+, ", e) and connu:
                note[i] += p.autre_compte
            elif role == "citoyen" and e.startswith(("Consignes", "Numéros")):
                note[i] += p.consignes
            if mien and peut and e.endswith("ne fait pas"):
                note[i] += p.interdit

        ordre = [int(i) for i in np.argsort(-note)]
        ref, article = (reference_ar if langue == "ar" else reference_fr)(question)
        if ref and article:  # « article 43 du décret 19-59 » : il passe devant
            ordre = [t.n for t in index.textes if t.affichee in (f"{ref}, {article}", f"{ref}، {article}")] + ordre
        sortie, pris, vus, taille, familles = [], set(), set(), 0, {True: 0, False: 0}
        jumeaux: set[str] = set()
        for i in ordre:
            t = index.textes[i]
            contenu, corps = t.contenu(proches[index.de == i]), " ".join(t.lignes)
            # La même étape existe dans plusieurs modules : une seule suffit.
            jumeau = re.sub(r"module \d+", "module", t.etiquette) if "module" in t.etiquette else None
            if i in pris or corps in vus or familles[t.loi] >= min(MAX_FAMILLE, k) or jumeau in jumeaux:
                continue
            if sortie and taille + len(contenu) > TEXTES_BUDGET:
                break
            pris.add(i)
            vus.add(corps)
            if jumeau:
                jumeaux.add(jumeau)
            familles[t.loi] += 1
            taille += len(contenu)
            base = t.fichier.removesuffix(".txt").removesuffix("_ar")
            sortie.append({"source": t.fichier, "chunk_index": t.n, "section": None, "content": contenu,
                           "etiquette": t.etiquette, "nom": NOMS[base][langue == "ar"], "distance": 1 - float(note[i])})
            if len(sortie) >= k:
                break
        return sortie


# --- Index du service ----------------------------------------------------------------------------------------------
_index: Index | None = None
_verrou = threading.Lock()


def etat() -> str:
    if not TEXTES_RECHERCHE:
        return "coupé"
    return "prêt" if _index is not None else "en préparation"


def preparer() -> None:
    global _index
    with _verrou:
        if _index is None:
            debut = time.monotonic()
            _index = Index(TEXTES_DIR, Vecteurs(INDEX_DIR / "textes_vecteurs.npz"))
            log.info("Textes de l'assistant prêts : %s en %.0f s.", {l: len(i.textes) for l, i in _index.langues.items()},
                     time.monotonic() - debut)


def demarrer(attente: float = 30.0) -> threading.Thread | None:
    """Prépare l'index en arrière-plan : le service répond tout de suite, avec l'ancienne recherche en attendant."""
    if not TEXTES_RECHERCHE:
        return None

    def boucle() -> None:
        while _index is None:
            try:
                preparer()
            except Exception as exc:  # Ollama pas encore lancé, modèle absent… : on réessaie
                log.warning("Textes de l'assistant pas encore prêts : %s", exc)
                time.sleep(attente)

    fil = threading.Thread(target=boucle, name="textes-cadm", daemon=True)
    fil.start()
    return fil


def chercher(question: str, k: int, role: str | None = None, module: int | None = None,
             representant: bool = False) -> list[dict] | None:
    """None si l'index n'est pas prêt (l'appelant garde alors l'ancienne recherche)."""
    if not TEXTES_RECHERCHE or _index is None:
        return None
    return _index.chercher(question, k, role, module, representant)


def reunir(textes: list[dict], depots: list[dict], k: int) -> list[dict]:
    """Ajoute les documents déposés par le compte. Ceux qui répondent vraiment à la question passent devant ; sinon le
    meilleur est donné à la fin (l'écran coche tous les documents : une case cochée ne veut pas dire « lis celui-ci »)."""
    proches = [d for d in depots if (d.get("distance") or 0) <= DEPOT_PROCHE][:MAX_DEPOTS]
    autres = [] if proches else depots[:1]
    place = TEXTES_BUDGET - sum(len(d["content"]) for d in proches + autres)
    gardes, taille = [], 0
    for t in textes[: max(1, k - len(proches) - len(autres))]:
        taille += len(t["content"])
        if gardes and taille > place:
            break
        gardes.append(t)
    return proches + gardes + autres


def limiter(extraits: list[dict]) -> list[dict]:
    """Garde les premiers extraits, dans la limite du budget (question de suivi : deux recherches réunies)."""
    sortie, taille = [], 0
    for e in extraits:
        taille += len(e["content"])
        if sortie and taille > TEXTES_BUDGET:
            break
        sortie.append(e)
    return sortie


def avec_compte(question: str, role: str | None, module: int | None, representant: bool = False) -> str:
    """La question, suivie de qui la pose (le serveur connaît toujours le compte ; aucun nom n'est donné)."""
    titres = TITRE_REPRESENTANT if representant else TITRES.get(role or "")
    if titres is None or ("{m}" in titres[0] and module is None):
        return question
    ar = bool(re.search("[\u0600-\u06ff]", question))
    return f"{question}\n({'صاحب السؤال' if ar else 'Question posée par'} : {titres[ar].format(m=module)})"
