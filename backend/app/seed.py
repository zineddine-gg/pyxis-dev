"""Données initiales (OC-04) : référentiel, migration des comptes, administrateur et jeu de démonstration.

Le référentiel est toujours synchronisé : rôles, niveau national, wilaya de Béjaïa, ses communes et leur
voisinage, wilayas limitrophes, 13 modules et leurs organismes (fiche 06), catégories C1 à C10 et table
« type → modules » (fiche 02), paramètres. La démonstration (El Kseur et Béjaïa, un compte par rôle)
n'est créée que si SEED_DEMO_DATA=true et DEMO_PASSWORD est renseigné.
Tout est idempotent : relancer le serveur ne crée pas de doublons et n'écrase pas le paramétrage.
"""

import logging
import zlib

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.config import get_settings
from app.core.security import hash_password
from app.migrations import migrer
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.auth.service import RoleService
from app.modules.moyens.models import Moyen
from app.modules.organismes.autorites import titre_autorite
from app.modules.organismes.models import Module, ModuleParType, Organisme, TypeCatastrophe
from app.modules.plans.repository import PlanRepository
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository

log = logging.getLogger("cadm.seed")

# ---------------------------------------------------------------------- territoires

NATIONAL = ("DZ", "Algérie", 28.0339, 1.6596)
WILAYA = ("06", "Béjaïa", 36.7509, 5.0567)
COMMUNES = {
    "Béjaïa": (36.7509, 5.0567), "Aokas": (36.6383, 5.2461),
    "Tichy": (36.6667, 5.1667), "Souk El Tenine": (36.615, 5.333), "Kherrata": (36.4917, 5.2833),
    "Darguina": (36.55, 5.3), "Amizour": (36.64, 4.9), "El Kseur": (36.6833, 4.85),
    "Sidi Aïch": (36.61, 4.69), "Akbou": (36.4572, 4.5347), "Tazmalt": (36.3867, 4.3994),
    "Seddouk": (36.545, 4.685), "Barbacha": (36.5683, 4.9681), "Adekar": (36.69, 4.67),
    "Oued Ghir": (36.705, 4.97), "Timezrit": (36.565, 4.77),
    # Les 52 communes de la wilaya (plan d'intervention inondation 2024-2025 de la DPC : zones inondables, sites
    # d'hébergement, unités de la Protection civile). Centres : OpenStreetMap (Nominatim), novembre 2026.
    "Ferraoun": (36.5581, 4.8660), "Taourirt Ighil": (36.6996, 4.6977), "Chellata": (36.5187, 4.4955),
    "Tamokra": (36.3981, 4.6671), "M'Cisna": (36.5642, 4.7315), "Tinebdar": (36.6233, 4.6782),
    "Semaoun": (36.6085, 4.8224), "Kendira": (36.5575, 5.0215), "Tifra": (36.6663, 4.6974),
    "Ighram": (36.4623, 4.5043), "Amalou": (36.4775, 4.6327), "Ighil Ali": (36.3379, 4.4702),
    "Fenaïa Ilmaten": (36.6666, 4.7931), "Toudja": (36.7525, 4.8971), "Sidi Ayad": (36.6119, 4.7152),
    "Beni Djellil": (36.5729, 4.8104), "Aït R'zine": (36.3689, 4.4867), "Chemini": (36.5944, 4.6210),
    "Souk Oufella": (36.6055, 4.6383), "Taskriout": (36.5559, 5.2799), "Tibane": (36.6136, 4.6526),
    "Tala Hamza": (36.7029, 5.0394), "Beni Ksila": (36.8820, 4.6644), "Ouzellaguen": (36.5479, 4.5767),
    "Bouhamza": (36.4451, 4.6855), "Beni Mellikeche": (36.4452, 4.4131), "Melbou": (36.6403, 5.3626),
    "Akfadou": (36.6578, 4.6068), "Leflaye": (36.6090, 4.6713), "Draâ El Kaïd": (36.4401, 5.2341),
    "Tamridjet": (36.5722, 5.3747), "Aït Smail": (36.5536, 5.2297), "Boukhelifa": (36.6369, 5.0750),
    "Tizi N'Berber": (36.6124, 5.2170), "Beni Maouche": (36.5060, 4.7640), "Boudjellil": (36.3499, 4.4142),
}
# Wilayas limitrophes de Béjaïa (jeu d'essai de l'OC-04).
WILAYAS_LIMITROPHES = [
    ("15", "Tizi Ouzou", 36.7169, 4.0497),
    ("10", "Bouira", 36.3749, 3.9020),
    ("34", "Bordj Bou Arréridj", 36.0732, 4.7630),
    ("19", "Sétif", 36.1911, 5.4137),
    ("18", "Jijel", 36.8206, 5.7667),
]
# Voisinage réel des communes de la démonstration (le reste se saisit dans l'écran Territoires).
VOISINAGE_COMMUNES = [("Béjaïa", "Oued Ghir"), ("Oued Ghir", "El Kseur"), ("El Kseur", "Amizour")]
# Communes de la démonstration : un PCO et un agent par module, le président de l'APC, un citoyen.
COMMUNES_DEMO = [("elkseur", "El Kseur"), ("bejaia", "Béjaïa")]
# Agents de terrain par module dans chaque commune de démonstration (2 pour les modules absents de la liste).
AGENTS_PAR_MODULE = {1: 6, 10: 3, 2: 2, 3: 2, 8: 2}
AGENTS_MIN = 2


