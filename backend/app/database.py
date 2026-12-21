from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import ROOT, settings


class Base(DeclarativeBase):
    pass


def database_url():
    url = make_url(settings.database_url)
    if url.get_backend_name() == "sqlite" and url.database not in (None, ":memory:"):
        from pathlib import Path

        path = Path(url.database)
        if not path.is_absolute():
            url = url.set(database=str(ROOT / path))
    return url


engine = create_async_engine(database_url(), pool_pre_ping=True)
if engine.dialect.name == "sqlite":
    @event.listens_for(engine.sync_engine, "connect")
    def sqlite_pragmas(connection, _):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

Session = async_sessionmaker(engine, expire_on_commit=False)


async def get_db():
    async with Session() as db:
        yield db
