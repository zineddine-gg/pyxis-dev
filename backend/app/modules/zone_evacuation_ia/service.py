"""Zone d'évacuation proposée par l'IA, décidée par l'autorité (suite 10, tâche 70 ; décision du chef de projet du 19/12).

Quand l'autorité (président de l'APC, wali, ou son représentant en cours) accepte une demande de déclenchement, déclenche
un plan ou décide une évacuation pendant le plan, l'application lui PROPOSE une zone sur la carte, avec sa raison
écrite. L'autorité la garde, la modifie ou la refuse : rien n'est évacué sans sa décision (règle inchangée, L3), et la
zone reste obligatoire au déclenchement pour C1, C2, C4, C5, C6 et C9. La proposition pré-remplit seulement le
formulaire ; aucun motif n'est choisi d'office (décision 7 du 19/12).

Choix de l'application (OC-15) : le niveau du risque vient de ThinkHazard (GFDRR), et le tracé du raisonnement de l'IA
sur ce que l'application a déjà (lieu du signalement, cartes ONS d'El Kseur, zones à risque saisies, type de
catastrophe), pas des textes réglementaires. Une donnée qui manque est dite (« donnée manquante : … ») ; au pire, un
cercle dont le rayon dépend du type et du niveau. Aucun lieu ni nom n'est inventé : la réponse du modèle est relue et
refusée si elle cite un nom que l'application ne lui a pas donné.

Exercice : la proposition est coupée (409), comme toute l'IA d'aide (lot 1, 18/12) ; l'autorité trace elle-même.
Service d'IA éteint, lent, injoignable ou réponse non conforme : proposition par les règles, marquée « proposée par
les règles ».
"""

from __future__ import annotations

from types import SimpleNamespace

from sqlalchemy.orm import Session

from app.core.database import atomic
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.evacuations.models import RAYON_MAX, RAYON_MIN, TYPES_EVACUATION_DECLENCHEMENT
from app.modules.evacuations.service import EvacuationService
from app.modules.exercices.ia_muette import refuser_pendant_exercice
from app.modules.journal.service import journaliser
from app.modules.plans.destinataires import conduit_crise
from app.modules.plans.models import DemandeDeclenchement, Parametres, Plan
from app.modules.signalements.models import Signalement
from app.modules.territoires.models import Territoire
from app.modules.zone_evacuation_ia import modele, ons, regles, thinkhazard

ORIGINE_IA, ORIGINE_REGLES = "ia", "regles"
# Un centre proposé par le modèle à plus de cette distance du lieu du signalement est refusé (réponse non conforme).
ECART_CENTRE_MAX_M = 10_000
RAISON_MIN, RAISON_MAX = 20, 1500
MANQUANTES_MAX, MANQUANTE_LONGUEUR_MAX = 6, 200

# Données manquantes connues du serveur (codes traduits à l'écran, en français et en arabe).
LIEU_SIGNALEMENT = "lieu_signalement"
THINKHAZARD_TYPE = "thinkhazard_type"
THINKHAZARD_TERRITOIRE = "thinkhazard_territoire"
ONS_ABSENT = "ons_absent"
ONS_HORS_EMPRISE = "ons_hors_emprise"
RELIEF = "relief"
FORET = "foret"
ZONE_REFERENTIEL = "zone_referentiel"