def agents_du_module(numero: int) -> int:
    return AGENTS_PAR_MODULE.get(numero, AGENTS_MIN)


def telephones_fictifs(email: str) -> tuple[str, str]:
    """Deux numéros fictifs et stables par compte de démonstration (0555 / 0661 + 6 chiffres)."""
    n = zlib.crc32(email.encode()) % 1_000_000
    return f"0555{n:06d}", f"0661{n:06d}"
# Moyens matériels de démonstration : (désignation, type, état) par module, dans chaque commune.
MOYENS_DEMO: dict[int, list[tuple[str, str, str]]] = {
    1: [
        ("Camion-citerne feux de forêts (CCF) n° 1", "vehicule", "disponible"),
        ("Camion-citerne feux de forêts (CCF) n° 2", "vehicule", "disponible"),
        ("Camion-citerne grande capacité (CCGC)", "vehicule", "disponible"),
        ("Ambulance de secours (VSAV) n° 1", "vehicule", "disponible"),
        ("Ambulance de secours (VSAV) n° 2", "vehicule", "indisponible"),
        ("Véhicule de désincarcération", "vehicule", "disponible"),
        ("Motopompe", "materiel", "disponible"),
        ("Embarcation de sauvetage", "materiel", "disponible"),
        ("Groupe électrogène et éclairage", "materiel", "disponible"),
    ],
    2: [
        ("Véhicule de patrouille n° 1", "vehicule", "disponible"),
        ("Véhicule de patrouille n° 2", "vehicule", "disponible"),
        ("Barrières de bouclage (lot)", "materiel", "disponible"),
    ],
    3: [
        ("Ambulance médicalisée", "medical", "disponible"),
        ("Poste médical avancé (tente)", "medical", "disponible"),
        ("Lot de médicaments d'urgence", "medical", "disponible"),
    ],
    7: [("Tentes familiales (lot de 50)", "materiel", "disponible"), ("Couvertures (lot de 500)", "materiel", "disponible")],
    8: [("Pelle mécanique", "engin", "disponible"), ("Bulldozer", "engin", "disponible"), ("Camion benne", "vehicule", "disponible")],
    9: [("Camion-citerne d'eau potable", "vehicule", "disponible"), ("Bâche à eau de 5 000 litres", "materiel", "disponible")],
    10: [
        ("Camion de lutte contre les feux de forêts", "vehicule", "disponible"),
        ("Kit feux de forêts (battes, pulvérisateurs dorsaux)", "materiel", "disponible"),
    ],
}
MOYENS_CHEF_LIEU = {1: [("Échelle aérienne", "vehicule", "disponible")]}
# Organisme qui porte les moyens d'un module, quand ce n'est pas le premier de la fiche 06.
ORGANISME_DES_MOYENS = {10: "CF", 2: "DGSN"}
# Anciennes communes fictives de la démonstration (avant le 3 novembre 2026) : retirées des bases existantes.
COMMUNES_TEST = [f"Commune {lettre} (test)" for lettre in "ABCDE"]

# ---------------------------------------------------------------------- modules (fiche 06)

