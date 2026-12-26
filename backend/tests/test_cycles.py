from contextlib import asynccontextmanager

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.models import Ball, Match, Prediction, User
from app.schemas import Delivery
from app.services import ai_service
from app.services import simulator
from app.services.cycle_history import cycle_history
from app.services.events import bus
from app.services.lifecycle import prediction_status
from app.services.matches import begin_next_cycle, current_card, ingest, replay
from app.services.overs import over_history


@asynccontextmanager
async def database():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


@pytest.fixture
def events(monkeypatch):
    published, jobs = [], []

    async def publish(match_id, event):
        published.append(event)

    def record_job(coroutine):
        jobs.append(coroutine.cr_code.co_name)
        coroutine.close()

    monkeypatch.setattr(bus, "publish", publish)
    monkeypatch.setattr(ai_service, "spawn", record_job)
    return published, jobs


async def seed_match(session, overs):
    session.add_all([
        Match(id="demo", title="Demo", team_a="India", team_b="Australia", format_overs=overs),
        User(id="fan", email="fan@example.com", name="Fan", password_hash="unused"),
    ])
    await session.commit()


@pytest.mark.asyncio
async def test_full_cycle_preserves_sequence_and_scores(events):
    published, jobs = events
    async with database() as sessions, sessions() as db:
        await seed_match(db, overs=2)
        db.add(Prediction(user_id="fan", match_id="demo", cycle=1, innings=1,
                          over_num=0, bucket="6-10"))
        await db.commit()
        frames = []
        for _ in range(12):
            frames.append(await ingest(db, "demo", Delivery(runs_batter=1)))
        match = await db.get(Match, "demo")
        assert (match.cycle, match.current_innings, match.current_over, match.status) == (1, 2, 0, "live")
        assert (await current_card(db, match))["target"] == 13
        prediction = await db.scalar(select(Prediction))
        assert prediction.points_awarded == 10
        assert prediction_status(prediction, match) == "scored"

        for _ in range(12):
            frames.append(await ingest(db, "demo", Delivery()))
        assert match.status == "completed"
        history = await cycle_history(db, match, 10)
        assert history[0]["result"] == {"winner": "India", "margin": "12 runs"}
        assert jobs.count("write_summary") == 2

        state = await begin_next_cycle(db, "demo")
        assert state["last_seq"] == 24
        assert state["scorecard"]["runs"] == 0
        assert state["scorecard"]["legal_balls"] == 0
        # The same fan may predict the same over before the new cycle starts.
        db.add(Prediction(user_id="fan", match_id="demo", cycle=2, innings=1,
                          over_num=0, bucket="0-5"))
        await db.commit()
        frames.append(await ingest(db, "demo", Delivery(runs_extras=1, extra_type="wide")))
        assert (match.cycle, match.current_innings, match.current_over, match.status) == (2, 1, 0, "live")
        assert frames[-1]["scorecard"]["runs"] == 1
        assert frames[-1]["scorecard"]["legal_balls"] == 0
        assert [f["seq"] for f in frames] == list(range(1, 26))
        assert [f["seq"] for f in await replay(db, "demo", 22)] == [23, 24, 25]
        assert [e["phase"] for e in published if e["type"] == "match_state"] == [
            "innings_started", "completed", "cycle_started",
        ]
        assert len((await db.scalars(select(Prediction))).all()) == 2
        history = await cycle_history(db, match, 10)
        assert [h["cycle"] for h in history] == [2, 1]
        assert history[1]["result"]["winner"] == "India"
        previous_overs = await over_history(db, match, 1, 1)
        assert [(o["over"], o["runs"], o["status"]) for o in previous_overs] == [
            (1, 6, "complete"), (0, 6, "complete"),
        ]
        current_overs = await over_history(db, match, 2, 1)
        assert current_overs[0]["legal_balls"] == 0
        assert current_overs[0]["status"] == "in_progress"


@pytest.mark.asyncio
async def test_all_out_and_early_chase_void_unfinished_overs(events):
    published, jobs = events
    async with database() as sessions, sessions() as db:
        await seed_match(db, overs=3)
        prediction = Prediction(user_id="fan", match_id="demo", cycle=1, innings=1,
                                over_num=1, bucket="0-5")
        db.add(prediction)
        await db.commit()
        wicket = Delivery(is_wicket=True, wicket_type="caught")
        for _ in range(10):
            await ingest(db, "demo", wicket)
        match = await db.get(Match, "demo")
        assert match.current_innings == 2
        assert prediction.points_awarded is None
        assert prediction_status(prediction, match) == "void"
        assert (await current_card(db, match))["target"] == 1

        # A winning wide ends the chase without adding a legal ball.
        frame = await ingest(db, "demo", Delivery(runs_extras=1, extra_type="wide"))
        assert frame["scorecard"]["legal_balls"] == 0
        assert match.status == "completed"
        assert (await cycle_history(db, match, 1))[0]["result"] == {
            "winner": "Australia", "margin": "10 wickets",
        }
        assert (await over_history(db, match, 1, 1))[0]["status"] == "ended"
        assert (await over_history(db, match, 1, 2))[0]["status"] == "ended"
        assert [e["reason"] for e in published if e["type"] == "match_state"] == [
            "all_out", "target_reached",
        ]
        assert jobs.count("write_summary") == 2
        await begin_next_cycle(db, "demo")
        await ingest(db, "demo", Delivery())
        assert prediction_status(prediction, match) == "void"
        assert match.cycle == 2
        assert len((await db.scalars(select(Ball))).all()) == 12


@pytest.mark.asyncio
async def test_simulator_opens_next_cycle_before_bowling(events, monkeypatch):
    async with database() as sessions, sessions() as db:
        monkeypatch.setattr(simulator, "Session", sessions)
        await seed_match(db, overs=1)
        for _ in range(12):
            await ingest(db, "demo", Delivery())
        match = await db.get(Match, "demo")
        assert match.status == "completed"
        delay = await simulator.tick_demo()
        assert delay == simulator.settings.simulator_break_seconds
        await db.refresh(match)
        assert (match.cycle, match.last_seq, match.current_innings) == (2, 12, 1)
        assert (await current_card(db, match))["legal_balls"] == 0
        delay = await simulator.tick_demo()
        assert delay == simulator.settings.simulator_interval_seconds
        await db.refresh(match)
        assert (match.cycle, match.last_seq) == (2, 13)
