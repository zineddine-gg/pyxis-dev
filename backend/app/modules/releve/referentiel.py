"""L5 : mesures de relèvement suivies pendant la phase de relèvement d'un plan.

La LISTE des mesures vient des textes (décision de l'utilisateur, AVIS_MANQUES_TEXTES n° 15) : décret 19-59, art. 18
(« assurer la continuité du fonctionnement des services essentiels », « assister les sinistrés à un retour à une vie
normale », « faciliter la reprise des activités économiques ») et loi 24-04, art. 80, qui reprend ces trois mesures et
ajoute le « soutien psychologique et des services de santé ». Les libellés ci-dessous reprennent ces termes.

Seule la RÉPARTITION entre les 13 modules (numéros de la fiche 06) est un choix de l'application (OC-15), à faire
valider : aucun texte ne dit quel module suit quelle mesure.
- services essentiels : énergie (6), travaux publics (8), eau potable (9), liaisons et télécommunications (11),
  transport (12) ;
- retour à une vie normale : solidarité et ravitaillement (5), hébergement provisoire (7) ;
- reprise des activités économiques : expertises, évaluation et bilan (13) — l'évaluation des dommages précède les aides
  (loi 24-04, art. 82 et 84) ; choix le plus discutable, à trancher par l'utilisateur ;
- soutien psychologique et santé : prise en charge médicale et psychologique (3).
Les libellés français servent au journal et au rapport de levée ; l'écran les traduit par leur code.
"""

from __future__ import annotations

MESURES: dict[str, dict] = {
    "services_essentiels": {
        "libelle": "Continuité du fonctionnement des services essentiels",
        "modules": (6, 8, 9, 11, 12),
    },
    "vie_normale": {"libelle": "Retour des sinistrés à une vie normale", "modules": (5, 7)},
    "reprise_economique": {"libelle": "Reprise des activités économiques", "modules": (13,)},
    "soutien_psy_sante": {"libelle": "Soutien psychologique et services de santé", "modules": (3,)},
}

ETATS: dict[str, str] = {"non_commence": "non commencée", "en_cours": "en cours", "fait": "faite"}

COMMENTAIRE_MAX = 1000