MODULES: list[tuple[int, str, str, list[tuple[str, str]]]] = [
    (1, "Secours, sauvetage et évacuation", "الإسعاف والإنقاذ والإخلاء",
     [("Direction de la protection civile", "DPC")]),
    (2, "Sécurité et ordre public", "الأمن والنظام العام",
     [("Groupement territorial de la Gendarmerie nationale", "GGN"), ("Sûreté nationale", "DGSN"),
      ("Délégation à la sécurité publique", "DLSP")]),
    (3, "Prise en charge médicale et psychologique des sinistrés et hygiène des lieux",
     "التكفل الطبي والنفسي بالمنكوبين ونظافة الأماكن",
     [("Direction de la santé et de la population", "DSP"), ("Direction de l'environnement", "DENV"),
      ("Direction des services agricoles (services vétérinaires)", "DSA")]),
    (4, "Communication et information", "الاتصال والإعلام",
     [("Chef de cabinet du wali", "CAB"), ("Radio locale", "RADIO")]),
    (5, "Solidarité, activités humanitaires et ravitaillement", "التضامن والنشاطات الإنسانية والتموين",
     [("Direction du commerce", "DCP"), ("Direction de l'action sociale et de la solidarité", "DASS"),
      ("Direction des affaires religieuses et des wakfs", "DARW")]),
    (6, "Énergie", "الطاقة", [("Direction de l'énergie", "DEN")]),
    (7, "Hébergement provisoire", "الإيواء المؤقت",
     [("Direction du logement", "DL"), ("Direction de la jeunesse et des sports", "DJS"),
      ("Direction du tourisme", "DTA"), ("Direction de l'éducation", "DE"),
      ("Direction de la formation professionnelle", "DFP"), ("Direction des affaires religieuses", "DAR"),
      ("Direction des œuvres universitaires", "DOU")]),
    (8, "Travaux publics", "الأشغال العمومية", [("Direction des travaux publics", "DTP")]),
    (9, "Alimentation en eau potable", "التزويد بالماء الشروب",
     [("Direction des ressources en eau", "DRE"), ("Direction du commerce (module 9)", "DCP-9")]),
    (10, "Matériels et équipements divers", "العتاد والتجهيزات المختلفة",
     [("Direction de l'administration locale", "DAL"), ("Conservation des forêts", "CF"),
      ("Présidents des APC", "APC")]),
    (11, "Liaisons et télécommunications", "المواصلات السلكية واللاسلكية",
     [("Direction des transmissions de la wilaya", "DTW"),
      ("Direction de la poste, des télécommunications, des technologies et du numérique", "DPTTN")]),
    (12, "Transport", "النقل", [("Direction des transports", "DTR")]),
    (13, "Expertises, évaluation et bilan", "الخبرة والتقييم والحصيلة",
     [("Direction de la programmation et du suivi budgétaire", "DPSB"), ("Direction des domaines", "DDOM"),
      ("Trésorerie de wilaya", "TW"), ("Direction de l'urbanisme, de l'architecture et de la construction", "DUAC"),
      ("Direction des travaux publics (module 13)", "DTP-13")]),
]

# ---------------------------------------------------------------------- catégories (fiche 02)

_TOUS = list(range(1, 14))
_REHAB = [4, 6, 7, 8, 9, 11, 12, 13]
# code -> (libellé, consignes, modules de l'urgence, modules du relèvement).
# Table FIXE (OC-11) : personne ne la modifie dans l'application ; elle est remise à chaque démarrage. La Protection
# civile (module 1) est dans toutes les interventions : elle reçoit seule chaque signalement.
TYPES: dict[str, tuple[str, str, list[int], list[int]]] = {
    "C1": ("Séismes et risques géologiques",
           "Après les secousses, sortez calmement et éloignez-vous des bâtiments et des lignes électriques. "
           "Ne rentrez pas dans un bâtiment fissuré. Coupez le gaz et l'électricité.",
           _TOUS, _REHAB),
    # Les 10 types suivent la fiche 02 du canevas ORSEC 2022 (décision du 18/12 ; avant, C2 et C4 suivaient le plan de la
    # DPC de Béjaïa). C4, relèvement : le module 8 n'a pas d'étoile dans le canevas, il n'y est donc pas.
    "C2": ("Inondations",
           "Montez en hauteur. Ne traversez jamais une route inondée, à pied ou en voiture. "
           "Coupez l'électricité et éloignez-vous des oueds.",
           _TOUS, _REHAB),
    "C3": ("Risques climatiques",
           "Restez à l'abri et limitez vos déplacements. Rentrez les objets qui peuvent s'envoler. "
           "En cas de forte chaleur, buvez souvent et veillez sur les personnes fragiles.",
           _TOUS, _REHAB),
    "C4": ("Feux de forêts",
           "Éloignez-vous du feu, dans le sens opposé au vent. N'approchez pas de la zone. "
           "Fermez portes et fenêtres et suivez les consignes d'évacuation.",
           [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13], [4, 6, 7, 9, 11, 12, 13]),
    "C5": ("Risques industriels et énergétiques",
           "Mettez-vous à l'abri dans un bâtiment, fermez portes et fenêtres, coupez la ventilation. "
           "N'allez pas chercher vos enfants à l'école : ils y sont protégés.",
           [1, 2, 3, 4, 6, 7, 8, 9, 10, 12, 13], [4, 6, 7, 8, 9, 12, 13]),
    "C6": ("Risques radiologiques et nucléaires",
           "Mettez-vous à l'abri, fermez portes et fenêtres et écoutez la radio locale. "
           "Ne prenez de comprimés d'iode que sur instruction des autorités.",
           [1, 2, 3, 4, 6, 7, 8, 9, 10, 12, 13], [4, 6, 7, 9, 12, 13]),
    "C7": ("Risques pour la santé humaine",
           "Lavez-vous souvent les mains et limitez les contacts. En cas de symptômes, appelez votre "
           "médecin avant de vous déplacer.",
           [1, 2, 3, 4, 5, 6, 9, 12, 13], [4, 6, 9, 12, 13]),
    "C8": ("Risques pour la santé animale et végétale",
           "N'approchez pas les animaux malades ou morts et signalez-les. Ne consommez pas de produits suspects.",
           [1, 2, 4, 6, 12, 13], [4, 6, 9, 12, 13]),
    "C9": ("Pollutions",
           "Évitez la zone polluée. Ne buvez pas l'eau du robinet si les autorités le demandent. "
           "Gardez les enfants à l'intérieur.",
           [1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13], [4, 6, 9, 11, 12, 13]),
    "C10": ("Catastrophes liées aux grands rassemblements",
            "Restez calme, éloignez-vous des mouvements de foule et suivez les consignes des agents "
            "de sécurité et les sorties indiquées.",
            [1, 2, 3, 4, 6, 7, 8, 10, 11, 12, 13], _REHAB),
}


