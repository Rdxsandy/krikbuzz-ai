from sqlalchemy import event
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import ROOT, settings


class Base(DeclarativeBase):
    pass


def mysql_url(database=None):
    return URL.create("mysql+aiomysql", username=settings.mysql_user,
                      password=settings.mysql_password, host=settings.mysql_host,
                      port=settings.mysql_port, database=database or settings.mysql_database,
                      query={"charset": "utf8mb4"})


def database_url():
    if settings.database_backend == "mysql":
        return mysql_url()
    url = make_url(settings.database_url)
    if url.get_backend_name() == "sqlite" and url.database not in (None, ":memory:"):
        from pathlib import Path

        path = Path(url.database)
        if not path.is_absolute():
            url = url.set(database=str(ROOT / path))
    return url


url = database_url()
connect_args = {}
if url.get_backend_name() == "postgresql" and url.host and "-pooler." in url.host:
    connect_args["statement_cache_size"] = 0
engine = create_async_engine(
    url, pool_pre_ping=True,
    **({"connect_args": connect_args} if connect_args else {}),
    **({"isolation_level": "READ COMMITTED"} if url.get_backend_name() == "mysql" else {}),
)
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
