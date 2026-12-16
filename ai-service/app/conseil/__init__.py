"""Suite 6, tâche 42 : le conseiller (aide à la décision pendant un plan ORSEC), sur le modèle de `app/vision`.

Le serveur de l'application remet un dossier de situation déjà filtré (faits numérotés, sans nom ni téléphone), la
liste des actions, modules et articles autorisés, et les nombres présents dans le dossier. Le modèle (Ollama, sur nos
serveurs) répond dans un schéma JSON imposé ; la réponse est relue en mode strict puis chaque conseil est contrôlé :
ce qui cite un fait, un module, une action ou un article inconnu, ou un chiffre absent du dossier, est retiré et compté.
Le conseiller ne décide rien et ne déclenche rien : il propose, l'humain décide.
"""