def _territoires(db: Session) -> dict[tuple[str, str], Territoire]:
    repo = TerritoireRepository(db)
    found = {(t.type, t.nom): t for t in db.scalars(select(Territoire))}

    def ensure(type_: str, code: str | None, nom: str, lat: float, lng: float, parent: Territoire | None, demo=False) -> Territoire:
        territoire = found.get((type_, nom))
        if territoire is None:
            territoire = Territoire(nom=nom, type=type_, latitude=lat, longitude=lng, demo=demo)
            db.add(territoire)
            found[(type_, nom)] = territoire
        if code and not territoire.code:
            territoire.code = code
        if parent is not None and territoire.parent_id is None:
            territoire.parent_id = parent.id
        db.flush()
        return territoire

    national = ensure("national", NATIONAL[0], NATIONAL[1], NATIONAL[2], NATIONAL[3], None)
    wilaya = ensure("wilaya", WILAYA[0], WILAYA[1], WILAYA[2], WILAYA[3], national)
    for nom, (lat, lng) in COMMUNES.items():
        ensure("commune", None, nom, lat, lng, wilaya)
    for code, nom, lat, lng in WILAYAS_LIMITROPHES:
        voisine = ensure("wilaya", code, nom, lat, lng, national, demo=True)
        if repo.find_voisinage(wilaya.id, voisine.id) is None:
            repo.add_voisinage(wilaya.id, voisine.id)
    for a, b in VOISINAGE_COMMUNES:
        ta, tb = found[("commune", a)], found[("commune", b)]
        if repo.find_voisinage(ta.id, tb.id) is None:
            repo.add_voisinage(ta.id, tb.id)
    # Correction du centre de Barbacha (5,0 °E dans les premières versions).
    barbacha = found[("commune", "Barbacha")]
    if barbacha.longitude == 5.0:
        barbacha.latitude, barbacha.longitude = COMMUNES["Barbacha"]
    db.commit()
    return found


def _referentiel_modules(db: Session) -> None:
    modules = {m.numero: m for m in db.scalars(select(Module))}
    organismes = {o.nom.lower() for o in db.scalars(select(Organisme))}
    for numero, nom, nom_arabe, membres in MODULES:
        module = modules.get(numero)
        if module is None:
            module = modules[numero] = Module(numero=numero, nom=nom, nom_arabe=nom_arabe)
            db.add(module)
            db.flush()
        for nom_org, sigle in membres:
            if nom_org.lower() not in organismes:
                db.add(Organisme(nom=nom_org, sigle=sigle, module=module.nom, module_id=module.id, actif=True))
                organismes.add(nom_org.lower())

    types = {t.code for t in db.scalars(select(TypeCatastrophe))}
    for code, (libelle, consignes, *_rest) in TYPES.items():
        if code not in types:
            db.add(TypeCatastrophe(code=code, libelle=libelle, consignes=consignes))
    db.flush()

    _table_des_plans_approuves(db)
    _table_fixe(db, modules)
    _deux_phases(db)
    _comptes_rendus_rehabilitation(db)
    PlanRepository(db).parametres()
    db.commit()


def _comptes_rendus_rehabilitation(db: Session) -> None:
    """Contrôle de la levée : un plan en cours, passé en relèvement avant ce contrôle, n'a pas encore demandé le
    compte rendu de relèvement de ses modules mobilisés (il l'était à la levée). On le demande au démarrage pour
    que les PCF puissent le rédiger : la levée l'exige désormais. Idempotent (un compte rendu par plan, phase et module)."""
    from app.modules.plans.models import ModuleMobilise, Plan
    from app.modules.rapports.service import RapportService

    rapports = RapportService(db)
    plans = db.scalars(select(Plan).where(Plan.etat == "declenche", Plan.phase == "rehabilitation")).all()
    demandes = 0
    for plan in plans:
        modules = [mm.module for mm in db.scalars(
            select(ModuleMobilise).where(ModuleMobilise.plan_id == plan.id, ModuleMobilise.libere_le.is_(None))
        )]
        demandes += len(rapports.demander_comptes_rendus(plan, "rehabilitation", modules))
    if demandes:
        log.info("Contrôle de la levée : %s compte(s) rendu(s) de relèvement demandé(s) pour les plans en cours.", demandes)
    db.flush()


