from app.modules.scenarios_exercice import models  # noqa: F401
from app.modules.scenarios_exercice.router import router as scenarios_exercice_router

__all__ = ["scenarios_exercice_router", "models"]