NOMS_TYPES = {
    "C1": ("séisme ou risque géologique", "زلزال أو خطر جيولوجي"),
    "C2": ("inondation", "فيضان"),
    "C3": ("risque climatique", "خطر مناخي"),
    "C4": ("feu de forêt", "حريق غابة"),
    "C5": ("risque industriel ou énergétique", "خطر صناعي أو طاقوي"),
    "C6": ("risque radiologique ou nucléaire", "خطر إشعاعي أو نووي"),
    "C7": ("risque pour la santé humaine", "خطر على صحة الإنسان"),
    "C8": ("risque pour la santé animale et végétale", "خطر على صحة الحيوان والنبات"),
    "C9": ("pollution", "تلوث"),
    "C10": ("grand rassemblement", "تجمع كبير"),
}
NIVEAUX_AR = {"VLO": "ضعيف جدا", "LOW": "ضعيف", "MED": "متوسط", "HIG": "مرتفع"}
# Suite 11, tâche 84 : singulier et pluriel français, et pluriel arabe (écrit « الفئة: العدد » pour éviter l'accord du
# nombre, qui change selon le compte en arabe).
EQUIPEMENTS_LIBELLES = {
    "education": ("établissement scolaire", "établissements scolaires", "مؤسسات تعليمية"),
    "sante": ("établissement de santé", "établissements de santé", "مؤسسات صحية"),
    "secours": ("poste de secours", "postes de secours", "مراكز إسعاف"),
    "securite": ("poste de sécurité", "postes de sécurité", "مراكز أمن"),
    "sport_culture": ("équipement sportif ou culturel", "équipements sportifs ou culturels", "منشآت رياضية أو ثقافية"),
    "administration": ("bâtiment administratif", "bâtiments administratifs", "مبان إدارية"),
}


def equipements_fr(compte: int, categorie: str) -> str:
    """« 1 établissement de santé », « 4 établissements de santé » (le pluriel de chaque libellé est écrit en entier)."""
    singulier, pluriel, _ = EQUIPEMENTS_LIBELLES[categorie]
    return f"{compte} {singulier if compte <= 1 else pluriel}"


def equipements_ar(compte: int, categorie: str) -> str:
    return f"{EQUIPEMENTS_LIBELLES[categorie][2]}: {compte}"


def _code_wilaya(territoire: Territoire) -> str | None:
    if territoire.type == "wilaya":
        return territoire.code
    return territoire.parent.code if territoire.parent is not None else None


def _wilaya_nom(territoire: Territoire) -> str:
    if territoire.type == "wilaya" or territoire.parent is None:
        return territoire.nom
    return territoire.parent.nom


def _nombre(valeur: object) -> float | None:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return None
    return float(valeur)


def _m(valeur: int) -> str:
    return f"{valeur:,}".replace(",", " ") + " m"