def _table_des_plans_approuves(db: Session) -> None:
    """Fiche 02 (décret 19-59, art. 10) : un plan approuvé avant que la table « type → modules » soit copiée avec lui
    garde la table lue jusqu'ici. Fait avant que `_table_fixe` la change, une seule fois par plan."""
    from app.modules.redaction.models import PlanOrsec

    table = [
        {"type_code": m.type_code, "etape": m.etape, "module_numero": m.module.numero}
        for m in db.scalars(select(ModuleParType).order_by(ModuleParType.type_code, ModuleParType.etape, ModuleParType.id))
        if m.etape in ("urgence", "rehabilitation")
    ]
    if not table:
        return
    faits = 0
    for plan in db.scalars(select(PlanOrsec).where(PlanOrsec.document_fige_le.is_not(None))):
        if plan.document_fige and "modules_par_type" not in plan.document_fige:
            plan.document_fige = {**plan.document_fige, "modules_par_type": table}
            faits += 1
    if faits:
        db.flush()
        log.info("Fiche 02 : table des modules copiée dans %s plan(s) déjà approuvé(s).", faits)


def _table_fixe(db: Session, modules: dict[int, Module]) -> None:
    """La table « type → modules » est toujours celle de TYPES (OC-11) : une base ancienne ou modifiée par un
    administrateur est remise aux valeurs fixes, et les lignes « premier envoi » disparaissent. Idempotent."""
    voulues = {
        (code, etape, modules[numero].id)
        for code, (_, _, intervention, rehab) in TYPES.items()
        for etape, numeros in (("urgence", intervention), ("rehabilitation", rehab))
        for numero in numeros
    }
    presentes = {(m.type_code, m.etape, m.module_id): m for m in db.scalars(select(ModuleParType))}
    en_trop = [m for cle, m in presentes.items() if cle not in voulues]
    for ligne in en_trop:
        db.delete(ligne)
    db.flush()
    manquantes = voulues - set(presentes)
    for code, etape, module_id in sorted(manquantes):
        db.add(ModuleParType(type_code=code, module_id=module_id, etape=etape))
    db.flush()
    if presentes and (en_trop or manquantes):
        log.info("Table type → modules remise aux valeurs fixes : %s ligne(s) retirée(s), %s ajoutée(s).",
                 len(en_trop), len(manquantes))


def _deux_phases(db: Session) -> None:
    """Sprint 5 : le plan a deux phases (urgence, relèvement). Base existante, sans perte :
    - les lignes « évaluation » de la table type → modules disparaissent (elles copiaient celles de l'intervention) ;
    - un plan en cours en phase « évaluation » revient en phase d'urgence ;
    - les comptes rendus faits à la levée (ancienne table comptes_rendus_module) sont recopiés, avec leur numéro,
      comme comptes rendus de la dernière phase du plan.
    Idempotent."""
    from sqlalchemy import inspect as inspecter, text

    supprimees = db.execute(delete(ModuleParType).where(ModuleParType.etape == "evaluation")).rowcount
    revenus = db.execute(text("UPDATE plans SET phase = 'urgence' WHERE phase = 'evaluation'")).rowcount
    recopies = 0
    if inspecter(db.connection()).has_table("comptes_rendus_module"):
        recopies = db.execute(text(
            "INSERT INTO comptes_rendus_phase (id, plan_id, phase, module_id, redacteur_id, etat, actions, "
            "ressources_humaines, moyens_materiels, bilan, difficultes, demande_le, remis_le, maj_le) "
            "SELECT c.id, r.plan_id, CASE WHEN p.phase = 'rehabilitation' THEN 'rehabilitation' ELSE 'urgence' END, "
            "c.module_id, c.redacteur_id, c.etat, c.actions, c.ressources_humaines, c.moyens_materiels, c.bilan, "
            "c.difficultes, r.cree_le, c.remis_le, c.maj_le "
            "FROM comptes_rendus_module c JOIN rapports_levee r ON r.id = c.rapport_id JOIN plans p ON p.id = r.plan_id "
            "WHERE NOT EXISTS (SELECT 1 FROM comptes_rendus_phase n WHERE n.id = c.id)"
        )).rowcount
    if recopies and db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT setval(pg_get_serial_sequence('comptes_rendus_phase', 'id'), "
                        "COALESCE((SELECT MAX(id) FROM comptes_rendus_phase), 1))"))
    if supprimees or revenus or recopies:
        log.info("Deux phases : %s ligne(s) « évaluation » retirée(s), %s plan(s) revenu(s) en intervention, "
                 "%s compte(s) rendu(s) recopié(s).", supprimees, revenus, recopies)
    db.flush()


