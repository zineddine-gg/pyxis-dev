"""Recherche dans les textes officiels (17/12) : loi 24-04, décret 19-59, loi 25-11 (données personnelles, texte consolidé).

Les fichiers de `textes_officiels/` portent sur chaque ligne la référence de l'article, par exemple
« [Loi 24-04, art. 69] Art. 69. — Les plans ORSEC… » (texte du Journal officiel, en-têtes de page retirés).
On renvoie les articles qui répondent le mieux à la question, mot pour mot, sans modèle d'IA : la réponse
part en moins d'une seconde et c'est le texte qui fait foi. Classement BM25 sur des mots simplifiés
(accents, pluriels), avec quelques synonymes du domaine (choix de l'application).

Texte arabe du Journal officiel (22/12) : fichiers `*_ar.txt`, même forme (« [المرسوم 19-59، المادة 43] … »).
Une question écrite en arabe cherche dans le texte arabe, les autres dans le texte français : deux index à part,
donc les réponses en français ne changent pas. La loi 25-11 n'est disponible qu'en français.
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DOSSIER = Path(__file__).parent / "textes_officiels"
LIGNE = re.compile(r"^\[((?:Loi|Décret) [\d-]+), (art\. (?:1er|\d+(?: bis(?: \d+)?)?)|visas)\]\s?(.*)$")
LIGNE_AR = re.compile(r"^\[((?:القانون|المرسوم) [\d-]+)، (المادة (?:الأولى|\d+))\]\s?(.*)$")
DONNEES_AR = re.compile(r"(?:معطيات|بيانات)\S* (?:\S+ )?(?:ال)?(?:طابع|شخصي)")
LETTRE_ARABE = re.compile(r"[\u0621-\u064a]")
MAX_ARTICLES = 3
MAX_CARACTERES = 1200

MOTS_VIDES = set(
    "les des une un le la du de et en au aux pour par sur dans avec sans que qui quoi quel quelle quels quelles "
    "est sont etre ete doit doivent faut peut peuvent selon lors lorsque leur leurs ses son sa ces cet cette "
    "plus moins tout tous toute toutes ainsi comme ont avoir fait faire dit dire dont elle elles ils lui nous vous "
    "article articles art loi decret texte textes alors donc aussi chaque quand comment combien pourquoi".split()
)

# Mot de la question -> mots qui veulent dire la même chose dans les textes (choix de l'application).
SYNONYMES = {
    "avertir": ["alerte", "informer", "information"],
    "prevenir": ["alerte", "informer", "information"],
    "aviser": ["alerte", "informer"],
    "alerter": ["alerte", "informer"],
    "citoyen": ["population", "citoyen"],
    "habitant": ["population", "citoyen"],
    "gens": ["population", "citoyen"],
    "designe": ["designe", "responsable"],
    "nomme": ["designe"],
    "responsable": ["responsable", "designe"],
    "chef": ["responsable", "direction"],
    "declencher": ["declenche"],
    "declenchement": ["declenche"],
    "evacuer": ["evacuation"],
    "phase": ["phase"],
    "etape": ["phase"],
    "module": ["module"],
    "approuve": ["approuve", "approbation"],
    "valide": ["approuve", "approbation"],
    "donnee": ["donnee", "caractere", "personnel"],
    "personnelle": ["caractere", "personnel"],
    "garder": ["conservation", "conserve"],
    "conserver": ["conservation", "conserve"],
    "temps": ["duree"],
    "duree": ["duree"],
}


MOTS_VIDES_AR = set(
    "من في على الى عن مع هل ما ماذا هي هو هم هذا هذه ذلك تلك التي الذي الذين كل اي ايه كم كيف متى اين لماذا عند عندما "
    "بعد قبل او ان انه انها كان كانت يكون تكون يجب يمكن قد لا لم لن حسب حيث بين ضمن اطار خلال اثناء وقوع "
    "بموجب المتعلق المتعلقه القانون قانون المرسوم مرسوم الماده ماده مواد النص نصوص يقول تقول ينص تنص اعلاه ياتي "
    "الاتيه لاسيما غير ايضا بها به له لها فيها فيه منها عليه عليها نحن انا انت سنه حاله".split()
)

# Même idée que SYNONYMES : mot de la question -> mots du texte arabe (choix de l'application).
SYNONYMES_AR = {
    "تحذير": ["الإنذار", "إعلام"],
    "تنبيه": ["الإنذار", "إعلام"],
    "إبلاغ": ["الإنذار", "إعلام", "يعلم"],
    "إخبار": ["الإنذار", "إعلام"],
    "إنذار": ["الإنذار", "إعلام"],
    "إعلام": ["إعلام", "الإنذار"],
    "المواطنين": ["السكان"],
    "الناس": ["المواطنين", "السكان"],
    "السكان": ["المواطنين"],
    "وحدة": ["مقياس"],
    "وحدات": ["مقاييس"],
    "مقاييس": ["مقياس"],
    "مقياس": ["مقاييس"],
    "مدير": ["مسؤولي", "إدارة"],
    "رئيس": ["يرأس"],
    "يترأس": ["يرأس"],
    "يعين": ["يعيّن", "مسؤولي"],
    "تعيين": ["يعيّن", "مسؤولي"],
    "مسؤول": ["مسؤولي", "يعيّن"],
    "مسؤولو": ["مسؤولي", "يعيّن"],
    "يفعل": ["يطلق", "إطلاق"],
    "تفعيل": ["يطلق", "إطلاق"],
    "إطلاق": ["يطلق"],
    "يطلق": ["إطلاق"],
    "يعلن": ["يطلق"],
    "الموافقة": ["يصادق"],
    "يوافق": ["يصادق"],
    "المصادقة": ["يصادق"],
    "يعتمد": ["يصادق"],
    "تأشيرة": ["يؤشر"],
    "التأشير": ["يؤشر"],
    "مراجعة": ["مراجعة", "تحيين"],
    "يراجع": ["مراجعة", "تحيين"],
    "تحديث": ["تحيين", "مراجعة"],
    "سنوات": ["سنتين"],
    "مرحلة": ["مرحلتين", "مراحل"],
    "مراحل": ["مرحلتين", "مرحلة"],
    "تمرين": ["محاكاة"],
    "تمارين": ["محاكاة"],
    "مناورة": ["محاكاة"],
    "إيواء": ["الإسكان", "الإيواء", "المؤقت"],
    "ملاجئ": ["الإسكان", "الإيواء"],
    "الضحايا": ["المنكوبين"],
    "المتضررين": ["المنكوبين"],
    "نفسي": ["النفسي"],
    "مصادرة": ["تسخير"],
    "رفع": ["رفع", "تقرير"],
    "عقوبة": ["يعاقب", "الحبس", "غرامة"],
    "عقوبات": ["يعاقب", "الحبس", "غرامة"],
    "أنواع": ["أخطار"],
    "أورسك": ["تنظيم", "النجدة"],
}


@dataclass(frozen=True)
class Article:
    reference: str
    article: str
    texte: str
    mots: tuple[str, ...]


_LETTRES_AR = str.maketrans("أإآىة٠١٢٣٤٥٦٧٨٩", "اااي" + "ه" + "0123456789")


def en_arabe(texte: str) -> bool:
    """Question écrite en arabe (« ما هو مخطط ORSEC » en est une)."""
    arabes = len(LETTRE_ARABE.findall(texte))
    return arabes >= 3 and arabes >= len(re.findall(r"[A-Za-zÀ-ÿ]", texte))


def _simple_ar(texte: str) -> str:
    """Voyelles et tatweel retirés, formes de alif, ya et ta marbouta réunies, chiffres arabes en 0-9."""
    texte = unicodedata.normalize("NFKC", texte).lower()
    texte = re.sub(r"[\u064b-\u0652\u0670\u0640]", "", texte)
    texte = texte.translate(_LETTRES_AR)
    texte = re.sub(r"\borsec\b", " تنظيم النجده ", texte)
    return re.sub(r"[^\u0621-\u064a0-9]+", " ", texte)


def _racine_ar(mot: str) -> str:
    """Racine légère : article et particules devant (وال، بال، لل، ال…), terminaisons courantes derrière."""
    for debut in ("وال", "بال", "كال", "فال", "ولل", "لل", "ال"):
        if mot.startswith(debut) and len(mot) - len(debut) >= 3:
            mot = mot[len(debut) :]
            break
    else:
        if mot.startswith("و") and len(mot) >= 5:
            mot = mot[1:]
    for fin in ("ها", "ات", "ون", "ين", "ان", "يه", "ه", "ي", "ا"):
        if mot.endswith(fin) and len(mot) - len(fin) >= 3:
            return mot[: -len(fin)]
    return mot


@lru_cache(maxsize=1)
def _vides_ar() -> frozenset[str]:
    return frozenset(m for mot in MOTS_VIDES_AR for m in _simple_ar(mot).split())


def _mots_ar(texte: str) -> list[str]:
    return [_racine_ar(m) for m in _simple_ar(texte).split() if len(m) >= 3 and m not in _vides_ar()]


def _simple(texte: str) -> str:
    texte = unicodedata.normalize("NFD", texte.lower())
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", texte)


def _racine(mot: str) -> str:
    """Racine grossière : « désignés », « désigne », « désignation » donnent tous « design »."""
    for fin in ("s", "x"):
        if len(mot) > 4 and mot.endswith(fin):
            mot = mot[:-1]
            break
    for fin in ("ements", "ement", "ations", "ation", "ees", "ee", "es", "e"):
        if len(mot) > len(fin) + 3 and mot.endswith(fin):
            return mot[: -len(fin)]
    return mot


def _mots(texte: str) -> list[str]:
    return [_racine(m) for m in _simple(texte).split() if len(m) >= 3 and m not in MOTS_VIDES]


@lru_cache(maxsize=2)
def articles(langue: str = "fr") -> tuple[Article, ...]:
    motif, mots = (LIGNE_AR, _mots_ar) if langue == "ar" else (LIGNE, _mots)
    groupes: dict[tuple[str, str], list[str]] = {}
    for fichier in sorted(DOSSIER.glob("*.txt")):
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            m = motif.match(ligne.strip())
            if not m or m.group(2) == "visas" or not m.group(3).strip():
                continue
            groupes.setdefault((m.group(1), m.group(2)), []).append(m.group(3).strip())
    return tuple(Article(ref, art, "\n".join(lignes), tuple(mots(" ".join(lignes)))) for (ref, art), lignes in groupes.items())


@lru_cache(maxsize=2)
def _synonymes(langue: str = "fr") -> dict[str, list[str]]:
    if langue == "ar":
        return {_mots_ar(cle)[0]: [m for mot in mots for m in _mots_ar(mot)] for cle, mots in SYNONYMES_AR.items()}
    return {_racine(cle): [_racine(m) for m in mots] for cle, mots in SYNONYMES.items()}


@lru_cache(maxsize=2)
def _index(langue: str = "fr") -> tuple[dict[str, float], float]:
    tous = articles(langue)
    df: dict[str, int] = {}
    for a in tous:
        for m in set(a.mots):
            df[m] = df.get(m, 0) + 1
    n = len(tous)
    idf = {m: math.log(1 + (n - d + 0.5) / (d + 0.5)) for m, d in df.items()}
    moyenne = sum(len(a.mots) for a in tous) / max(n, 1)
    return idf, moyenne


def _reference_demandee(question: str) -> tuple[str | None, str | None]:
    simple = _simple(question)
    ref = None
    for nom, motif in (("Loi 24-04", r"24 04"), ("Décret 19-59", r"19 59"), ("Loi 25-11", r"25 11")):
        if re.search(rf"\b{motif}\b", simple):
            ref = nom
    m = re.search(r"\b(?:article|art)\s+(\d+(?: bis(?: \d+)?)?|1er)\b", simple)
    return ref, (f"art. {m.group(1)}" if m else None)


def _reference_demandee_ar(question: str) -> tuple[str | None, str | None]:
    simple = _simple_ar(question)
    ref = None
    for nom, motif in (("القانون 24-04", r"24 04|04 24"), ("المرسوم 19-59", r"19 59|59 19")):
        if re.search(rf"\b(?:{motif})\b", simple):
            ref = nom
    m = re.search(r"\b(?:ال)?ماده (\d+|الاولي)\b", simple)
    if not m:
        return ref, None
    return ref, "المادة الأولى" if m.group(1) in ("1", "الاولي") else f"المادة {m.group(1)}"


def chercher(question: str, limite: int = MAX_ARTICLES) -> list[dict]:
    """Articles des textes officiels qui répondent le mieux à la question (aucun si rien ne correspond)."""
    langue = "ar" if en_arabe(question) else "fr"
    tous = articles(langue)
    if not tous or not question.strip():
        return []
    if langue == "ar" and DONNEES_AR.search(_simple_ar(question)):
        return []  # loi 25-11 : pas encore de texte arabe, mieux vaut rien qu'un article sans rapport
    decouper = _mots_ar if langue == "ar" else _mots
    ref_demandee, art_demande = (_reference_demandee_ar if langue == "ar" else _reference_demandee)(question)
    if ref_demandee and art_demande:
        exact = [a for a in tous if a.reference == ref_demandee and a.article == art_demande]
        if exact:
            return [_sortie(exact[0])]
    # Loi 25-11 (données personnelles) : seulement quand la question en parle, sinon elle brouille les réponses.
    if langue == "fr" and ref_demandee != "Loi 25-11" and not re.search(r"\b(donnee|personnel|prive|confidentialite|consentement)", _simple(question)):
        tous = tuple(a for a in tous if a.reference != "Loi 25-11")
    idf, moyenne = _index(langue)
    poids: dict[str, float] = {}
    for mot in decouper(question):
        poids[mot] = max(poids.get(mot, 0), 1.0)
        for r in _synonymes(langue).get(mot, []):
            poids[r] = max(poids.get(r, 0), 0.7)
    if not poids:
        return []
    notes = []
    for a in tous:
        compte: dict[str, int] = {}
        for m in a.mots:
            if m in poids:
                compte[m] = compte.get(m, 0) + 1
        if not compte:
            continue
        note = 0.0
        for m, tf in compte.items():
            note += poids[m] * idf.get(m, 0) * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * len(a.mots) / moyenne))
        # La première phrase dit de quoi parle l'article : ses mots comptent plus que ceux du détail.
        ouverture = set(decouper(a.texte.split("\n")[0][:260]))
        note += sum(poids[m] * idf.get(m, 0) for m in compte if m in ouverture)
        if ref_demandee and a.reference == ref_demandee:
            note *= 1.5
        notes.append((note, a))
    notes.sort(key=lambda x: -x[0])
    if not notes:
        return []
    seuil = notes[0][0] * 0.45
    return [_sortie(a) for note, a in notes[:limite] if note >= seuil]


def _sortie(a: Article) -> dict:
    texte = a.texte
    coupe = len(texte) > MAX_CARACTERES
    if coupe:
        texte = texte[:MAX_CARACTERES].rstrip() + " …"
    langue = "ar" if a.article.startswith("المادة") else "fr"
    return {"reference": a.reference, "article": a.article, "texte": texte, "complet": not coupe, "langue": langue}
