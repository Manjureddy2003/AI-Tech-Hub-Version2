from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import Settings
from backend.app.db.mentor_models import Base


_engines = {}
_sessionmakers = {}


def _sqlite_connect_args(database_url: str) -> dict[str, bool]:
    if database_url.startswith("sqlite"):
        return {"check_same_thread": False}
    return {}


def get_session_local(settings: Settings):
    database_url = settings.mentor_database_url
    if database_url not in _engines:
        _engines[database_url] = create_engine(
            database_url,
            connect_args=_sqlite_connect_args(database_url),
            future=True,
        )
        _sessionmakers[database_url] = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=_engines[database_url],
            future=True,
        )
    return _sessionmakers[database_url]


def get_mentor_db_session(settings: Settings):
    return get_session_local(settings)()


def init_mentor_db(settings: Settings) -> None:
    session_local = get_session_local(settings)
    Base.metadata.create_all(bind=session_local.kw["bind"])

