import asyncio

from alembic import context

from app.database import Base, engine
from app import models  # Register tables with the metadata.

target_metadata = Base.metadata


def migrate(connection):
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run():
    async with engine.connect() as connection:
        await connection.run_sync(migrate)
    await engine.dispose()


if "connection" in context.config.attributes:
    migrate(context.config.attributes["connection"])
elif context.is_offline_mode():
    from app.database import database_url

    context.configure(url=database_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(run())
