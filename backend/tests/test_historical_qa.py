from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings
from app.database import Base
from app.models import Ball, Match
from app.services.ai_service import REFUSAL
from app.services.match_qa import AnswerPlan, answer_history_plan, answer_match


@asynccontextmanager
async def history_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as db:
            match = Match(id="demo", title="Demo", team_a="India", team_b="Australia",
                          format_overs=1, cycle=3, current_innings=1, last_seq=23)
            db.add(match)
            db.add(Match(id="other", title="Other", team_a="A", team_b="B", cycle=1))
            await db.flush()
            seq = 0
            for cycle, innings, runs in ((1, 1, [2] * 6), (1, 2, [1] * 6),
                                         (2, 1, [1] * 6), (2, 2, [2] * 4), (3, 1, [0])):
                for n, run in enumerate(runs, 1):
                    seq += 1
                    db.add(Ball(match_id="demo", seq=seq, cycle=cycle, innings=innings,
                                over_num=0, ball_in_over=n, batter="R. Sharma" if innings == 1 else "T. Head",
                                non_striker="Partner", bowler="M. Starc" if innings == 1 else "J. Bumrah",
                                runs_batter=run, runs_extras=0, is_legal=True, is_wicket=False, scorecard={}))
            db.add(Ball(match_id="other", seq=1, cycle=1, innings=1, over_num=0, ball_in_over=1,
                        batter="Other Player", non_striker="Other Partner", bowler="Other Bowler",
                        runs_batter=6, runs_extras=0, is_legal=True, is_wicket=False, scorecard={}))
            await db.commit()
            yield db, match
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_historical_questions_and_missing_data(monkeypatch):
    monkeypatch.setattr(settings, "ask_match_provider", "none")
    async with history_db() as (db, match):
        assert await answer_match(db, match, "Who won the previous cycle?") == "Cycle 2: Australia won by 10 wickets."
        assert await answer_match(db, match, "Who won cycle 1?") == "Cycle 1: India won by 6 runs."
        assert await answer_match(db, match, "What was India's score in cycle 2?") == (
            "Cycle 2, innings 1: The score is 6/0 after 1.0 overs.")
        assert await answer_match(db, match, "How many runs did Sharma score in cycle 1?") == (
            "Cycle 1: R. Sharma has 12 runs from 6 balls.")
        assert "T. Head" in await answer_match(db, match, "Who was the top scorer in the previous cycle?")
        assert await answer_match(db, match, "Who won cycle 3?") == REFUSAL
        assert await answer_match(db, match, "Who won cycle 99?") == REFUSAL
        assert await answer_match(db, match, "Which of the last three cycles had the highest score?") == REFUSAL
        assert "cycle 1, innings 1" in await answer_match(db, match, "Which of the last two cycles had the highest score?")
        comparison = await answer_match(db, match, "Compare scores in cycles 1 and 2")
        assert "Cycle 1: Innings 1: The score is 12/0" in comparison
        assert "Cycle 2: Innings 1: The score is 6/0" in comparison
        assert "Cycle 1, innings 1 is higher by 6 runs." in comparison
        assert await answer_match(db, match, "How many runs did Other Player score in cycle 1?") == REFUSAL
        assert await answer_match(db, match, "What is the weather?") == REFUSAL


@pytest.mark.asyncio
async def test_provider_plan_compares_verified_innings_and_cycles(monkeypatch):
    monkeypatch.setattr(settings, "ask_match_provider", "gemini")

    async def provider(*args, **kwargs):
        return '{"intent":"run_rate","cycle":1,"innings":1,"compare_cycle":2}'

    monkeypatch.setattr("app.services.match_qa.complete", provider)
    async with history_db() as (db, match):
        answer = await answer_match(db, match, "Compare India's run rate in cycles 1 and 2")
        assert "Cycle 1, innings 1:" in answer and "12.0 runs per over" in answer
        assert "Cycle 2, innings 1:" in answer and "6.0 runs per over" in answer
        plan = AnswerPlan(intent="score", cycle=1, innings=1, compare_innings=2)
        answer = await answer_history_plan(db, match, plan, {})
        assert "Cycle 1, innings 1: The score is 12/0" in answer
        assert "Cycle 1, innings 2: The score is 6/0" in answer
        assert await answer_history_plan(db, match, AnswerPlan(intent="score", cycle=99), {}) == REFUSAL


@pytest.mark.asyncio
async def test_provider_cannot_replace_requested_cycle(monkeypatch):
    monkeypatch.setattr(settings, "ask_match_provider", "gemini")

    async def missing_scope(*args, **kwargs):
        return '{"intent":"score"}'

    monkeypatch.setattr("app.services.match_qa.complete", missing_scope)
    async with history_db() as (db, match):
        answer = await answer_match(db, match, "What was the score in cycle 1?")
        assert "Cycle 1: Innings 1" in answer
        assert "12/0" in answer
        answer = await answer_match(db, match, "Compare scores in cycles 1 and 2")
        assert "Cycle 1:" in answer and "Cycle 2:" in answer

        async def wrong_scope(*args, **kwargs):
            return '{"intent":"score","cycle":2}'

        monkeypatch.setattr("app.services.match_qa.complete", wrong_scope)
        assert await answer_match(db, match, "What was the score in cycle 1?") == REFUSAL
