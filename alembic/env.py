from logging.config import fileConfig
import os
import sys
from pathlib import Path

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

# The project uses a src layout, but alembic.ini only prepends the
# project root to sys.path, not src/. Without this, alembic imports
# whatever copy of conversation_state_manager is installed in
# site-packages -- which can be stale -- instead of the code in src/.
# That is exactly how autogenerate once produced a false "drop
# coordinator_workers": it compared the live database (which has the
# table) against old metadata (which did not know the model yet).
# Inserting src/ first makes alembic always use the same code as the
# application itself.
project_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project_root / "src"))

from conversation_state_manager.models import Base, ConversationState, ConversationHistory


# Load environment variables
load_dotenv(project_root / ".env")
# print(project_root)


# Alembic configuration
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# SQLAlchemy metadata
target_metadata = Base.metadata


def get_database_url():
    database_url = os.getenv("DATABASE_URL")
    print(database_url)
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL environment variable is not configured."
        )

    return database_url


def run_migrations_offline():
    """
    Run migrations without creating a database connection.
    """
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    """
    Run migrations using a live database connection.
    """
    engine = create_engine(
        get_database_url(),
        poolclass=NullPool,
    )

    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()

    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()