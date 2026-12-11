"""Zones à risque de la wilaya de Béjaïa, tirées uniquement des documents remis par les autorités :

- Plan d'intervention « Inondation » 2024-2025 de la Direction de la protection civile (DPC) de Béjaïa :
  identification des zones inondables (fiche 03), points noirs de la ville de Béjaïa et oueds classés par
  commune (pages 5 à 11), photographies (pages 13-14), cartographies de la fiche 01 (vallée de la Soummam,
  couloir de l'oued Agrioun étudié par la Direction de l'hydraulique), barrages (page 4) ;
- Bilan de la campagne feux de forêts 2024 de la DPC de Béjaïa : feux les plus importants (page 5).

Le plan ne donne pas de coordonnées : quand OpenStreetMap situe le lieu cité dans sa commune, la zone reçoit un
cercle indicatif (EMPRISES, que le secrétaire général ajuste) ; sinon elle couvre toute la commune. Les zones
sont ajoutées une seule fois (une zone modifiée ou retirée n'est pas recréée). Les anciennes zones du
référentiel qui ne viennent pas de ces documents sont retirées, avec un motif.

OC-12 C3 (D29) : une ancienne zone que la Protection civile surveille ou interdit n'est pas retirée (son retrait arrêterait
la surveillance sans qu'elle le sache) ; le report est inscrit au journal, une fois par état posé.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.journal.models import Journal
from app.modules.journal.service import journaliser
from app.modules.risques.models import ETAT_NORMALE, ZoneRisque
from app.modules.territoires.models import Territoire

log = logging.getLogger("cadm.seed")

PLAN_INONDATION = "Plan d'intervention « Inondation » 2024-2025 — DPC de la wilaya de Béjaïa"
BILAN_FEUX_2024 = "Bilan de la campagne feux de forêts 2024 — DPC de la wilaya de Béjaïa"
RETRAIT_SUSPENDU = "ZONE_RETRAIT_SUSPENDU"
MOTIF_RETRAIT = ("Retirée du référentiel : les zones à risque reprennent désormais uniquement les documents de la "
                 "Protection civile de Béjaïa (plan inondation 2024-2025, bilan feux de forêts 2024).")

Emprise = tuple[float, float, int]

# Position OpenStreetMap (Nominatim, novembre 2026) des lieux cités, quand elle tombe dans la commune :
# (commune, libellé) -> (latitude, longitude, rayon indicatif en mètres).
EMPRISES: dict[tuple[str, str], Emprise] = {
    ("Béjaïa", "Arrière-port"): (36.7413, 5.0754, 400),             # route de l'Arrière-port
    ("Béjaïa", "Iryahen"): (36.7215, 5.0678, 500),
    ("Béjaïa", "Sidi Ali Lebhar"): (36.7217, 5.0686, 500),
    ("Béjaïa", "Rue de la Liberté"): (36.7517, 5.0676, 400),
    ("Béjaïa", "Bir Slam"): (36.7259, 5.0571, 500),
    ("Béjaïa", "Sidi Ahmed"): (36.7611, 5.0614, 600),
    ("Béjaïa", "Siège de la wilaya"): (36.7510, 5.0675, 200),
    ("Béjaïa", "Cité Tobal"): (36.7502, 5.0716, 400),
    ("Béjaïa", "Pont Scala"): (36.7328, 5.0674, 300),               # pont de la RN9
    ("Béjaïa", "Quartier Tala Merkha"): (36.7549, 5.0408, 500),
    ("Aokas", "Tala Khaled"): (36.6406, 5.2212, 500),
    ("Tichy", "Cité Bensaid (Baccaro)"): (36.6561, 5.1912, 600),     # village de Baccaro
    ("El Kseur", "Cité des Martyrs (Berchiche)"): (36.6875, 4.8555, 500),
    ("Ouzellaguen", "Centre-ville RN26 (Ifri)"): (36.5503, 4.5527, 600),
    ("Darguina", "Aït Anane"): (36.5889, 5.3388, 500),
    ("Akbou", "Bouzzeroual (oued Illoula)"): (36.4720, 4.5013, 1000),  # oued Illoula
    ("Oued Ghir", "Ibourassen"): (36.7122, 4.9943, 500),
    ("Tichy", "Oued Djemaa"): (36.6332, 5.1766, 1200),
    ("Bouhamza", "Barrage de Tichy-Haf"): (36.4297, 4.6510, 800),
    ("Kherrata", "Barrage d'Ighil Emda"): (36.4748, 5.2708, 800),
    # Feux : rayon du disque de même surface que la superficie brûlée (arrondi, 300 m au moins).
    ("Ouzellaguen", "Ighbane"): (36.5566, 4.5458, 300),
    ("Ouzellaguen", "Fournane"): (36.5614, 4.5559, 500),
    ("Ouzellaguen", "Sidi Younes"): (36.5396, 4.5868, 500),
    ("Akfadou", "Mezouara"): (36.6508, 4.6051, 700),
}


def _pi(detail: str) -> tuple[str, str]:
    return (f"{PLAN_INONDATION}, {detail}", "")


def _ff(detail: str) -> tuple[str, str]:
    return (f"{BILAN_FEUX_2024}, {detail}", "")


_F03 = _pi("fiche 03, identification des zones inondables, p. 36")
_P11 = _pi("inondation en milieu urbain, points noirs, p. 11")
_PHOTOS = _pi("photographies, p. 13-14")
_FEUX = _ff("les feux les plus importants, p. 5")

# (commune, type, niveau de risque, libellé, description, communes concernées, sources)
_ZONES: list[tuple[str, str, str, str, str, list[str], list[tuple[str, str]]]] = []


def _zone(commune: str, type_code: str, niveau: str, libelle: str, description: str, sources: list[tuple[str, str]],
          communes: list[str] | None = None) -> None:
    _ZONES.append((commune, type_code, niveau, libelle, description, communes or [commune], sources))


_ZONE_F03 = "Zone inondable identifiée par le plan d'intervention inondation de la wilaya (fiche 03)."

# ---------------------------------------------------------------------- C2 — fiche 03 : zones inondables
for _lieu, _detail, _sources in [
    ("Arrière-port", "", [_F03]),
    ("Carrefour Amriou", " La trémie du carrefour Amriw est systématiquement inondée (point noir, p. 11 ; "
     "photographies « Trémie Aamriw » et « Aamriw maison de culture », p. 13).", [_F03, _P11, _PHOTOS]),
    ("Zone Aboudaou", "", [_F03]),
    ("Square Sofia", "", [_F03]),
    ("Iryahen", "", [_F03]),
    ("Maison de correction", "", [_F03]),
    ("Sidi Ali Lebhar", "", [_F03]),
    ("Rue de la Liberté", " Le boulevard Amirouche connaît des charriages jusqu'au carrefour avec l'avenue de la "
     "Liberté (point noir, p. 11).", [_F03, _P11]),
    ("Bir Slam", "", [_F03]),
    ("Carrefour Naceria", " La cité Naciria est un point noir systématiquement inondé (p. 11).", [_F03, _P11]),
    ("Lakhmis (rue de la Liberté)", "", [_F03]),
    ("Sidi Ahmed", " Point noir systématiquement inondé (boulevard de l'ALN des Aurès, Sidi Ahmed, Krim-Belkacem, "
     "p. 11).", [_F03, _P11]),
    ("Carrefour route de Sétif", "", [_F03]),
    ("Siège de la wilaya", "", [_F03]),
    ("Cité Tobal", " Point noir systématiquement inondé (p. 11 ; photographie « Cité Tobal », p. 13).",
     [_F03, _P11, _PHOTOS]),
    ("Madala", "", [_F03]),
    ("Route de l'université Targa Ouzemour", " Le ruissellement des coteaux se concentre dans le secteur de "
     "l'université ; le quartier de Targa Ouzemour est un point noir (p. 11).", [_F03, _P11]),
    ("Pont Scala", "", [_F03]),
]:
    _zone("Béjaïa", "C2", "eleve", _lieu, _ZONE_F03 + _detail, _sources)

for _commune, _lieu, _detail, _sources in [
    ("Aokas", "Tala Khaled", " En aval de l'oued Zitoun, la rive est fortement occupée par des habitations "
     "(parfois illicites) avant la traversée de la RN9 (p. 9).", [_F03, _pi("oued Zitoun, p. 9")]),
    ("Tichy", "Cité Bensaid (Baccaro)", " Les deux rives de l'oued de la cité Ben Said sont habitées : risque "
     "d'inondation et de submersion, l'écoulement étant freiné par les bâtisses qui réduisent le lit (p. 8).",
     [_F03, _pi("commune de Tichy, p. 8")]),
    ("Souk El Tenine", "Lotissement", "", [_F03]),
    ("Souk El Tenine", "Cité 40 logements", "", [_F03]),
    ("Souk El Tenine", "Zone d'activité", "", [_F03]),
    ("Melbou", "Cité 08 Mai 45", "", [_F03]),
    ("Melbou", "Melbou centre", "", [_F03]),
    ("Melbou", "Lotissement Tizi El Oued", "", [_F03]),
    ("El Kseur", "Cité des Martyrs (Berchiche)", "", [_F03]),
    ("El Kseur", "RN26 — sens unique", " Photographies « Sens unique El-Kseur » et « Entrée sens unique El-Kseur » "
     "(p. 13).", [_F03, _PHOTOS]),
    ("Sidi Aïch", "Quartier de la gare", "", [_F03]),
    ("Ouzellaguen", "Centre-ville RN26 (Ifri)", "", [_F03]),
    ("Ouzellaguen", "Chef-lieu de la commune", "", [_F03]),
    ("Darguina", "Cité Saadane", "", [_F03]),
    ("Darguina", "Aït Anane", "", [_F03]),
    ("Kherrata", "Localité Bouderguinane", "", [_F03]),
    ("Kherrata", "Cité Ouzena", "", [_F03]),
    ("Draâ El Kaïd", "Cité El Malaab", "", [_F03]),
    ("Draâ El Kaïd", "Arrêt de bus de la localité Dradra", "", [_F03]),
    ("Akbou", "Bouzzeroual (oued Illoula)", "", [_F03]),
    ("Akbou", "Village Colonel Amirouche", "", [_F03]),
    ("Akbou", "Quartier Guendouza", "", [_F03]),
]:
    _zone(_commune, "C2", "eleve", _lieu, _ZONE_F03 + _detail, _sources)

# ---------------------------------------------------------------------- C2 — points noirs de la ville (p. 11)
_POINT_NOIR = "Point noir de la ville de Béjaïa : cité ou rue systématiquement inondable (p. 11)."
for _lieu, _detail in [
    ("Boulevard de l'ALN des Aurès et Krim-Belkacem", ""),
    ("Cités Ihaddaden, 600 logements et Douanière", ""),
    ("Quartier Tala Merkha", ""),
    ("Bab Louz et haute ville", " Les inondations des 10 et 11 novembre 2001 ont causé des pertes en vies humaines "
     "au centre-ville."),
]:
    _zone("Béjaïa", "C2", "eleve", _lieu, _POINT_NOIR + _detail, [_P11])

_zone("Béjaïa", "C2", "moyen", "Parc Mezaia Abdelkader", "Lieu inondé photographié par la Protection civile (p. 14).",
      [_PHOTOS])
_zone("Oued Ghir", "C2", "moyen", "Entrée d'Oued Ghir et RN26",
      "Lieux inondés photographiés par la Protection civile : « Entrée Oued Ghir », « RN 26 Oued Ghir », "
      "« Oued Ghir » (p. 13-14).", [_PHOTOS])
_zone("Oued Ghir", "C2", "moyen", "Ibourassen", "Lieu inondé photographié par la Protection civile (p. 13).",
      [_PHOTOS])

# ---------------------------------------------------------------------- C2 — grands oueds et cartographies
_zone("Béjaïa", "C2", "eleve", "Embouchure de la Soummam et plaine de l'aéroport",
      "Débits de plus de 4 000 m³/s à l'exutoire pour une crue centennale ; pente inférieure à 0,5 % et basses "
      "vallées mal drainées qui menacent les habitations des rives. Crues de 2002 (3 000 m³/s) et 2003 (2 700 m³/s). "
      "Les remblais réalisés entre l'amont de la piste d'envol et la voie d'évitement dévieraient une part du débit "
      "vers la zone à urbaniser au nord de l'aéroport. Carte de la fiche 01 (p. 18).",
      [_pi("l'inondabilité de l'oued Soummam, p. 10-11"), _pi("fiche 01, cartographie, p. 18")],
      ["Béjaïa", "Tala Hamza"])
_zone("El Kseur", "C2", "eleve", "Plaine de la Soummam à El Kseur",
      "Zone inondable de la vallée de la Soummam entre la RN12 et l'oued, au nord-est de la ville (cartographie de "
      "la fiche 01, p. 16).", [_pi("fiche 01, cartographie des zones inondables, p. 16")])
_zone("Sidi Aïch", "C2", "eleve", "Vallée de la Soummam à Sidi Aïch et Leflaye",
      "Zone inondable de la Soummam au droit de Sidi Aïch et de Leflaye (cartographie de la fiche 01, p. 17).",
      [_pi("fiche 01, cartographie des zones inondables, p. 17")], ["Sidi Aïch", "Leflaye"])
_zone("Akbou", "C2", "eleve", "Vallée de la Soummam à Akbou",
      "Zone inondable de la Soummam au droit d'Akbou (cartographie de la fiche 01, p. 24).",
      [_pi("fiche 01, cartographie des zones inondables, p. 24")])
_zone("Souk El Tenine", "C2", "eleve", "Oued Agrioun",
      "Forte inondabilité : remontée brusque des eaux pouvant atteindre un seuil critique, en particulier lors des "
      "lâchers du barrage d'Ighil Emda, et rive droite occupée (marché, salle omnisports). Forte érosion des berges "
      "et du lit ; en crue, risque de rupture du pont de la route de Derguina ; habitations limitrophes menacées en "
      "crue centennale ; ruptures répétées de la conduite d'eau potable de Béjaïa qui suit l'oued.",
      [_pi("commune de Souk El Tenine et Melbou, oued Agrioun, p. 9-10")],
      ["Souk El Tenine", "Melbou", "Darguina", "Kherrata"])
_zone("Kherrata", "C2", "eleve", "Couloir de l'oued Agrioun (Kherrata – Souk El Ténine)",
      "Zonage du risque de l'étude de protection du couloir Kherrata – Souk El Ténine contre les crues de l'oued "
      "Agrioun (ministère des Ressources en eau, Direction de l'hydraulique de la wilaya) : zones urbanisées en aléa "
      "fort, zones urbanisées en aléa faible à moyen, zones naturelles d'expansion des crues, enjeux particuliers.",
      [_pi("fiche 01, cartographie des zones inondables (étude DHW), p. 25-32")],
      ["Kherrata", "Darguina", "Souk El Tenine"])

# ---------------------------------------------------------------------- C2 — oueds par commune (p. 5-9)
for _commune, _niveau, _lieu, _description, _page in [
    ("Beni Ksila", "faible", "Oued Acif n'Tesemelah", "Fortes pentes (18 %) : crues en période hivernale. Faible "
     "occupation humaine : oued à faible inondabilité. Traverse la RN24 (dalot).", "p. 5"),
    ("Beni Ksila", "faible", "Oued Acif Iamaren (oued Kerrou)", "Rive gauche occupée par des habitations sur un terrain "
     "relativement inondable, près d'un thalweg : faiblement inondable, avec un risque de submersion.", "p. 6"),
    ("Beni Ksila", "faible", "Oued Beni Ksila (Iguer Amar)", "Pentes de plus de 10 % ; faible inondabilité, les "
     "habitations étant éloignées. Se jette dans la plage de Beni Ksila.", "p. 6"),
    ("Beni Ksila", "faible", "Oued Acif n'Taida", "Bassin d'environ 70 km², rives très larges et pratiquement "
     "inhabitées : faible inondabilité. Protection des rives (gabions, enrochement) souhaitable contre l'érosion "
     "et les transports solides en crue.", "p. 6"),
    ("Beni Ksila", "faible", "Oued Iharbiene", "En aval, rive droite occupée par des habitations, avec une hauteur "
     "de sécurité relativement acceptable.", "p. 6"),
    ("Beni Ksila", "faible", "Oued Ighzir Thimri (oued Aït Mendil)", "Bassin de 9,62 km², rives larges et "
     "inhabitées : faiblement inondable.", "p. 6"),
    ("Beni Ksila", "moyen", "Oued Ihalchiene", "Rive droite occupée par des habitations : un curage et un "
     "recalibrage de l'aval sont nécessaires pour écarter tout risque d'inondation.", "p. 6"),
    ("Toudja", "faible", "Oued Daas", "Plus grand bassin de la façade de Béjaïa (plus de 200 km², 40 km). Faible "
     "occupation humaine et dimensions du pont de la RN9 : faible inondabilité.", "p. 6"),
    ("Toudja", "moyen", "Oued M'Raidt", "Bassin de 40 km². Le dernier méandre passe par des habitations éparses, "
     "menacées en cas de crue importante : protection de la rive droite (enrochement, gabions) indispensable. "
     "Oued moyennement inondable.", "p. 7"),
    ("Toudja", "faible", "Oued N'tighzit", "Bassin de 5,7 km² ; rejette ses eaux à l'ouest du village Tighremt. "
     "Faible inondabilité.", "p. 7"),
    ("Toudja", "faible", "Oued Isbikhene", "Rives pratiquement inhabitées après la traversée de la RN9 : faible "
     "risque d'inondabilité.", "p. 7"),
    ("Béjaïa", "eleve", "Oued Saket", "Bassin de 51 km². L'exutoire couvre des zones inondables à forte "
     "submersion, avant la RN9 et après l'autoroute : zone classée inondable, urgence d'interdire toute "
     "construction. Recalibrage et protection des deux rives sur 600 à 700 m préconisés.", "p. 7"),
    ("Béjaïa", "faible", "Oued Icharafene", "Draine des zones rurales très pentues ; se jette à l'ouest de la plage "
     "de Boulimat. Faible inondabilité.", "p. 7"),
    ("Béjaïa", "moyen", "Oued Zebarbour", "Après la RN9, passe par quelques habitations éparses : en cas de fortes "
     "pluies, menace par ses forts charriages (plages de Boulimat).", "p. 7"),
    ("Béjaïa", "faible", "Oued Ighzer N'Sahel", "Se jette dans une petite plage pratiquement inhabitée : faible "
     "inondabilité.", "p. 7"),
    ("Tala Hamza", "eleve", "Oued N'themelahth (université d'Aboudaou)", "Zone classée inondable et marécageuse, "
     "réputée pour ses submersions en crue ; l'université Abderrahmane Mira d'Aboudaou a été plusieurs fois "
     "inondée. Réhabilitation du drainage préconisée.", "p. 7"),
    ("Boukhelifa", "faible", "Oued Djebira", "Terres agricoles de Djebira impraticables en crue (submersions). "
     "Débits importants mais faible occupation : zone faiblement inondable.", "p. 8"),
    ("Boukhelifa", "moyen", "Oued El Maghra", "Au village de Talendjast, la rive gauche est menacée (habitations), "
     "en particulier par les eaux de l'oued Ousafsaf ; une ferme en rive droite serait inondée en cas de fortes "
     "pluies. Oued moyennement inondable.", "p. 8"),
    ("Tichy", "eleve", "Chef-lieu de Tichy (cuvette)", "Topographie en cuvette qui amplifie la stagnation des "
     "eaux pluviales : plusieurs points noirs d'inondation, de stagnation et de débordement des oueds. Lieu "
     "inondable. Réhabilitation de l'assainissement, curage et gabionnage préconisés.", "p. 8"),
    ("Tichy", "moyen", "Oued Ihammachene", "À la sortie du chef-lieu (près du club Hammadites) : habitations éparses "
     "des deux rives érigées sur un terrain inondable.", "p. 8"),
    ("Tichy", "faible", "Oued Roumane", "Faible occupation humaine : oued faiblement inondable.", "p. 8"),
    ("Tichy", "faible", "Oued du château de la Comtesse", "Oued intermittent ; présence humaine faible, rives "
     "envahies par la végétation : curage et recalibrage nécessaires.", "p. 8"),
    ("Tichy", "faible", "Oued Djemaa", "Quelques habitations sur la rive gauche avant le pont de la RN9 ; risque "
     "faible (hauteur de sécurité de 6 m). Curage et protection de la rive gauche préconisés.", "p. 8-9"),
    ("Aokas", "faible", "Oued Zitoun", "Rives très larges, hauteur de sécurité importante : faiblement inondable. "
     "Risque d'éboulement et de glissement (bassin schisteux).", "p. 9"),
    ("Aokas", "moyen", "Oued Thikharroubine", "Le dalot de la RN9 (3 × 1,2 m) réduit l'écoulement et forme un "
     "ressaut en crue (Q20 de plus de 20 m³/s) : ouvrage sous-dimensionné, oued moyennement inondable.", "p. 9"),
    ("Aokas", "faible", "Oued Lotha", "Faible occupation en aval : faiblement inondable ; submersions et marécages "
     "en période de crue.", "p. 9"),
]:
    _zone(_commune, "C2", _niveau, _lieu, _description, [_pi(f"identification des principaux oueds, {_page}")])

# ---------------------------------------------------------------------- C2 — barrages (p. 4 ; fiche 03-01)
_zone("Bouhamza", "C2", "moyen", "Barrage de Tichy-Haf",
      "Barrage en béton (village de Mahfouda). Les lâchers des barrages déclenchent l'alerte n° 1 du plan "
      "d'intervention inondation (fiche 03-01).", [_pi("les barrages, p. 4"), _pi("fiche 03-01, p. 39")])
_zone("Kherrata", "C2", "moyen", "Barrage d'Ighil Emda",
      "Exploité par Sonelgaz. Ses lâchers font monter brusquement l'oued Agrioun ; les lâchers des barrages "
      "déclenchent l'alerte n° 1 du plan d'intervention inondation (fiche 03-01).",
      [_pi("les barrages, p. 4"), _pi("fiche 03-01, p. 39")])

# ---------------------------------------------------------------------- C4 — feux les plus importants de 2024
for _commune, _niveau, _lieu, _description in [
    ("Ouzellaguen", "eleve", "Ighbane", "Feu du 21/07/2024 (13 h 38) au 22/07 (12 h 00) : 21 ha (forêt, maquis, "
     "broussailles). Intervention : UPPC, Ouzellaguen, colonne mobile de la wilaya d'El Bayadh."),
    ("Ouzellaguen", "eleve", "Fournane", "Feu du 21/07/2024 (14 h 40) au 22/07 (12 h 00) : 67 ha. Intervention : "
     "colonne mobile 06, Ouzellaguen, Tazmalt, colonne mobile d'El Bayadh."),
    ("Ouzellaguen", "eleve", "Sidi Younes", "Feu du 21/07/2024 (14 h 52) au 22/07 (12 h 00) : 72 ha. Intervention : "
     "colonne mobile 06, Akbou, Seddouk, Chemini, colonne mobile d'El Bayadh."),
    ("Adekar", "eleve", "Aguemoune Oukardouche", "Feu du 10/08/2024 (11 h 59) au 12/08 (22 h 30) : 34 ha. "
     "Intervention : UPPC, colonnes mobiles 06 et 03, Adekar, El Kseur."),
    ("Barbacha", "moyen", "Boughidene", "Feu du 10/08/2024 (17 h 06) au 11/08 (08 h 20) : 7 ha de forêt. "
     "Intervention : Amizour, colonne mobile 03."),
    ("Akfadou", "eleve", "Mezouara", "Feu du 11/08/2024 (09 h 38) au 12/08 (22 h 30) : 145 ha. 20 familles évacuées "
     "à titre préventif, 15 personnes incommodées. Intervention : UPPC, colonnes mobiles 06 et 34, El Kseur, "
     "Sidi Aïch, Akfadou, Chemini, DRIFF 19."),
]:
    _zone(_commune, "C4", _niveau, _lieu, _description, [_FEUX])


# (niveau du territoire, nom, type, niveau de risque, libellé, description, emprise ou None, communes, sources)
ZONES_BEJAIA: list[tuple[str, str, str, str, str, str, Emprise | None, list[str], list[tuple[str, str]]]] = [
    ("commune", commune, type_code, niveau, libelle, description, EMPRISES.get((commune, libelle)), communes, sources)
    for commune, type_code, niveau, libelle, description, communes, sources in _ZONES
]


def synchroniser_zones(db: Session) -> int:
    """Ajoute les zones du référentiel absentes (même territoire, même libellé) et retire les anciennes zones du
    référentiel qui ne viennent pas des documents des autorités. Les zones saisies par un SG ne sont pas touchées."""
    territoires = {(t.type, t.nom): t for t in db.scalars(select(Territoire))}
    zones = list(db.scalars(select(ZoneRisque)))
    existantes = {(z.territoire_id, z.libelle.lower()) for z in zones}
    attendues: set[tuple[int, str]] = set()
    ajoutees = 0
    for niveau, nom, type_code, risque, libelle, description, emprise, communes, sources in ZONES_BEJAIA:
        territoire = territoires.get((niveau, nom))
        if territoire is None:
            continue
        attendues.add((territoire.id, libelle.lower()))
        if (territoire.id, libelle.lower()) in existantes:
            continue
        lat, lon, rayon = emprise if emprise else (None, None, None)
        db.add(ZoneRisque(
            territoire_id=territoire.id, type_code=type_code, niveau=risque, libelle=libelle, description=description,
            latitude=lat, longitude=lon, rayon_m=rayon, communes=list(communes),
            sources=[{"titre": titre, "url": url} for titre, url in sources], reference=True,
        ))
        ajoutees += 1
    retirees = suspendues = 0
    for zone in zones:
        if zone.reference and zone.actif and (zone.territoire_id, zone.libelle.lower()) not in attendues:
            if (zone.etat_surveillance or ETAT_NORMALE) != ETAT_NORMALE:
                suspendues += _retrait_suspendu(db, zone)
                continue
            zone.actif = False
            zone.motif_retrait = MOTIF_RETRAIT
            retirees += 1
    if ajoutees or retirees or suspendues:
        db.commit()
        log.info("Zones à risque du référentiel : %d ajoutées, %d retirées", ajoutees, retirees)
    return ajoutees


def _retrait_suspendu(db: Session, zone: ZoneRisque) -> int:
    """OC-12 C3 (D29) : zone surveillée ou interdite par la Protection civile, gardée en service. Avertissement à chaque
    démarrage ; journal une seule fois par état posé (même date de changement d'état). Renvoie 1 si le journal est
    écrit."""
    log.warning("Zone à risque %s « %s » gardée : la Protection civile l'a déclarée « %s ».",
                zone.id, zone.libelle, zone.etat_surveillance)
    depuis = zone.etat_modifie_le.isoformat() if zone.etat_modifie_le else None
    dernier = db.scalar(
        select(Journal).where(Journal.action == RETRAIT_SUSPENDU, Journal.objet_type == "zone_risque",
                              Journal.objet_id == zone.id).order_by(Journal.id.desc()).limit(1)
    )
    if dernier is not None and (dernier.details or {}).get("etat") == zone.etat_surveillance             and (dernier.details or {}).get("etat_depuis") == depuis:
        return 0
    journaliser(db, None, RETRAIT_SUSPENDU, "zone_risque", zone.id, libelle=zone.libelle, etat=zone.etat_surveillance,
                etat_depuis=depuis, motif="Zone retirée du référentiel, gardée tant que la Protection civile la surveille.")
    return 1
