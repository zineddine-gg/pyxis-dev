"""Reconnaître qu'une phrase dit un danger, en français, en arabe et en darija (lettres arabes ou latines).

Demande du 25/12 : « mon bébé ne respire plus », « quelqu'un se noie » ou « la terre tremble » partaient vers les textes
de loi, et « ça sent le gaz chez moi » recevait « Pas accessible avec ce compte. ». Les mots sont dans `urgences.json`,
par famille de danger ; `secours.py` en tire la réponse. Rien n'appelle un modèle : la même phrase donne toujours la
même réponse, même quand l'IA est éteinte.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.modules.assistant_ia.base.normalisation import contient_arabe, mots, normaliser, proche, sans_article

CHEMIN = Path(__file__).with_name("urgences.json")
ECART = 2  # mots permis entre deux mots d'une même forme (« câble électrique est tombé »)
_CHIFFRE_DANS_UN_MOT = re.compile(r"[a-z][235679]|[235679][a-z]")
# Consignes de la page « Consignes » (frontend/src/data/mock/consigne.ts), mot pour mot ; arabe de i18n/content.ts.
CONSIGNES: dict[str, tuple[tuple[str, str], list[tuple[str, str]]]] = {
    "seisme": (("Séisme", "زلزال"), [
        ("Pendant la secousse, abritez-vous sous une table solide et protégez votre tête.",
         "أثناء الهزة، احتمِ تحت طاولة متينة واحمِ رأسك."),
        ("Éloignez-vous des fenêtres et des objets suspendus.", "ابتعد عن النوافذ والأشياء المعلقة."),
        ("N'utilisez pas l'ascenseur, empruntez les escaliers après la secousse.",
         "لا تستخدم المصعد، واستخدم السلالم بعد انتهاء الهزة."),
        ("Une fois dehors, écartez-vous des bâtiments et des lignes électriques.",
         "بعد الخروج، ابتعد عن المباني وخطوط الكهرباء."),
    ]),
    "incendie": (("Incendie", "حريق"), [
        ("Déclenchez l'alarme et appelez le 14 dès que possible.", "فعّل الإنذار واتصل بالرقم 14 في أقرب وقت."),
        ("Fermez les portes derrière vous pour ralentir la propagation du feu.", "أغلق الأبواب خلفك لإبطاء انتشار النار."),
        ("Restez près du sol, là où l'air est plus respirable.", "ابقَ قريبًا من الأرض حيث يكون الهواء أكثر قابلية للتنفس."),
        ("N'utilisez jamais l'ascenseur.", "لا تستخدم المصعد أبدًا."),
        ("Si vos vêtements prennent feu, arrêtez-vous, couchez-vous et roulez.",
         "إذا اشتعلت ملابسك، توقف واستلقِ وتدحرج."),
    ]),
    "gaz": (("Fuite de gaz", "تسرب غاز"), [
        ("N'allumez ni ne coupez aucun interrupteur, et ne fumez pas.", "لا تشغل أو تطفئ أي مفتاح، ولا تدخن."),
        ("Ouvrez les fenêtres et évacuez calmement le bâtiment.", "افتح النوافذ وأخلِ المبنى بهدوء."),
        ("Fermez le robinet de gaz si vous le pouvez sans risque.", "أغلق صمام الغاز إذا كان ذلك ممكنًا دون خطر."),
        ("Appelez Sonelgaz (33 03) depuis l'extérieur.", "اتصل بسونلغاز (33 03) من خارج المبنى."),
        ("Ne rentrez pas tant que la zone n'est pas déclarée sûre.", "لا تدخل حتى تُعلن المنطقة آمنة."),
    ]),
    "electricite": (("Ligne électrique", "خط كهرباء"), [
        ("N'approchez pas des lignes électriques tombées.", "لا تقترب من خطوط الكهرباء الساقطة."),
    ]),
    "tempete": (("Tempête et vents violents", "عاصفة ورياح قوية"), [
        ("Restez à l'intérieur et éloignez-vous des fenêtres.", "ابقَ في الداخل وابتعد عن النوافذ."),
        ("Rangez ou fixez les objets pouvant s'envoler.", "رتّب أو ثبّت الأشياء التي قد تطير."),
        ("Ne vous abritez pas sous les arbres ni près des lignes électriques.", "لا تحتمِ تحت الأشجار ولا قرب خطوط الكهرباء."),
        ("Évitez les déplacements jusqu'à la fin de l'alerte.", "تجنب التنقل حتى انتهاء التنبيه."),
    ]),
    "canicule": (("Canicule", "موجة حرارة"), [
        ("Buvez de l'eau régulièrement, sans attendre la soif.", "اشرب الماء بانتظام دون انتظار العطش."),
        ("Restez au frais aux heures les plus chaudes (11 h – 17 h).",
         "ابقَ في مكان بارد خلال الساعات الأشد حرارة (11:00 – 17:00)."),
        ("Ne laissez jamais personne dans un véhicule stationné.", "لا تترك أحدًا في سيارة متوقفة."),
        ("Protégez les personnes âgées, les enfants et les personnes malades.", "احمِ كبار السن والأطفال والمرضى."),
    ]),
    "accident": (("Accident de la route", "حادث مرور"), [
        ("Sécurisez la zone et allumez vos feux de détresse.", "أمّن المنطقة وشغّل أضواء الخطر."),
        ("Appelez le 14 ou le 17 en indiquant le lieu précis.", "اتصل بالرقم 14 أو 17 وحدد الموقع بدقة."),
        ("Ne déplacez pas un blessé, sauf en cas de danger immédiat.", "لا تحرك مصابًا إلا في حال خطر مباشر."),
        ("Portez assistance sans vous mettre vous-même en danger.", "قدم المساعدة دون تعريض نفسك للخطر."),
    ]),
}


@dataclass(frozen=True)
class Famille:
    cle: str
    vital: bool
    risque: str | None
    consignes: tuple[str, ...]
    numeros: tuple[str, ...]
    abris: bool
    ecart: int
    fr: tuple[tuple[str, ...], ...]
    ar: tuple[tuple[str, ...], ...]
    dz: tuple[tuple[str, ...], ...]


def cle_dz(mot: str) -> str:
    """Darija en lettres latines : une seule écriture pour « 7ri9a », « hri9a », « hriqa » ; « ghr9na », « ghrekna »."""
    if mot.isdigit():
        return mot
    m = mot.replace("kh", "5").replace("gh", "8").replace("sh", "ch").replace("ou", "u")
    m = m.translate(str.maketrans({"7": "h", "9": "k", "q": "k", "g": "k", "3": "a", "2": "", "6": "t",
                                   "w": "u", "o": "u", "y": "i", "e": "i"}))
    return re.sub(r"(.)\1+", r"\1", m)


def _formes_fr_ar(formes: list[str]) -> tuple[tuple[str, ...], ...]:
    return tuple(tuple(mots(normaliser(f))) for f in formes)


def _formes_dz(formes: list[str]) -> tuple[tuple[str, ...], ...]:
    return tuple(tuple(cle_dz(m) for m in mots(normaliser(f))) for f in formes)


@lru_cache(maxsize=1)
def lexique() -> dict:
    d = json.loads(CHEMIN.read_text(encoding="utf-8"))

    def groupe(source: dict) -> tuple:
        return (_formes_fr_ar(source.get("fr", [])), _formes_fr_ar(source.get("ar", [])), _formes_dz(source.get("dz", [])))

    familles = []
    for f in d["familles"]:
        fr, ar, dz = groupe(f)
        familles.append(Famille(cle=f["cle"], vital=f["vital"], risque=f["risque"], consignes=tuple(f["consignes"]),
                                numeros=tuple(f["numeros"]), abris=f["abris"], ecart=f.get("ecart", ECART),
                                fr=fr, ar=ar, dz=dz))
    return {"familles": tuple(familles), "feu": groupe(d["feu"]), "habitation": groupe(d["habitation"]),
            "que_faire": groupe(d["que_faire"]), "textes": groupe(d["textes"]), "appli": _formes_fr_ar(d["appli"]),
            "neutres": re.compile("|".join(rf"\b{re.escape(normaliser(n))}\b" for n in d["neutres"])),
            "mots_justes": frozenset(d["mots_justes"]) | {cle_dz(m) for m in d["mots_justes_dz"]},
            "marqueurs_dz": frozenset(d["marqueurs_dz"])}


def famille(cle: str) -> Famille | None:
    return next((f for f in lexique()["familles"] if f.cle == cle), None)


def mot_juste(jeton: str) -> bool:
    """Vrai mot, jamais la faute de frappe d'un autre (« secours » n'est pas « secousse », « signe » pas « saigne »)."""
    return jeton in lexique()["mots_justes"]


def sans_neutres(normal: str) -> str:
    """Retire les expressions qui contiennent un mot d'alerte sans en être une (« opérations de secours »)."""
    return lexique()["neutres"].sub(" ", normal)


