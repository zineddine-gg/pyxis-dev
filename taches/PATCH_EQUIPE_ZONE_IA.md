# Patch pour l'équipe IA : zone d'évacuation proposée (suite 10, tâche 70)

Le code d'`ai-service` n'est pas dans ce dépôt. Ce document décrit la route à ajouter. **Sans elle, rien ne casse** :
le serveur CADM propose la zone par des règles (cercle selon le type et le niveau ThinkHazard), marquée « proposée par
les règles ». Réglages côté CADM : `ZONE_IA_ACTIVE=true` (éteint par défaut), `ZONE_IA_URL` (vide :
`AI_SERVICE_URL` + `/proposer-zone-evacuation`), `ZONE_IA_DELAI_SECONDES` (30 par défaut).

Décision du chef de projet (19/12) : l'IA **propose**, l'autorité (P/APC, wali ou son représentant) **décide** seule.
Pendant un exercice, la route n'est jamais appelée (IA d'aide muette, lot 1).

## Route

`POST /proposer-zone-evacuation`, JSON en entrée, JSON en sortie, réponse en moins de 30 secondes.

### Reçu (faits seulement)

```json
{
  "type_code": "C4",
  "type": "feu de forêt",
  "territoire": "El Kseur",
  "wilaya": "Béjaïa",
  "centre": {"latitude": 36.68, "longitude": 4.85, "source": "signalement"},
  "thinkhazard": {"aleas": {"WF": "HIG"}, "niveau_retenu": "HIG", "source": "ThinkHazard (GFDRR), données 2020"},
  "zones_risque": [{"id": 12, "libelle": "…", "type_code": "C4", "niveau": "eleve", "latitude": 36.7, "longitude": 4.8, "rayon_m": 900}],
  "cartes_ons": {"couvert": true, "cours_eau_m": 640, "constructions": 182, "equipements": {"education": 1},
                 "lieux": [{"nom": "Soummam", "distance_m": 650}]},
  "donnees_manquantes": ["relief", "foret"],
  "proposition_regles": {"mode": "cercle", "zone_id": null, "latitude": 36.68, "longitude": 4.85, "rayon_m": 1500},
  "bornes_rayon_m": [50, 20000]
}
```

- `centre.source` : `signalement` (lieu du signalement), `territoire` (centre de la commune ou de la wilaya, le lieu
  exact manque) ou absent.
- `cartes_ons` : seulement pour la commune d'El Kseur (`couvert: false` ailleurs). Les noms de `lieux` sont écrits tels
  qu'ils sont dans les cartes ONS (RGPH 2020).
- Jamais de nom de personne, de téléphone, d'identifiant de compte ni la description écrite par le citoyen.

### Rendu

```json
{
  "mode": "cercle",
  "zone_id": null,
  "latitude": 36.681,
  "longitude": 4.851,
  "rayon_m": 1800,
  "raison": "Feu de forêt, risque élevé à Béjaïa (ThinkHazard) : …",
  "raison_ar": "حريق غابة، خطر مرتفع في بجاية: …",
  "lieux_cites": ["El Kseur"],
  "donnees_manquantes": ["contour du massif forestier"]
}
```

- `mode` : `zone` (une des `zones_risque` reçues, par son `id`) ou `cercle` (centre et rayon).
- `raison` : 20 à 1 500 caractères, en français simple, qui dit pourquoi cette zone (type, niveau ThinkHazard, ce que
  montrent les cartes ONS). `raison_ar` : la même en arabe (facultative ; sans elle, l'écran arabe montre le français).
- `lieux_cites` : **tous** les noms de lieux écrits dans la raison. Ils doivent venir des données reçues (nom du
  territoire, de la wilaya, libellé d'une zone à risque, nom d'un lieu des cartes ONS).
- `donnees_manquantes` : ce qui aurait aidé et manque (6 au plus, 200 caractères chacune).

## Ce que le serveur CADM refuse (réponse « non conforme » : les règles répondent à sa place)

- un nom dans `lieux_cites` qui n'est pas dans les données reçues (**l'IA n'invente jamais un lieu ni un nom**) ;
- une `zone_id` qui n'est pas dans `zones_risque` ;
- un centre à plus de 10 km du centre reçu, un rayon hors de `bornes_rayon_m` ;
- une raison absente, trop courte ou trop longue ; un `mode` autre que `zone` ou `cercle`.

## Consignes pour le modèle (à mettre dans l'invite)

1. Pars du lieu du signalement et du type. Le niveau ThinkHazard élargit (élevé) ou réduit (faible) la zone.
2. Utilise les zones à risque saisies si l'une contient le lieu ; sinon un cercle.
3. Inondation : la zone englobe le cours d'eau proche. Feu de forêt : prévois large du côté du versant boisé, mais dis
   que le contour de la forêt manque.
4. Si une donnée manque, dis-le dans `donnees_manquantes` ; propose au moins un cercle.
5. N'écris aucun nom qui n'est pas dans les données reçues. Ne parle pas de textes de loi : c'est un choix de
   l'application (OC-15).
6. Ne choisis ni le motif ni les consignes : l'autorité les choisit.
