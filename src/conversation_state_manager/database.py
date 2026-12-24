from dotenv import load_dotenv
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

load_dotenv()


class Database:
    """
    Manage database engine and SQLAlchemy sessions.
    """

    def __init__(self, database_url: str | None = None):
        database_url = database_url or os.getenv("DATABASE_URL")

        if not database_url:
            raise ValueError(
                "DATABASE_URL environment variable is not configured."
            )

        self.engine = create_engine(
            database_url,
            pool_pre_ping=True,
        )

        self.session_factory = sessionmaker(
            bind=self.engine,
            class_=Session,
            autoflush=False,
            expire_on_commit=False,
        )

    def get_session(self) -> Session:
        """
        Create a new database session.
        """
        return self.session_factory()

    def dispose(self):
        """
        Dispose database connection pool.
        """
        self.engine.dispose()