def _egal(jeton: str, reference: str) -> bool:
    if jeton == reference:
        return True
    if mot_juste(jeton):
        return False
    if contient_arabe(reference):
        if jeton[:1] in ("و", "ف") and len(jeton) >= 3:  # « والما » (et l'eau), « وزلزلت » (et ça a tremblé)
            if jeton[1:] == reference:
                return True
            jeton = jeton[1:] if len(jeton) >= 6 else jeton
        elif jeton[:1] in ("ب", "ل", "ك") and len(reference) >= 4 and jeton[1:] == reference:
            return True  # « بضربة شمس » (d'un coup de chaleur)
        a, b = sans_article(jeton), sans_article(reference)
        # « الما » (l'eau) et « ما » (ne… pas) : l'article n'est retiré que s'il reste un vrai mot.
        if a == b and len(b) >= 3:
            return True
        return len(b) >= 6 and proche(a, b) is not None
    return len(reference) >= 5 and proche(jeton, reference) is not None


def _suite(jetons: list[str], forme: tuple[str, ...], ecart: int, egal=_egal) -> bool:
    """Les mots de la forme, dans l'ordre, avec au plus `ecart` mots entre deux."""
    def suivre(debut: int, i: int) -> bool:
        if i == len(forme):
            return True
        return any(egal(jetons[k], forme[i]) and suivre(k + 1, i + 1)
                   for k in range(debut, min(debut + ecart + 1, len(jetons))))

    return any(egal(j, forme[0]) and suivre(k + 1, 1) for k, j in enumerate(jetons))


