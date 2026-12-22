# Tâche 99 : le plan de wilaya imprimé contenait du texte de commune

Branche `suite13-99-canevas-wilaya`, partie de `main` (`0d01fb1`). `main` n'est pas touché. Rien ne change côté serveur.

## Ce qui est corrigé

- **Fiche 04** (4.ب-1, 4.ب-2, 4.ج) : deux textes, un par niveau, recopiés du canevas. Ils sont dans
  `frontend/src/domain/canevas.json`, comme les autres textes officiels ; un test vérifie qu'ils viennent du bon canevas.
- La fiche 04 passe de deux à **trois feuilles** : le texte complet du canevas ne tenait pas sur une seule page.
  Le sommaire et les numéros de page suivent tout seuls.
- **PCO** : dans un plan de wilaya, il est dirigé par « مدير الحماية المدنية للولاية » (décret, art. 31). Corrigé aux trois
  endroits. La commune garde « رئيس وحدة الحماية المدنية ».
- **Organismes du PCF de wilaya** : la liste est celle du canevas (6.أ-1). Sonatrach, le Croissant-Rouge et l'ADE, qui n'y
  sont pas, ont disparu.
- **Références légales** : la loi 24-04 remplace la loi 04-20, abrogée par son article 91. Le décret 19-59 reste.

## Tests

- Nouveau : `tests/test_suite13_canevas_niveaux.py` (8 tests), avec `tests/rendre_feuilles.mjs` qui rend les vraies feuilles
  sans navigateur. Un contrôle par niveau : tout le texte attendu, et aucun texte de l'autre niveau.
- Lancés avec les neuf fichiers voisins : **100 réussis, 0 échec**. `tsc` propre, `lint` : les 3 avertissements déjà là.
- **Hauteur des feuilles** : mesurée avec un moteur de mise en page (WeasyPrint, pas un vrai navigateur), document vide de
  données. Fiche 04 : 85 % de la page au plus ; fiche 06 : 97 %. Quatre sortes de feuilles que je n'ai pas touchées
  dépassent (sommaire 103 %, fiche 07 chaînes et missions, fiche 08) ; la réduction automatique déjà en place à
  l'impression (jusqu'à 60 %) les ramène dans la page. À vérifier une fois dans Chrome.

## Points à valider

1. **Commune, 4.ب-2** : le canevas donne cinq cas de déclenchement, l'article 35 du décret trois. J'ai gardé les cinq du
   canevas (les trois du décret y sont). Dis-moi si tu veux seulement ceux du décret.
2. **Titre arabe de la loi 24-04** : le dépôt n'a que la version française. J'ai repris le titre annoncé par la Radio
   algérienne lors du vote au Conseil de la nation. À comparer au Journal officiel en arabe.
3. **Organigramme 4.أ de wilaya** : le canevas y montre aussi la commission interministérielle, la Délégation nationale aux
   risques majeurs et la commission intersectorielle. L'application affiche une version simplifiée ; non demandé, non changé.
4. **Commune, module 6** : le canevas cite aussi « فرع شركة نفطال على مستوى البلدية », absent de la liste de la commune. Non
   demandé, non changé.
