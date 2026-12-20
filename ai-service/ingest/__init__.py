"""Préparation des documents déposés dans l'application.

Le module `converters` transforme un fichier (.docx, .pdf, .doc, .xlsx, .md,
.txt) en blocs `text` / `row` prêts à être nettoyés puis découpés. Il est
volontairement indépendant de la base et du modèle d'embeddings afin de pouvoir
être appelé aussi bien à l'upload que par l'ingestion en ligne de commande.
"""

from ingest.converters import Block, convert

__all__ = ["Block", "convert"]
