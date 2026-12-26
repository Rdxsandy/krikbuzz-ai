import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

from app.config import settings
from app.services import ai_service, match_qa


def sheet(target=None):
    return {
        "runs": 30, "wickets": 2, "overs": "4.2", "run_rate": 6.92, "target": target,
        "batting": [{"name": "S. Gill", "runs": 15, "balls": 12},
                    {"name": "V. Kohli", "runs": 15, "balls": 10}],
        "bowling": [{"name": "M. Starc", "wickets": 2, "runs": 12, "overs": "2.0"}],
        "top_scorers": ["S. Gill", "V. Kohli"], "top_wicket_takers": ["M. Starc"],
        "over_summaries": [{"over": 1, "runs": 12, "wickets": 0},
                           {"over": 2, "runs": 12, "wickets": 2}],
        "extras": {"wide": 2, "noball": 1, "bye": 0, "legbye": 0},
        "last_balls": ["A dot ball."],
    }


def test_render_only_uses_verified_facts():
    sheets = {1: sheet(), 2: sheet(target=42)}
    assert match_qa.render(match_qa.AnswerPlan(intent="target"), sheets, 2) == "The target is 42 runs."
    assert "S. Gill, V. Kohli" in match_qa.render(match_qa.AnswerPlan(intent="top_scorer"), sheets, 1)
    assert "Overs 1, 2" in match_qa.render(match_qa.AnswerPlan(intent="highest_over"), sheets, 1)
    assert "15 runs" in match_qa.render(match_qa.AnswerPlan(intent="batting", player="V. Kohli"), sheets, 1)
    assert match_qa.render(match_qa.AnswerPlan(intent="batting", player="Unknown"), sheets, 1) == ai_service.REFUSAL
    assert match_qa.render(match_qa.AnswerPlan(intent="over", over=99), sheets, 1) == ai_service.REFUSAL
    assert match_qa.render(match_qa.AnswerPlan(intent="target"), sheets, 1) == ai_service.REFUSAL
    assert match_qa.render(match_qa.AnswerPlan(intent="score", innings=2), {1: sheet()}, 1) == ai_service.REFUSAL


@pytest.mark.asyncio
async def test_provider_selects_plan_and_refuses_unanswerable(monkeypatch):
    monkeypatch.setattr(settings, "ask_match_provider", "gemini")
    calls = []

    async def facts(db, match_id, cycle, innings):
        return sheet(target=42 if innings == 2 else None)

    async def provider(system, content, **kwargs):
        calls.append((json.loads(content), kwargs))
        if "weather" in json.loads(content)["question"]:
            return '{"intent":"refuse","innings":null,"player":null,"over":null}'
        return '{"intent":"batting","innings":1,"player":"V. Kohli","over":null}'

    monkeypatch.setattr(match_qa, "fact_sheet", facts)
    monkeypatch.setattr(match_qa, "complete", provider)
    match = SimpleNamespace(id="demo", cycle=1, current_innings=2)
    assert await match_qa.answer_match(None, match, "How did Kohli do in the first innings?") == (
        "V. Kohli has 15 runs from 10 balls.")
    assert await match_qa.answer_match(None, match, "What is the weather?") == ai_service.REFUSAL
    assert calls[0][1] == {"json_mode": True, "provider": "gemini"}
    assert set(calls[0][0]["fact_sheets"]) == {"1", "2"}


@pytest.mark.asyncio
async def test_invalid_or_timed_out_provider_falls_back(monkeypatch):
    monkeypatch.setattr(settings, "ask_match_provider", "gemini")
    monkeypatch.setattr(settings, "ai_timeout_seconds", 0.01)

    async def facts(*args):
        return sheet()

    async def invalid(*args, **kwargs):
        return '{"intent":"score","answer":"Invented 999 runs"}'

    async def slow(*args, **kwargs):
        await asyncio.sleep(1)

    monkeypatch.setattr(match_qa, "fact_sheet", facts)
    monkeypatch.setattr(match_qa, "complete", invalid)
    match = SimpleNamespace(id="demo", cycle=1, current_innings=1)
    assert await match_qa.answer_match(None, match, "Current score?") == "The score is 30/2 after 4.2 overs."
    assert await match_qa.answer_match(None, match, "Weather?") == ai_service.REFUSAL
    monkeypatch.setattr(match_qa, "complete", slow)
    assert await match_qa.answer_match(None, match, "Current score?") == "The score is 30/2 after 4.2 overs."