class ZoneEvacuationService:
    def __init__(self, db: Session):
        self.db = db
        self.evacuations = EvacuationService(db)

    # ------------------------------------------------------------------ points d'entrée (droits)

    def pour_demande(self, demande_id: int, user: User, type_code: str | None = None) -> dict:
        """Acceptation d'une demande de déclenchement par l'autorité qui la traite (ou son représentant)."""
        demande = self.db.get(DemandeDeclenchement, demande_id)
        if demande is None:
            raise NotFoundError("Demande introuvable.")
        if not conduit_crise(user, demande.territoire, self.db):
            raise PermissionDeniedError("Cette demande relève d'une autre autorité.")
        if demande.etat != "en_attente":
            raise ConflictError("Cette demande a déjà été traitée.")
        refuser_pendant_exercice(demande.exercice)
        code = demande.type_code or type_code
        type_ = self.evacuations.modules.get_type(code or "")
        if type_ is None:
            raise NotFoundError("Type de catastrophe inconnu.")
        zones = self.evacuations.zones_possibles(self._brouillon(demande.territoire, type_.code))
        centre, source = self._centre_signalement(self._signalement_de(demande), demande.territoire)
        proposition = self.proposer(type_.code, demande.territoire, centre, source, zones)
        with atomic(self.db):
            journaliser(self.db, user, "ZONE_EVACUATION_PROPOSEE", "demande", demande.id, type=type_.code,
                        origine=proposition["origine"], mode=proposition["mode"], rayon_m=proposition["rayon_m"],
                        exercice=False)
        return proposition

    def pour_plan(self, plan_id: int, user: User) -> dict:
        """Évacuation décidée pendant le plan, par l'autorité du plan (mêmes droits que le formulaire)."""
        options = self.evacuations.options(plan_id, user)
        plan: Plan = options["plan"]
        refuser_pendant_exercice(plan.exercice)
        demande = self.db.get(DemandeDeclenchement, plan.demande_origine_id) if plan.demande_origine_id else None
        centre, source = self._centre_signalement(self._signalement_de(demande) if demande else None, plan.territoire)
        proposition = self.proposer(plan.type_code, plan.territoire, centre, source, options["zones"])
        with atomic(self.db):
            journaliser(self.db, user, "ZONE_EVACUATION_PROPOSEE", "plan", plan.id, type=plan.type_code,
                        origine=proposition["origine"], mode=proposition["mode"], rayon_m=proposition["rayon_m"])
        return proposition

    def pour_declenchement(self, user: User, type_code: str) -> dict:
        """Déclenchement direct par l'autorité (route du plan), sans demande : centre du territoire."""
        options = self.evacuations.options_declenchement(user, type_code)
        territoire = options["territoire"]
        centre, source = self._centre_signalement(None, territoire)
        proposition = self.proposer(options["type"].code, territoire, centre, source, options["zones"])
        with atomic(self.db):
            journaliser(self.db, user, "ZONE_EVACUATION_PROPOSEE", "territoire", territoire.id,
                        type=options["type"].code, origine=proposition["origine"], mode=proposition["mode"],
                        rayon_m=proposition["rayon_m"], exercice=False)
        return proposition

    # ------------------------------------------------------------------ données

    def _brouillon(self, territoire: Territoire, type_code: str) -> SimpleNamespace:
        """Plan pas encore déclenché, pour la liste des zones possibles (comme `options_declenchement`)."""
        return SimpleNamespace(
            id=None, territoire=territoire, territoire_id=territoire.id, niveau=territoire.type, actif=True,
            type_code=type_code,
            modules=[SimpleNamespace(module=m, libere_le=None)
                     for m in self.evacuations.modules.modules_for(type_code, "urgence")],
        )

    def _signalement_de(self, demande: DemandeDeclenchement | None) -> Signalement | None:
        if demande is None:
            return None
        if demande.signalement_id:
            return self.db.get(Signalement, demande.signalement_id)
        if demande.intervention is not None:
            return demande.intervention.signalement
        return None

    @staticmethod
    def _centre_signalement(signalement: Signalement | None, territoire: Territoire):
        if signalement is not None and signalement.latitude is not None and signalement.longitude is not None:
            return (float(signalement.latitude), float(signalement.longitude)), "signalement"
        if territoire.latitude is not None and territoire.longitude is not None:
            return (float(territoire.latitude), float(territoire.longitude)), "territoire"
        return None, "aucun"

    # ------------------------------------------------------------------ proposition

    def proposer(self, type_code: str, territoire: Territoire, centre, source: str, zones: list) -> dict:
        code_wilaya = _code_wilaya(territoire)
        aleas = thinkhazard.niveaux_du_type(type_code, code_wilaya)
        niveau = thinkhazard.niveau_retenu(aleas)
        manquantes: list[str] = []
        if source != "signalement":
            manquantes.append(LIEU_SIGNALEMENT)
        if not thinkhazard.couvre(code_wilaya):
            manquantes.append(THINKHAZARD_TERRITOIRE)
        elif not aleas:
            manquantes.append(THINKHAZARD_TYPE)
        if type_code in ("C1", "C2", "C4"):
            manquantes.append(RELIEF)
        if type_code == "C4":
            manquantes.append(FORET)

        # Suite 11, tâche 82 : rayons de base réglés par l'administrateur (valeurs par défaut sinon).
        rayon = regles.rayon(type_code, niveau, regles.bases_parametres(self.db.get(Parametres, 1)))
        faits_ons: dict = {"couvert": False}
        ajuste = False
        if centre is not None:
            faits_ons = ons.faits(centre[0], centre[1], rayon)
            if not faits_ons.get("couvert"):
                manquantes.append(ONS_ABSENT if ons.dossier() is None else ONS_HORS_EMPRISE)
            elif type_code == "C2":
                rayon, ajuste = regles.ajuster_inondation(rayon, faits_ons.get("cours_eau_m"))
                if ajuste:
                    faits_ons = ons.faits(centre[0], centre[1], rayon)

        zones_type = [z for z in zones if z.type_code == type_code]
        if not zones_type:
            manquantes.append(ZONE_REFERENTIEL)
        zone = self._zone_contenant(zones_type, centre)

        base = {
            "type_code": type_code,
            "au_declenchement": type_code in TYPES_EVACUATION_DECLENCHEMENT,
            "centre_source": source,
            "thinkhazard": {
                "niveau": niveau, "aleas": aleas, "citation": thinkhazard.citation(),
                "division": _wilaya_nom(territoire), "recupere_le": thinkhazard.copie_locale().get("recupere_le"),
            } if aleas else None,
            "faits_ons": faits_ons,
            "donnees_manquantes": manquantes,
            "regles_rayon_m": rayon,
        }
        regle = self._proposition_regles(type_code, territoire, centre, source, rayon, niveau, zone, faits_ons, ajuste)
        faits = self._faits_modele(type_code, territoire, centre, source, aleas, niveau, zones_type, faits_ons,
                                   manquantes, regle)
        try:
            reponse = modele.appeler(faits)
            lue = self._lire_reponse(reponse, centre, zones_type, self._noms_permis(territoire, zones_type, faits_ons))
        except modele.EchecModele as exc:
            return {**base, **regle, "origine": ORIGINE_REGLES, "echec": exc.code, "donnees_manquantes_ia": [],
                    "raison_ar_regles": False}
        # Suite 11, tâche 82 (point 12) : sans le patch « raison_ar » d'ai-service, l'arabe n'est jamais le texte
        # français seul : phrase construite par les règles (type, niveau ThinkHazard, rayon de la zone proposée).
        regles_ar = lue.get("raison_ar") is None
        if regles_ar:
            lue["raison_ar"] = self._raison_ar_regles(type_code, territoire, niveau, lue)
        return {**base, **lue, "origine": ORIGINE_IA, "echec": None, "raison_ar_regles": regles_ar}

    @staticmethod
    def _raison_ar_regles(type_code: str, territoire: Territoire, niveau: str | None, proposition: dict) -> str:
        """Résumé arabe d'une proposition du modèle, écrit par les règles : seulement ce que l'application sait déjà
        (type, niveau ThinkHazard pour la wilaya, emprise proposée). Le détail du raisonnement reste en français."""
        nom_ar = NOMS_TYPES.get(type_code, (type_code, type_code))[1]
        wilaya = _wilaya_nom(territoire)
        if niveau:
            phrases = [f"{nom_ar}، خطر {NIVEAUX_AR[niveau]} في {wilaya} ({thinkhazard.citation()})."]
        else:
            phrases = [f"{nom_ar}: مستوى الخطر غير معروف."]
        if proposition.get("mode") == "zone":
            phrases.append(f"المنطقة المقترحة: منطقة الخطر « {proposition.get('zone_libelle')} » المسجلة في التطبيق.")
        elif proposition.get("rayon_m"):
            phrases.append(f"المنطقة المقترحة: دائرة نصف قطرها {proposition['rayon_m']} م.")
        phrases.append("هذا ملخص بالعربية كتبته قواعد التطبيق؛ تفاصيل التعليل بالفرنسية.")
        return " ".join(phrases)

    @staticmethod
    def _zone_contenant(zones: list, centre) -> object | None:
        """Zone à risque saisie, du même type, qui contient le lieu du signalement (la plus petite)."""
        if centre is None:
            return None
        dedans = [
            z for z in zones
            if z.latitude is not None and z.longitude is not None and z.rayon_m
            and ons.distance_m(centre[0], centre[1], z.latitude, z.longitude) <= z.rayon_m
        ]
        return min(dedans, key=lambda z: z.rayon_m) if dedans else None

    def _proposition_regles(self, type_code, territoire, centre, source, rayon, niveau, zone, faits_ons, ajuste) -> dict:
        nom_fr, nom_ar = NOMS_TYPES.get(type_code, (type_code, type_code))
        wilaya = _wilaya_nom(territoire)
        fr: list[str] = []
        ar: list[str] = []
        if niveau:
            fr.append(f"{nom_fr.capitalize()}, risque {thinkhazard.LIBELLES_NIVEAU[niveau]} à {wilaya} "
                      f"({thinkhazard.citation()}).")
            ar.append(f"{nom_ar}، خطر {NIVEAUX_AR[niveau]} في {wilaya} ({thinkhazard.citation()}).")
        else:
            fr.append(f"{nom_fr.capitalize()} : niveau du risque inconnu, rayon de base du type.")
            ar.append(f"{nom_ar}: مستوى الخطر غير معروف، نصف القطر الأساسي لهذا النوع.")
        if zone is not None:
            fr.append(f"Le lieu du signalement est dans la zone à risque « {zone.libelle} » saisie dans l'application : "
                      "elle est proposée telle quelle.")
            ar.append(f"مكان البلاغ داخل منطقة الخطر « {zone.libelle} » المسجلة في التطبيق: تُقترح كما هي.")
        elif centre is not None and source == "signalement":
            fr.append(f"Cercle de {_m(rayon)} autour du lieu du signalement.")
            ar.append(f"دائرة نصف قطرها {rayon} م حول مكان البلاغ.")
        elif centre is not None:
            fr.append(f"Cercle de {_m(rayon)} autour du centre de {territoire.nom} : déplacez-le sur le lieu exact.")
            ar.append(f"دائرة نصف قطرها {rayon} م حول مركز {territoire.nom}: انقلوها إلى المكان الصحيح.")
        if ajuste:
            fr.append(f"Un cours d'eau des cartes ONS passe à {_m(int(faits_ons.get('cours_eau_m') or 0))} : "
                      "la zone va jusqu'à lui.")
            ar.append(f"يمر مجرى مائي من خرائط الديوان الوطني للإحصائيات على بعد {faits_ons.get('cours_eau_m')} م: "
                      "تمتد المنطقة إليه.")
        if faits_ons.get("couvert") and zone is None:
            nombre = faits_ons.get("constructions")
            if nombre:
                fr.append(f"Environ {nombre} constructions numérotées dans ce cercle (cartes ONS, RGPH 2020).")
                ar.append(f"حوالي {nombre} بناية مرقمة داخل هذه الدائرة (خرائط الديوان الوطني للإحصائيات، 2020).")
            for categorie, compte in (faits_ons.get("equipements") or {}).items():
                fr.append(f"{equipements_fr(compte, categorie)} dans le cercle.")
                ar.append(f"داخل الدائرة، {equipements_ar(compte, categorie)}.")
        if zone is not None:
            emprise = {"mode": "zone", "zone_id": zone.id, "zone_libelle": zone.libelle,
                       "latitude": zone.latitude, "longitude": zone.longitude, "rayon_m": zone.rayon_m}
        else:
            emprise = {"mode": "cercle", "zone_id": None, "zone_libelle": "",
                       "latitude": centre[0] if centre else None, "longitude": centre[1] if centre else None,
                       "rayon_m": rayon}
        return {**emprise, "raison": " ".join(fr), "raison_ar": " ".join(ar), "lieux_cites": []}

    @staticmethod
    def _faits_modele(type_code, territoire, centre, source, aleas, niveau, zones, faits_ons, manquantes, regle) -> dict:
        """FAITS envoyés au modèle : aucun nom de personne, téléphone ni description du citoyen."""
        return {
            "type_code": type_code,
            "type": NOMS_TYPES.get(type_code, (type_code, ""))[0],
            "territoire": territoire.nom,
            "wilaya": _wilaya_nom(territoire),
            "centre": {"latitude": centre[0], "longitude": centre[1], "source": source} if centre else None,
            "thinkhazard": {"aleas": aleas, "niveau_retenu": niveau, "source": thinkhazard.citation()},
            "zones_risque": [
                {"id": z.id, "libelle": z.libelle, "type_code": z.type_code, "niveau": z.niveau,
                 "latitude": z.latitude, "longitude": z.longitude, "rayon_m": z.rayon_m}
                for z in zones
            ],
            "cartes_ons": faits_ons,
            "donnees_manquantes": manquantes,
            "proposition_regles": {k: regle[k] for k in ("mode", "zone_id", "latitude", "longitude", "rayon_m")},
            "bornes_rayon_m": [RAYON_MIN, RAYON_MAX],
        }

    @staticmethod
    def _noms_permis(territoire: Territoire, zones: list, faits_ons: dict) -> set[str]:
        noms = {territoire.nom, _wilaya_nom(territoire), *(z.libelle for z in zones)}
        noms |= {lieu["nom"] for lieu in faits_ons.get("lieux") or []}
        return {n.strip().casefold() for n in noms if n}

    @staticmethod
    def _lire_reponse(reponse: dict, centre, zones: list, noms_permis: set[str]) -> dict:
        """Relit la réponse du modèle ; tout écart → réponse non conforme (les règles répondent à sa place)."""
        non_conforme = modele.EchecModele("reponse_non_conforme")
        raison = reponse.get("raison")
        if not isinstance(raison, str) or not RAISON_MIN <= len(raison.strip()) <= RAISON_MAX:
            raise non_conforme
        lieux = reponse.get("lieux_cites", [])
        if not isinstance(lieux, list) or any(not isinstance(n, str) for n in lieux):
            raise non_conforme
        # Aucun lieu ni nom inventé : chaque nom cité doit venir des données remises au modèle.
        if any(n.strip().casefold() not in noms_permis for n in lieux):
            raise non_conforme
        manquantes = reponse.get("donnees_manquantes", [])
        if not isinstance(manquantes, list) or any(not isinstance(m, str) for m in manquantes):
            raise non_conforme
        manquantes = [m.strip()[:MANQUANTE_LONGUEUR_MAX] for m in manquantes if m.strip()][:MANQUANTES_MAX]
        raison_ar = reponse.get("raison_ar")
        raison_ar = raison_ar.strip() if isinstance(raison_ar, str) and raison_ar.strip() else None
        commun = {"raison": raison.strip(), "raison_ar": raison_ar, "donnees_manquantes_ia": manquantes,
                  "lieux_cites": lieux}
        if reponse.get("mode") == "zone":
            zone = next((z for z in zones if z.id == reponse.get("zone_id")), None)
            if zone is None:
                raise non_conforme
            return {**commun, "mode": "zone", "zone_id": zone.id, "zone_libelle": zone.libelle,
                    "latitude": zone.latitude, "longitude": zone.longitude, "rayon_m": zone.rayon_m}
        if reponse.get("mode") != "cercle":
            raise non_conforme
        lat, lng = _nombre(reponse.get("latitude")), _nombre(reponse.get("longitude"))
        rayon = reponse.get("rayon_m")
        if lat is None or lng is None or not -90 <= lat <= 90 or not -180 <= lng <= 180:
            raise non_conforme
        if isinstance(rayon, bool) or not isinstance(rayon, int) or not RAYON_MIN <= rayon <= RAYON_MAX:
            raise non_conforme
        if centre is not None and ons.distance_m(centre[0], centre[1], lat, lng) > ECART_CENTRE_MAX_M:
            raise non_conforme
        return {**commun, "mode": "cercle", "zone_id": None, "zone_libelle": "", "latitude": lat, "longitude": lng,
                "rayon_m": rayon}
