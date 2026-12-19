from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings


@contextmanager
def open_database(settings: Settings) -> Iterator[sessionmaker[Session] | None]:
    """Provide a session factory for the lifespan of the API."""
    if settings.database_url is None:
        yield None
        return

    # SQLAlchemy connects when a session first requests a connection.
    engine = create_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        hide_parameters=True,
    )
    try:
        yield sessionmaker(bind=engine)
    finally:
        engine.dispose()