def seed(db: Session) -> None:
    settings = get_settings()
    RoleService(db).sync_reference_data()
    _territoires(db)
    _referentiel_modules(db)
    migrer(db)
    # Zones à risque de la wilaya de Béjaïa (référentiel sourcé, comme les communes).
    from app.modules.risques.referentiel import synchroniser_zones

    synchroniser_zones(db)

    users = UserRepository(db)
    # L'administrateur gère une wilaya : celui du démarrage est rattaché à Béjaïa, comme les administrateurs
    # créés avant cette règle.
    wilaya = db.scalar(select(Territoire).where(Territoire.type == "wilaya", Territoire.nom == WILAYA[1]))
    if settings.seed_admin_password and users.count_active_with_role(RoleCode.ADMIN) == 0:
        _ensure_user(db, "Administrateur — wilaya de Béjaïa", settings.seed_admin_email, settings.seed_admin_password,
                     RoleCode.ADMIN, territoire=wilaya)
    for admin in db.scalars(select(User).where(User.role_code == RoleCode.ADMIN, User.territoire_id.is_(None))):
        admin.territoire_id = wilaya.id
    db.commit()

    if settings.seed_demo_data:
        if settings.demo_password:
            seed_demo(db, settings.demo_password)
        else:
            log.warning("DEMO_PASSWORD absent de .env : comptes de démonstration non créés.")
    # OC-10 : chaque compte de module existant reçoit sa désignation du semestre en cours (droits inchangés).
    reprendre_designations(db)


def reprendre_designations(db: Session) -> None:
    from app.modules.designations.bascule import CycleService

    CycleService(db).reprendre(demarrage=True)


# ---------------------------------------------------------------------- démonstration


def _ensure_user(
    db: Session,
    nom: str,
    email: str,
    password: str,
    role: str,
    module: Module | None = None,
    territoire: Territoire | None = None,
    disponible: bool = False,
    password_hash: str | None = None,
    telephones: bool = False,
) -> User:
    """Crée le compte s'il manque ; complète seulement les rattachements absents d'un compte existant.
    Avec telephones=True (démonstration), deux numéros fictifs sont posés s'ils manquent, et le nom d'un compte
    de démonstration (« … (démo) ») suit celui du seed (ex. vrai titre du PCF au lieu de « Directeur du module 3 »)."""
    repo = UserRepository(db)
    user = repo.get_by_email(email)
    tel1, tel2 = telephones_fictifs(email) if telephones else (None, None)
    if user is None:
        return repo.add(
            User(
                nom_complet=nom,
                email=email,
                telephone=tel1,
                telephone2=tel2,
                mot_de_passe_hash=password_hash or hash_password(password),
                role_code=role,
                module_id=module.id if module else None,
                territoire_id=territoire.id if territoire else None,
                disponible=disponible,
                actif=True,
            )
        )
    if user.role_code == role:
        if module is not None and user.module_id is None:
            user.module_id = module.id
        if territoire is not None and user.territoire_id is None:
            user.territoire_id = territoire.id
        if telephones and not user.telephone:
            user.telephone = tel1
        if telephones and not user.telephone2:
            user.telephone2 = tel2
        # Le nom porte le titre du module du seed : pas de renommage si l'administrateur a changé le module du compte.
        if telephones and user.nom_complet != nom and user.nom_complet.endswith("(démo)") \
                and (module is None or user.module_id == module.id):
            user.nom_complet = nom
        db.commit()
    return user


def _moyens_demo(db: Session, commune: Territoire, modules: dict[int, Module], chef_lieu: bool = False) -> None:
    """Moyens matériels de démonstration d'une commune (ajoutés une seule fois, l'état n'est pas réinitialisé)."""
    existants = {m.designation for m in db.scalars(select(Moyen).where(Moyen.territoire_id == commune.id))}
    organismes = list(db.scalars(select(Organisme).where(Organisme.actif.is_(True)).order_by(Organisme.id)))
    for numero, liste in MOYENS_DEMO.items():
        module = modules.get(numero)
        candidats = [o for o in organismes if module and o.module_id == module.id]
        if not candidats:
            continue
        sigle = ORGANISME_DES_MOYENS.get(numero)
        organisme = next((o for o in candidats if o.sigle == sigle), candidats[0])
        for designation, type_, etat in liste + (MOYENS_CHEF_LIEU.get(numero, []) if chef_lieu else []):
            if designation not in existants:
                db.add(Moyen(designation=designation, type=type_, etat=etat, organisme_id=organisme.id,
                             territoire_id=commune.id, commune=commune.nom))
    db.commit()


def _retirer_communes_test(db: Session) -> None:
    """Bases créées avant le 3 novembre 2026 : les communes fictives A à E et leurs comptes sont désactivés
    (rien n'est supprimé : signalements, plans et journal restent consultables)."""
    for commune in db.scalars(select(Territoire).where(Territoire.nom.in_(COMMUNES_TEST), Territoire.actif.is_(True))):
        commune.actif = False
        for user in db.scalars(select(User).where(User.territoire_id == commune.id, User.actif.is_(True))):
            user.actif = False
        log.info("Commune de test retirée : %s", commune.nom)
    db.commit()