@dataclass(frozen=True)
class Phrase:
    """Une phrase prête à comparer : mots normalisés et, si elle est en darija latine, leurs clés."""

    jetons: tuple[str, ...]
    jetons_dz: tuple[str, ...]
    dz: bool  # la phrase est sûrement en darija : fautes de frappe permises aussi sur les clés

    @classmethod
    def lire(cls, texte: str) -> Phrase:
        normal = sans_neutres(normaliser(texte))
        jetons = mots(normal)
        dz = bool(_CHIFFRE_DANS_UN_MOT.search(normal)) or any(j in lexique()["marqueurs_dz"] for j in jetons)
        return cls(tuple(jetons), tuple(cle_dz(j) for j in jetons if not contient_arabe(j)), dz)

    def dit(self, groupe: tuple, ecart: int = ECART) -> bool:
        fr, ar, dz = groupe
        latins = [j for j in self.jetons if not contient_arabe(j)]
        arabes = [j for j in self.jetons if contient_arabe(j) or j.isdigit()]
        if any(_suite(latins, f, ecart) for f in fr) or (arabes and any(_suite(arabes, f, ecart) for f in ar)):
            return True
        cles = list(self.jetons_dz)
        if self.dz:
            return any(_suite(cles, f, ecart) for f in dz)
        # Rien ne dit que c'est de la darija : mêmes clés, sans faute, et pas un mot court seul.
        return any(_suite(cles, f, ecart, str.__eq__) for f in dz if len(f) > 1 or len(f[0]) >= 5)

    def dit_appli(self) -> bool:
        """La phrase parle de l'application, du plan ou d'un exercice (« mon compte est bloqué »)."""
        return any(_suite(list(self.jetons), f, 0) for f in lexique()["appli"])


def reperer(phrase: Phrase) -> tuple[Famille, ...]:
    trouvees = tuple(f for f in lexique()["familles"] if phrase.dit((f.fr, f.ar, f.dz), f.ecart))
    if any(f.cle == "industriel" for f in trouvees):  # « un accident à l'usine » n'est pas un accident de la route
        trouvees = tuple(f for f in trouvees if f.cle != "route")
    return trouvees
