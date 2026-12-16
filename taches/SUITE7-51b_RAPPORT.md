# Suite 7, complément de la tâche 51 : dossier d'approbation d'un plan communal

Branche `suite7-51b-dossier-approbation`, partie de `suite7-53-integration`.

D'après le vrai dossier d'approbation décrit par le chef de projet (16/12) : délibération de l'APC visée par le chef
de daïra, arrêté de désignation des responsables des 13 modules, arrêté d'approbation sur proposition du chef de
l'unité de la Protection civile, fiche « التأشيرة » (case du wali, puis case du secrétariat signée en dernier) et
tableau « التحيين ». Le dossier réel (vraies signatures) n'a pas été transmis : les essais n'utilisent que des images
fictives marquées « SPÉCIMEN ».

## Fait

1. **Secrétariat du plan.** Le directeur (PCF) du module 1 d'une commune reçoit « Mon cachet et ma signature »
   (qualité `secretariat`). Après le visa du wali, il signe et cachète le plan (POST
   `/api/plans-orsec/{id}/visa-secretariat`) : copie figée `secretariat` (comme l'approbation et le visa), journal
   `PLAN_ORSEC_VISA_SECRETARIAT`, l'état du plan ne change pas. Refus : autre compte 403/404, avant le visa ou deuxième
   fois 409, sans cachet ni signature 422. Il est prévenu au visa (notification, français et arabe) et signe depuis
   son profil (« Plans à signer pour le secrétariat »).
2. **Fiche « التأشيرة ».** Case du wali, puis, en dernier, case « أمانة مخطط تنظيم النجدة للبلدية : رئيس وحدة الحماية
   المدنية » avec le cachet et la signature figés (« …… » tant qu'il n'a pas signé).
3. **Chef de daïra.** Ligne « تأشيرة رئيس الدائرة على المداولة (الوصاية) » dans les pièces de la fiche 10 : toujours
   « …… », car l'application n'a ni rôle ni territoire de daïra.
4. **Tableau « التحيين ».** Rempli d'après les versions approuvées du plan (visa du wali, ou approbation pour un plan
   d'avant la règle du visa) : n° de fiche, date, révision (version et arrêté), modification (modules dont la fiche a
   changé par rapport à la version précédente, et quoi : responsable, suppléants, membres, missions, moyens).
5. **Actes signés joints.** L'autorité du territoire joint les scans de la délibération, de l'arrêté de désignation
   des responsables des 13 modules et de l'arrêté d'approbation (PDF, JPEG, PNG ; même stockage que les scans de L5),
   du dépôt pour approbation jusqu'à l'archivage ; lecture avec les droits du plan entier. Liens dans la fiche 10.

Tests : `backend/tests/test_suite7_dossier_approbation.py` (8 tests) ; `test_suite7_cachet_signature.py` adapté (le
PCF du module 1 dépose désormais, le PCF du module 2 reste refusé).

## Choix de l'application (à faire valider)

- **Pas de compte de daïra** : la case du chef de daïra reste « …… ». Aucun rôle ajouté, comme demandé.
- **Secrétariat = directeur du module 1 de la commune** : seulement pour un plan communal. Pour un plan de wilaya,
  rien n'est ajouté (le dossier décrit est communal).
- **Cachet et signature exigés** pour signer le secrétariat (l'acte n'est que cela) ; une seule signature par version.
- **Actes signés facultatifs** : l'approbation ne les exige pas (seuls la délibération et le scan du plan restent
  obligatoires, comme en L5).
- **N° de fiche du tableau « التحيين »** : déduit des champs changés (responsable et suppléants → 03 et 09, missions →
  07, moyens → 08 et 09, membres → 09), d'après le rendu actuel du plan. Première version : « كل البطاقات ».
- L'arrêté d'approbation « sur proposition du chef de l'unité de la Protection civile » n'a pas d'effet dans
  l'application : la proposition n'est pas enregistrée.
