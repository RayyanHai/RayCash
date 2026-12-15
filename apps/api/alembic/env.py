"""Alembic environment configuration.

This file is the bridge between Alembic and our app. Alembic itself is
sync (Alembic 1.x is in transition to async support but the stable
pattern is still sync), so we use the sync Postgres driver URL even
though our app runs async.

We:
1. Import our settings to get the DB URL.
2. Import our Base + every model so Alembic can compare the model
   definitions against the live database schema.
3. Configure offline + online migration modes.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# IMPORTANT: import all models so they register with Base.metadata.
# Without this, autogenerate would produce empty migrations.
from app.core.config import get_settings
from app.db.base import Base
from app.models import *  # noqa: F401, F403  (imports all models)

# Alembic Config object, provides access to the alembic.ini values.
config = context.config

# Configure Python logging from alembic.ini.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Override the URL with our settings-derived sync URL.
settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.sync_database_url)

# This is what autogenerate compares against the live database.
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations without a DB connection — just emit SQL.

    Useful for review or for environments where you can't connect to
    the DB but want to see what would change.
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,  # detect column type changes
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations with a live DB connection."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,  # migrations are short, no pool needed
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
