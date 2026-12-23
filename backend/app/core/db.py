from contextlib import contextmanager

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import get_settings

_url = get_settings().database_url
_sqlite = _url.startswith("sqlite")
engine = create_engine(
    _url, pool_pre_ping=True, connect_args={"check_same_thread": False, "timeout": 30} if _sqlite else {}
)

if _sqlite:
    @event.listens_for(engine, "connect")
    def _pragmas(conn, _):
        c = conn.cursor()
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        c.close()

SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    with SessionLocal() as s:
        yield s


@contextmanager
def session_scope():
    with SessionLocal() as s:
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
