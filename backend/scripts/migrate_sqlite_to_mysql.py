"""Copy the local SQLite database into an empty MySQL database.

Stop the API before running this command. The source is opened read-only.
Existing target data is never overwritten.
"""
import argparse
import asyncio
import re
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import ROOT, settings
from app.database import Base, mysql_url
from app import models  # Register application tables.


def upgrade(connection):
    config = Config(str(ROOT / "backend" / "alembic.ini"))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


async def migrate(source_path):
    name = settings.mysql_database
    if not re.fullmatch(r"[A-Za-z0-9_]+", name):
        raise ValueError("MYSQL_DATABASE must contain only letters, numbers and underscores")
    if not settings.mysql_password or not source_path.is_file():
        raise ValueError("A MySQL password and existing SQLite source are required")

    server = create_async_engine(mysql_url("mysql"), pool_pre_ping=True)
    try:
        async with server.connect() as connection:
            await connection.exec_driver_sql(
                f"CREATE DATABASE IF NOT EXISTS `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            await connection.commit()
    finally:
        await server.dispose()

    source = create_engine("sqlite://", creator=lambda: sqlite3.connect(
        source_path.resolve().as_uri() + "?mode=ro", uri=True))
    target = create_async_engine(mysql_url(), pool_pre_ping=True)
    try:
        async with target.begin() as connection:
            def existing_tables(sync_connection):
                from sqlalchemy import inspect
                return set(inspect(sync_connection).get_table_names())

            tables = await connection.run_sync(existing_tables)
            allowed = set(Base.metadata.tables) | {"alembic_version"}
            if tables - allowed:
                raise RuntimeError("Target contains unrelated tables; choose an empty database")
            for table in Base.metadata.sorted_tables:
                if table.name in tables:
                    count = await connection.scalar(select(func.count()).select_from(table))
                    if count:
                        raise RuntimeError("Target contains data; refusing to overwrite it")
            await connection.run_sync(upgrade)

        counts = {}
        with source.connect() as src:
            src.exec_driver_sql("BEGIN")
            async with target.begin() as dest:
                for table in Base.metadata.sorted_tables:
                    result = src.execute(select(table)).mappings()
                    count = 0
                    while batch := result.fetchmany(500):
                        await dest.execute(table.insert(), [dict(row) for row in batch])
                        count += len(batch)
                    actual = await dest.scalar(select(func.count()).select_from(table))
                    if actual != count:
                        raise RuntimeError(f"Row count mismatch for {table.name}")
                    counts[table.name] = count
            src.rollback()
        print("Migration complete. Verified row counts:", counts)
    finally:
        source.dispose()
        await target.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=ROOT / "krikbuzz.db")
    args = parser.parse_args()
    asyncio.run(migrate(args.source.resolve()))
