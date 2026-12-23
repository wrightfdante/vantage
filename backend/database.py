from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=10)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    from backend.models import events, countries, cyber, indicators, relationships  # noqa: F401
    from backend.models import news, conflict, entities, political, users  # noqa: F401
    from backend.ingestion import sanctions  # noqa: F401
    Base.metadata.create_all(bind=engine)
