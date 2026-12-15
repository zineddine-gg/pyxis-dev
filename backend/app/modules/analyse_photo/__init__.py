"""Suite 5, tâche 33 : analyse des photos des signalements par le modèle de vision local (aide à la vérification).

L'analyse ne décide rien : elle ne confirme, ne rejette, ne classe, ne route et ne retarde aucun signalement, et ne
change ni son type ni sa gravité. Seul le PCO de la Protection civile (module 1) confirme ou rejette un signalement.
Elle se fait après l'envoi du signalement, en tâche de fond ; IA éteinte, lente ou en erreur, le signalement marche
exactement comme avant. Désactivée par défaut (ANALYSE_PHOTO_ACTIVE).
"""
