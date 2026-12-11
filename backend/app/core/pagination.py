"""Pagination commune des listes HTTP : paramètres `?limit=` et `?offset=`.

Les routes gardent une réponse de type tableau ; la pagination se contente de
borner le nombre d'éléments renvoyés.

    @router.get("", response_model=list[XOut])
    def lister(page: Page = Depends(), ...):
        return service.list(..., limit=page.limit, offset=page.offset)
"""

from fastapi import Query

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


class Page:
    """Dépendance FastAPI qui valide et borne les paramètres de pagination."""

    def __init__(
        self,
        limit: int = Query(
            DEFAULT_LIMIT,
            ge=1,
            le=MAX_LIMIT,
            description=f"Nombre d'éléments à renvoyer (1 à {MAX_LIMIT}).",
        ),
        offset: int = Query(0, ge=0, description="Nombre d'éléments à ignorer."),
    ) -> None:
        self.limit = limit
        self.offset = offset
