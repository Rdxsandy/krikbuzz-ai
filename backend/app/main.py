import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import router, socket_router
from app.config import settings
from app.database import Base, engine
from app.services.ai_service import stop_tasks
from app.services.events import bus
from app.services.seed import seed
from app.services.simulator import run_simulator


@asynccontextmanager
async def lifespan(app):
    # SQLite is the zero-setup local database. PostgreSQL uses Alembic migrations.
    if engine.dialect.name == "sqlite":
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    await bus.start()
    task = None
    try:
        await seed()
        if settings.simulator_enabled:
            task = asyncio.create_task(run_simulator())
        yield
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await stop_tasks()
        await bus.stop()
        await engine.dispose()


app = FastAPI(title="Krikbuzz Live", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[s.strip() for s in settings.cors_origins.split(",") if s.strip()],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(router)
app.include_router(socket_router)
