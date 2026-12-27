from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool, text

from vector_backend.config import settings
from vector_backend.storage.pg import sync_pg_url

config = context.config

# Set only when Alembic runs from the command line with alembic.ini. At
# application startup the existing structlog configuration stays in place.
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Migrations are written by hand, so there is no metadata to autogenerate from.
target_metadata = None

# Arbitrary constant shared by every process that migrates this database.
MIGRATION_LOCK_ID = 727274001


def database_url() -> str:
    """Helper: return the psycopg2 URL to migrate, from the caller or from PG_URL."""
    url = config.attributes.get("pg_url") or settings.pg_url
    if url is None:
        raise RuntimeError("PG_URL is not set. Copy .env.example to .env and set it.")
    return sync_pg_url(str(url))


def run_migrations_offline() -> None:
    """Print the migrations as SQL without connecting to a database (alembic --sql)."""
    context.configure(url=database_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Apply the migrations in one transaction, one process at a time."""
    engine = create_engine(
        database_url(), poolclass=pool.NullPool, connect_args={"connect_timeout": 10}
    )
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            # Taken before the current revision is read, so a second process
            # waits here and then finds nothing left to do.
            connection.execute(
                text("SELECT pg_advisory_xact_lock(:id)"), {"id": MIGRATION_LOCK_ID}
            )
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
