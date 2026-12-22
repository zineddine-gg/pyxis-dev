# Tâche 98 : l'arabe dans les PDF du serveur

Branche `suite13-98-pdf-arabe`, partie de `main` (`0d01fb1`). `main` n'est pas touché.

## Ce qui est corrigé

Tout se passe dans `backend/app/modules/rapports/pdf.py`. Les quatre documents (rapport de levée, mise en alerte, point au
niveau supérieur, export du plan) en profitent sans autre changement.

- **Police** : DejaVu Sans (normal et gras), qui couvre l'arabe et le français. Elle est dans
  `backend/app/modules/rapports/polices/`, avec sa licence libre. Seules les lettres utilisées entrent dans chaque PDF.
- **Lettres liées** et sens de droite à gauche, grâce à `uharfbuzz`. Un texte qui commence en arabe est aligné à droite.
- **Textes mêlés** : une phrase arabe garde « RN26 » et les dates à leur place. Une phrase française qui contient de l'arabe
  avec un nombre (« Accès par الطريق رقم 26 puis… ») place aussi le nombre du bon côté (`fpdf2` seul se trompait).
- **Tableaux** : le texte va à la ligne au lieu d'être coupé (« ... »), l'arabe est à droite, les en-têtes se répètent à
  chaque page, et le tableau prend toute la largeur. Une case de plus de 35 lignes est coupée par « … ».
- Une ligne trop longue passe à la ligne au lieu de sortir de la page.

## Dépendances

`backend/requirements.txt` : `fpdf2>=2.8.8` (avant : 2.7) et `uharfbuzz>=0.50`.

- Essayé sous Linux avec Python 3.12.3 : `fpdf2` 2.8.8, 2.8.9 et 2.9.0, `uharfbuzz` 0.57.0.
- **Sur la station et sur le PC, il faut réinstaller les dépendances avant de relancer** (`mettre_a_jour.sh` le fait).
  Sans `uharfbuzz`, aucun PDF ne sort.

## Tests

- Nouveau : `tests/test_suite13_pdf_arabe.py` (15 tests). Le texte de chaque PDF est relu avec `tests/lire_pdf.py` ; tout
  « ? » ou carré vide est refusé.
- Huit fichiers de tests lisaient les PDF en latin-1 : ils passent par le même lecteur, avec les mêmes vérifications.
- Lancés : ces fichiers, plus les points supérieurs et les alertes : **146 réussis, 0 échec**. Puis `test_suite2_arabe.py`
  (12 réussis), après un renommage dans `rapports/pdf.py` : ce test prenait un texte du PDF pour un message du serveur. Une image de chaque document
  a été regardée.

## Points à valider

1. Le nom `latin1` reste comme alias : `plans/alerte_autorite.py` et `plans/points_superieurs.py` l'importent, et je n'ai
   pas touché à ces fichiers pour ne pas gêner la fusion. Leurs commentaires « ramené en latin-1 » sont à mettre à jour.
2. Les titres des documents restent en français : la tâche demandait que l'arabe saisi soit lisible, pas un PDF en arabe.
3. Le lot d'essai `scripts/plan_serveur.py` (scans « SPÉCIMEN ») garde son ancienne police : son texte est en français.