@pytest.mark.asyncio
async def test_gemini_json_request_uses_server_key(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    client_class = httpx.AsyncClient

    def handler(request):
        assert request.headers["x-goog-api-key"] == "test-key"
        assert request.url.host == "generativelanguage.googleapis.com"
        payload = json.loads(request.content)
        assert payload["generationConfig"]["responseMimeType"] == "application/json"
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"intent":"score"}'}]}}]})

    monkeypatch.setattr(ai_service.httpx, "AsyncClient",
                        lambda **kwargs: client_class(transport=httpx.MockTransport(handler), **kwargs))
    assert await ai_service.complete("system", "question", json_mode=True, provider="gemini") == '{"intent":"score"}'


def test_local_plan_and_vivid_fallback_commentary():
    assert match_qa.local_plan("Who is the top wicket taker?").intent == "top_wickets"
    assert match_qa.local_plan("most expensive over").intent == "highest_over"
    assert match_qa.local_plan("extras breakdown").intent == "extras"
    four = ai_service.fallback_commentary({
        "is_wicket": False, "extra_type": None, "runs_batter": 4,
        "runs_extras": 0, "batter": "V. Kohli", "bowler": "M. Starc", "player_out": None,
    })
    assert four.startswith("FOUR!") and "V. Kohli" in four and "M. Starc" in four


@pytest.mark.asyncio
async def test_moderation_blocks_abuse_and_parses_fenced_json(monkeypatch):
    from fastapi import HTTPException

    monkeypatch.setattr(settings, "llm_provider", "gemini")

    async def flag_abuse(system, content, **kwargs):
        return '```json\n{"allowed": false, "reason": "harassment"}\n```'

    monkeypatch.setattr(ai_service, "complete", flag_abuse)
    with pytest.raises(HTTPException) as exc:
        await ai_service.moderate("you are pathetic")
    assert exc.value.status_code == 422
    assert "harassment" in exc.value.detail

    async def provider_down(system, content, **kwargs):
        raise RuntimeError("quota exceeded")

    monkeypatch.setattr(ai_service, "complete", provider_down)
    # Local blocklist still enforces 422; clean messages fall back gracefully.
    with pytest.raises(HTTPException) as exc:
        await ai_service.moderate("shit")
    assert exc.value.status_code == 422
    await ai_service.moderate("Great bowling!")


@pytest.mark.asyncio
async def test_write_commentary_falls_back_on_error(monkeypatch):
    from contextlib import asynccontextmanager
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from app.database import Base
    from app.models import Ball, Match

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions() as db:
        db.add(Match(id="demo", title="Demo", team_a="India", team_b="Australia"))
        db.add(Ball(match_id="demo", seq=1, cycle=1, innings=1, over_num=0, ball_in_over=1,
                    batter="V. Kohli", non_striker="S. Gill", bowler="M. Starc",
                    runs_batter=6, runs_extras=0, is_legal=True, is_wicket=False, scorecard={}))
        await db.commit()

    published = []

    async def fake_publish(match_id, event):
        published.append(event)

    monkeypatch.setattr(ai_service, "Session", sessions)
    monkeypatch.setattr(ai_service.bus, "publish", fake_publish)
    monkeypatch.setattr(settings, "llm_provider", "gemini")

    async def fake_llm(system, content, **kwargs):
        return "Massive hit over long-on as Kohli sends Starc into the crowd!"

    monkeypatch.setattr(ai_service, "complete", fake_llm)
    frame = {"over": 0, "ball_in_over": 1, "batter": "V. Kohli", "non_striker": "S. Gill",
             "bowler": "M. Starc", "runs_batter": 6, "runs_extras": 0, "extra_type": None,
             "is_wicket": False, "wicket_type": None, "player_out": None}
    await ai_service.write_commentary("demo", 1, frame)
    assert published[-1]["type"] == "commentary_update"
    assert "Kohli" in published[-1]["commentary"]

    async with sessions() as db:
        ball = await db.scalar(select(Ball).where(Ball.seq == 1))
        assert ball.commentary == published[-1]["commentary"]
    await engine.dispose()