def seed_demo(db: Session, password: str) -> None:
    """Démonstration sur de vraies communes : à El Kseur et à Béjaïa, un PCO et un agent pour chacun des
    13 modules, le président de l'APC et un citoyen ; le PCF du module 1 de la wilaya, les walis et le ministre."""
    _retirer_communes_test(db)
    found = {(t.type, t.nom): t for t in db.scalars(select(Territoire))}
    wilaya = found[("wilaya", WILAYA[1])]
    national = found[("national", NATIONAL[1])]
    modules = {m.numero: m for m in db.scalars(select(Module))}
    # Même mot de passe pour tous les comptes de démonstration : haché une seule fois.
    hashed = hash_password(password)

    def ensure(*args, **kwargs) -> User:
        return _ensure_user(db, *args, password_hash=hashed, telephones=True, **kwargs)

    ensure("Ministre de l'Intérieur (démo)", "ministre@cadm.dz", password, RoleCode.MINISTRE, territoire=national)
    ensure("Wali de Béjaïa (démo)", "wali@cadm.dz", password, RoleCode.WALI, territoire=wilaya)
    for code, nom, *_ in WILAYAS_LIMITROPHES:
        ensure(f"Wali de {nom} (démo)", f"wali.{code}@cadm.dz", password, RoleCode.WALI, territoire=found[("wilaya", nom)])
    # PCF : le directeur du module 1 de la wilaya reçoit les situations hors de contrôle de tous les modules.
    # Chaque PCF porte le vrai titre de l'autorité du module (ex. « Directeur de la Santé et de la Population »).
    ensure(f"{titre_autorite(1, 'wilaya')} — Béjaïa (démo)", "directeur.m1@cadm.dz", password,
           RoleCode.DIRECTEUR_MODULE, modules[1], wilaya)
    # Sprint 3 : un PCF de wilaya par module (rédaction du plan de wilaya) et le secrétaire général de la wilaya.
    for numero, module in sorted(modules.items()):
        if numero != 1:
            ensure(f"{titre_autorite(numero, 'wilaya')} — Béjaïa (démo)", f"directeur.m{numero}@cadm.dz", password,
                   RoleCode.DIRECTEUR_MODULE, module, wilaya)
    ensure("Secrétaire général — wilaya de Béjaïa (démo)", "sg.wilaya@cadm.dz", password, RoleCode.SECRETAIRE_GENERAL, territoire=wilaya)

    for slug, nom in COMMUNES_DEMO:
        commune = found[("commune", nom)]
        for numero, module in sorted(modules.items()):
            ensure(f"PCO module {numero} — {nom} (démo)", f"resp.m{numero}.{slug}@cadm.dz", password,
                   RoleCode.RESPONSABLE_MODULE, module, commune)
            ensure(f"Agent module {numero} — {nom} (démo)", f"agent.m{numero}.{slug}@cadm.dz", password,
                   RoleCode.AGENT_MODULE, module, commune, disponible=True)
            # Agents de terrain supplémentaires (surtout la Protection civile) : agent2.m1.elkseur, agent3.m1…
            for rang in range(2, agents_du_module(numero) + 1):
                ensure(f"Agent {rang} module {numero} — {nom} (démo)", f"agent{rang}.m{numero}.{slug}@cadm.dz", password,
                       RoleCode.AGENT_MODULE, module, commune, disponible=True)
        _moyens_demo(db, commune, modules, chef_lieu=slug == "bejaia")
        ensure(f"Président de l'APC — {nom} (démo)", f"apc.{slug}@cadm.dz", password, RoleCode.PRESIDENT_APC, territoire=commune)
        ensure(f"Citoyen — {nom} (démo)", f"citoyen.{slug}@cadm.dz", password, RoleCode.CITOYEN, territoire=commune)
        # PCF propre à la commune : prévenu avant celui de la wilaya pour les incidents de la commune.
        # Titre de niveau commune : le président de l'APC tient la place du wali (modules 2 et 4).
        ensure(f"{titre_autorite(1, 'commune')} — commune de {nom} (démo)", f"pcf.{slug}@cadm.dz", password,
               RoleCode.DIRECTEUR_MODULE, modules[1], commune)
        # Sprint 3 : un PCF par module dans la commune (il remplit la fiche de son module) et le secrétaire général.
        for numero, module in sorted(modules.items()):
            if numero != 1:
                ensure(f"{titre_autorite(numero, 'commune')} — commune de {nom} (démo)", f"pcf.m{numero}.{slug}@cadm.dz",
                       password, RoleCode.DIRECTEUR_MODULE, module, commune)
        ensure(f"Secrétaire général — commune de {nom} (démo)", f"sg.{slug}@cadm.dz", password,
               RoleCode.SECRETAIRE_GENERAL, territoire=commune)
    # Aucun plan ORSEC rédigé d'avance : la démonstration part de zéro (le secrétaire général le rédige).
    _retirer_plan_exemple(db)
    # OC-10 : les comptes de démonstration à rôle de module reçoivent leur désignation du semestre en cours. Un compte
    # dont la désignation a pris fin (bascule) reste sans rôle : _ensure_user ne remet pas le rôle d'un compte existant.
    reprendre_designations(db)


# ---------------------------------------------------------------------- plan ORSEC rédigé (démonstration)

