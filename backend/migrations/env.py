"""
MIGRATIONS : configuration d'Alembic.

Rôle :   Relier Alembic à notre configuration (settings) et à nos modèles.
Règle :  Chaque module qui définit des tables doit être importé ici,
         sinon Alembic ne voit pas ses tables.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from app.platform.config import settings
from app.platform.database import Base

# Registre central : un import par module qui possède des tables.
from app.bootstrap import models as _models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Tables système PostGIS / Tiger Geocoder / Topology à ignorer systématiquement
POSTGIS_SYSTEM_TABLES = {
    "spatial_ref_sys", "edges", "faces", "place", "addr", "state", "county",
    "topology", "tract", "bg", "cousub", "addrfeat", "tabblock", "tabblock20",
    "countysub_lookup", "direction_lookup", "secondary_unit_lookup",
    "street_type_lookup", "featnames", "layer", "zcta5", "loader_variables",
    "zip_lookup_base", "geocode_settings", "county_lookup", "place_lookup",
    "pagc_rules", "pagc_lex", "pagc_gaz", "geocode_settings_default",
    "loader_platform", "zip_lookup_all", "zip_state_loc", "zip_state",
    "loader_lookuptables", "zip_lookup", "state_lookup",
}


def include_object(obj, name, type_, reflected, compare_to):
    # PostGIS crée ses propres tables : Alembic ne doit jamais les supprimer ni les modifier.
    if type_ == "table" and (
        name in POSTGIS_SYSTEM_TABLES
        or name.startswith("tiger")
        or name.startswith("topology")
    ):
        return False
    return True


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url.render_as_string(hide_password=False),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(settings.database_url)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
