"""Copy the configured local MySQL database into an empty PostgreSQL database.

Stop the API before running this command. The MySQL source is read only.
Existing PostgreSQL data is never overwritten.
Set POSTGRES_MIGRATION_URL in the environment or root .env for the target.
"""
import asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app import models  # Register application tables.
from app.config import ROOT, settings
from app.database import Base, mysql_url


def upgrade(connection):
    config = Config(str(ROOT / "backend" / "alembic.ini"))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


async def migrate():
    target_url_text = settings.postgres_migration_url
    if not target_url_text:
        raise ValueError("Set POSTGRES_MIGRATION_URL in the environment or root .env")
    target_url = make_url(target_url_text)
    if target_url.drivername != "postgresql+asyncpg":
        raise ValueError("POSTGRES_MIGRATION_URL must use postgresql+asyncpg")
    if settings.database_backend != "mysql" or not settings.mysql_password:
        raise ValueError("Configure the source MySQL connection in the root .env first")

    source_url = mysql_url().set(drivername="mysql+pymysql")
    source = create_engine(source_url, pool_pre_ping=True)
    target = create_async_engine(target_url, pool_pre_ping=True)
    try:
        with source.connect() as src:
            with src.begin():
                src_counts = {
                    table.name: src.scalar(select(func.count()).select_from(table))
                    for table in Base.metadata.sorted_tables
                }
                async with target.begin() as dest:
                    tables = await dest.run_sync(lambda connection: set(
                        inspect(connection).get_table_names()
                    ))
                    allowed = set(Base.metadata.tables) | {"alembic_version"}
                    if tables - allowed:
                        raise RuntimeError(
                            "The PostgreSQL target has unrelated tables. Choose a dedicated empty database."
                        )
                    for table in Base.metadata.sorted_tables:
                        if table.name in tables:
                            count = await dest.scalar(select(func.count()).select_from(table))
                            if count:
                                raise RuntimeError(
                                    f"The PostgreSQL target already has data in {table.name}; refusing to overwrite it."
                                )
                    await dest.run_sync(upgrade)

                async with target.begin() as dest:
                    for table in Base.metadata.sorted_tables:
                        result = src.execute(select(table)).mappings()
                        copied = 0
                        while batch := result.fetchmany(500):
                            await dest.execute(table.insert(), [dict(row) for row in batch])
                            copied += len(batch)
                        if copied != src_counts[table.name]:
                            raise RuntimeError(f"Source row count changed during copy for {table.name}")
                        actual = await dest.scalar(select(func.count()).select_from(table))
                        if actual != copied:
                            raise RuntimeError(f"Row count mismatch for {table.name}")

                    for table in Base.metadata.sorted_tables:
                        column = table.autoincrement_column
                        if column is None:
                            continue
                        sequence = await dest.scalar(
                            select(func.pg_get_serial_sequence(table.name, column.name))
                        )
                        if sequence:
                            maximum = await dest.scalar(select(func.max(column)))
                            await dest.execute(
                                text("SELECT setval(CAST(:sequence AS regclass), :last_value, :is_called)"),
                                {
                                    "sequence": sequence,
                                    "last_value": maximum if maximum is not None else 1,
                                    "is_called": maximum is not None,
                                },
                            )

        print("Migration complete. Verified PostgreSQL row counts:", src_counts)
    finally:
        source.dispose()
        await target.dispose()


if __name__ == "__main__":
    asyncio.run(migrate())