_PRENOMS = ["Amine", "Lila", "Karim", "Nadia", "Yacine", "Sonia", "Rafik", "Meriem", "Samir", "Kahina", "Walid", "Imane",
            "Farid", "Dalila", "Hakim", "Souad", "Nassim", "Lamia", "Mourad", "Yasmine"]
_NOMS = ["Haddad", "Mansouri", "Belkacem", "Ait Ali", "Benali", "Ouali", "Zerrouki", "Hamidi", "Saidi", "Brahimi",
         "Meziane", "Cherif", "Amrani", "Djebbar", "Lounis", "Rahmani", "Taleb", "Yahiaoui", "Kaci", "Bouzid"]


def _personne_fictive(i: int, fonction: str, organisme: str) -> dict:
    """Personne fictive (démonstration) avec deux numéros distincts et uniques."""
    return {
        "nom": _NOMS[i % len(_NOMS)], "prenom": _PRENOMS[(i * 7) % len(_PRENOMS)], "fonction": fonction,
        "organisme": organisme, "telephone": f"0550{i:06d}", "telephone2": f"0770{i:06d}", "email": "",
    }


def _est_personne_fictive(p: dict | None) -> bool:
    t1, t2 = (p or {}).get("telephone", ""), (p or {}).get("telephone2", "")
    return t1.startswith("0550") and t2.startswith("0770") and t1[4:] == t2[4:]


def _retirer_plan_exemple(db: Session) -> None:
    """Retire le plan d'exemple (personnes fictives) chargé par d'anciennes versions de la démonstration."""
    from app.modules.redaction.models import PlanOrsec

    for plan in list(db.scalars(select(PlanOrsec))):
        if plan.fiches and all(_est_personne_fictive(f.responsable) for f in plan.fiches if f.responsable) \
                and any(f.responsable for f in plan.fiches):
            db.delete(plan)
    db.commit()


def plan_orsec_exemple(db: Session, commune: Territoire) -> None:
    """Jeu d'essai des tests (pas chargé en démonstration) : El Kseur, version 1 en vigueur (13 fiches validées)
    et version 2 en cours de rédaction. Les personnes sont les comptes du module dans la commune : le PCF
    responsable, le PCO et le premier agent suppléants, les autres agents mobilisables."""
    from datetime import UTC, date, datetime, timedelta

    from app.modules.redaction.models import FichePlan, PlanOrsec
    from app.modules.redaction.referentiel import MISSIONS_TYPE
    from app.modules.redaction.service import RedactionService

    if db.scalar(select(PlanOrsec).where(PlanOrsec.territoire_id == commune.id)) is not None:
        return
    users = UserRepository(db)
    sg = users.get_by_email("sg.elkseur@cadm.dz")
    apc = users.get_by_email("apc.elkseur@cadm.dz")
    if sg is None or apc is None:
        return
    modules = list(db.scalars(select(Module).order_by(Module.numero)))
    now = datetime.now(UTC)
    v1 = PlanOrsec(territoire_id=commune.id, niveau="commune", version=1, etat="en_vigueur", ouvert_par_id=sg.id,
                   ouvert_le=now - timedelta(days=400), soumis_le=now - timedelta(days=380), decide_par_id=apc.id,
                   decide_le=now - timedelta(days=370), arrete_numero="12/2025", en_vigueur_le=now - timedelta(days=370))
    v2 = PlanOrsec(territoire_id=commune.id, niveau="commune", version=2, etat="en_redaction", ouvert_par_id=sg.id,
                   echeance=date.today() + timedelta(days=20))
    db.add_all([v1, v2])
    db.flush()
    service = RedactionService(db)
    for module in modules:
        comptes = users.active({RoleCode.DIRECTEUR_MODULE}, {module.id}, {commune.id})
        pco = users.active({RoleCode.RESPONSABLE_MODULE}, {module.id}, {commune.id})
        agents = users.active({RoleCode.AGENT_MODULE}, {module.id}, {commune.id})
        pcf = comptes[0] if comptes else None
        if pcf is None or not pco or len(agents) < 2:
            continue
        for plan in (v1, v2):
            # Version 2 : les modules 1 à 4 ont remis leur fiche (le 1 est validé), les autres sont à remplir.
            etat = "validee" if plan is v1 or module.numero == 1 else "remise" if module.numero <= 4 else "a_remplir"
            fiche = FichePlan(plan_id=plan.id, module_id=module.id, etat=etat, redacteur_id=pcf.id,
                              missions=list(MISSIONS_TYPE.get(module.numero, [])))
            db.add(fiche)
            db.flush()
            db.refresh(fiche)
            fiche.responsable = service.personne_du_compte(pcf, fiche, "Responsable du module")
            fiche.suppleants = [service.personne_du_compte(pco[0], fiche, "Suppléant"),
                                service.personne_du_compte(agents[0], fiche, "Suppléant", "maitrise")]
            fiche.membres = [service.personne_du_compte(a, fiche, "Agent d'intervention") for a in agents[1:]]
            fiche.remise_le = now if etat != "a_remplir" else None
            fiche.validee_le = now if etat == "validee" else None
    db.commit()
