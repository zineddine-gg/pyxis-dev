"""Métriques au format Prometheus (/metrics), sans dépendance externe.

- cadm_http_requests_total{method, route, status} : nombre de requêtes ;
- cadm_http_request_duration_seconds{route} : histogramme des durées (latence des écrans cartographiques : KPI-05).
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict

import hmac

from fastapi import Depends, FastAPI, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)
_lock = threading.Lock()
_requests: dict[tuple[str, str, str], int] = defaultdict(int)
_durations: dict[str, list[float]] = defaultdict(list)


def _route(request: Request) -> str:
    route = request.scope.get("route")
    return getattr(route, "path", None) or "inconnue"


def enregistrer(method: str, route: str, status: int, duree: float) -> None:
    with _lock:
        _requests[(method, route, str(status))] += 1
        valeurs = _durations[route]
        valeurs.append(duree)
        if len(valeurs) > 5000:  # fenêtre glissante
            del valeurs[: len(valeurs) - 5000]


def percentile(route: str, p: float) -> float | None:
    with _lock:
        valeurs = sorted(_durations.get(route, []))
    if not valeurs:
        return None
    index = min(len(valeurs) - 1, max(0, round(p / 100 * len(valeurs) + 0.5) - 1))
    return valeurs[index]


def exposition() -> str:
    lignes = [
        "# HELP cadm_http_requests_total Requêtes HTTP traitées.",
        "# TYPE cadm_http_requests_total counter",
    ]
    with _lock:
        requetes = dict(_requests)
        durees = {k: list(v) for k, v in _durations.items()}
    for (method, route, status), n in sorted(requetes.items()):
        lignes.append(f'cadm_http_requests_total{{method="{method}",route="{route}",status="{status}"}} {n}')
    lignes += [
        "# HELP cadm_http_request_duration_seconds Durée des requêtes HTTP.",
        "# TYPE cadm_http_request_duration_seconds histogram",
    ]
    for route, valeurs in sorted(durees.items()):
        for borne in BUCKETS:
            lignes.append(f'cadm_http_request_duration_seconds_bucket{{route="{route}",le="{borne}"}} {sum(1 for v in valeurs if v <= borne)}')
        lignes.append(f'cadm_http_request_duration_seconds_bucket{{route="{route}",le="+Inf"}} {len(valeurs)}')
        lignes.append(f'cadm_http_request_duration_seconds_sum{{route="{route}"}} {sum(valeurs):.6f}')
        lignes.append(f'cadm_http_request_duration_seconds_count{{route="{route}"}} {len(valeurs)}')
    return "\n".join(lignes) + "\n"


def installer(app: FastAPI) -> None:
    @app.middleware("http")
    async def _mesure(request: Request, call_next):
        debut = time.perf_counter()
        response = await call_next(request)
        if request.url.path != "/metrics":
            enregistrer(request.method, _route(request), response.status_code, time.perf_counter() - debut)
        return response

    # Import ici : dependencies importe la base et les comptes, chargés après ce module.
    from app.core.access.dependencies import _bearer, get_own_account
    from app.core.access.permissions import RoleCode
    from app.core.config import get_settings
    from app.core.database import get_db
    from app.core.exceptions import PermissionDeniedError

    def acces_metrics(
        credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)
    ) -> None:
        """Suite 3, tâche 21 : les compteurs révèlent l'activité de chaque route ; réservés à l'administrateur
        connecté ou au collecteur qui présente METRICS_TOKEN. Sans jeton : 401 ; autre rôle : 403."""
        jeton = get_settings().metrics_token
        if jeton and credentials is not None and hmac.compare_digest(credentials.credentials, jeton):
            return
        user = get_own_account(credentials, db)
        if user.role_code != RoleCode.ADMIN:
            raise PermissionDeniedError("Accès refusé : métriques réservées à l'administrateur.")

    @app.get("/metrics", include_in_schema=False, dependencies=[Depends(acces_metrics)])
    def metrics() -> Response:
        return Response(exposition(), media_type="text/plain; version=0.0.4; charset=utf-8")
