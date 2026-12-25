"""Mots simplifiés pour la recherche de l'assistant (français et arabe) : accents, pluriels, terminaisons, synonymes.

Même découpage que `backend/app/modules/assistant_ia/textes_officiels.py` (les deux services sont installés à part),
avec en plus quelques mots des gens qui ne sont pas ceux des textes. Synonymes : choix de l'application.
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

LETTRE_ARABE = re.compile(r"[\u0621-\u064a]")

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
    # Mots des gens, ajoutés le 25/12 (réglés sur les questions d'entraînement, jamais sur celles du test).
    "exercice": ["simulation", "exercice"],
    "ppi": ["particulier", "intervention"],
    "pii": ["interne", "intervention"],
    "conge": ["indisponible"],
    "malade": ["indisponible"],
    "remplacer": ["representant", "suppleant"],
    "statistiques": ["chiffres", "indicateurs"],
    "infos": ["donnees"],
    "amende": ["puni", "peine"],
    "prison": ["emprisonnement", "puni"],
    "contester": ["recours"],
    "perdu": ["perte", "violation"],
    "volontaire": ["benevole", "requisition"],
    "combien": ["delai", "nombre"],
    "loger": ["hebergement"],
    "manger": ["alimentaire", "vivres"],
    "nourriture": ["alimentaire", "vivres"],
    "camion": ["vehicule", "moyens"],
    "ecole": ["education", "scolaire"],
    "assurance": ["assurance", "indemnisation"],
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
    "تمرين": ["محاكاة", "تمرين"],
    "تمارين": ["محاكاة", "تمارين"],
    "الأكل": ["الغذائية", "التموين"],
    "غرامة": ["يعاقب", "عقوبة"],
    "السجن": ["بالحبس", "يعاقب"],
}

_LETTRES_AR = str.maketrans("أإآىة٠١٢٣٤٥٦٧٨٩", "اااي" + "ه" + "0123456789")


def sans_accents(texte: str) -> str:
    """Minuscules sans accents, dans les deux écritures (« أ » devient « ا »)."""
    texte = unicodedata.normalize("NFKD", texte.lower())
    return "".join(c for c in texte if not unicodedata.combining(c))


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


def mots_ar(texte: str) -> list[str]:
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


def mots_fr(texte: str) -> list[str]:
    return [_racine(m) for m in _simple(texte).split() if len(m) >= 3 and m not in MOTS_VIDES]


@lru_cache(maxsize=2)
def synonymes(langue: str = "fr") -> dict[str, list[str]]:
    if langue == "ar":
        return {mots_ar(cle)[0]: [m for mot in mots for m in mots_ar(mot)] for cle, mots in SYNONYMES_AR.items()}
    return {_racine(cle): [_racine(m) for m in mots] for cle, mots in SYNONYMES.items()}


def reference_fr(question: str) -> tuple[str | None, str | None]:
    simple = _simple(question)
    ref = None
    for nom, motif in (("Loi 24-04", r"24 04"), ("Décret 19-59", r"19 59"), ("Loi 25-11", r"25 11")):
        if re.search(rf"\b{motif}\b", simple):
            ref = nom
    m = re.search(r"\b(?:article|art)\s+(\d+(?: bis(?: \d+)?)?|1er)\b", simple)
    return ref, (f"art. {m.group(1)}" if m else None)


def reference_ar(question: str) -> tuple[str | None, str | None]:
    simple = _simple_ar(question)
    ref = None
    for nom, motif in (("القانون 24-04", r"24 04|04 24"), ("المرسوم 19-59", r"19 59|59 19")):
        if re.search(rf"\b(?:{motif})\b", simple):
            ref = nom
    m = re.search(r"\b(?:ال)?ماده (\d+|الاولي)\b", simple)
    if not m:
        return ref, None
    return ref, "المادة الأولى" if m.group(1) in ("1", "الاولي") else f"المادة {m.group(1)}"
