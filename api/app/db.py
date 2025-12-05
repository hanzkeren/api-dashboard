from contextlib import contextmanager
from typing import Iterable, List

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from .config import settings

engine = create_engine(settings.database_url, echo=False, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


@contextmanager
def get_scoped_session(role: str, client_ids: Iterable[str]):
    """
    Yield a SQLAlchemy session with Postgres RLS context set for the request.
    """
    session: Session = SessionLocal()
    ids_list: List[str] = list(client_ids)
    try:
        session.execute(text("SELECT set_config('app.role', :role, true)"), {"role": role})
        session.execute(
            text("SELECT set_config('app.client_ids', :ids, true)"),
            {"ids": ",".join(ids_list)},
        )
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
