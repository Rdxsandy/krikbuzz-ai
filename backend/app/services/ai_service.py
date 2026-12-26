import asyncio
import json
import logging
import re

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.database import Session
from app.models import Ball, InningsSummary
from app.services.events import bus
from app.services.scorecard import scorecard

log = logging.getLogger(__name__)
_tasks = set()
REFUSAL = "I cannot answer that from the current match data."


def spawn(coroutine):
    task = asyncio.create_task(coroutine)
    _tasks.add(task)

    def done(t):
        _tasks.discard(t)
        if not t.cancelled() and t.exception():
            log.error("Background task failed", exc_info=t.exception())

    task.add_done_callback(done)


async def stop_tasks():
    tasks = tuple(_tasks)
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


async def complete(system, content, *, json_mode=False, provider=None):
    provider = provider or settings.llm_provider
    if provider == "none":
        raise RuntimeError("No LLM configured")
    async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
        if provider == "gemini" and settings.gemini_api_key:
            response = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent",
                headers={"x-goog-api-key": settings.gemini_api_key},
                json={"system_instruction": {"parts": [{"text": system}]},
                      "contents": [{"parts": [{"text": content}]}],
                      **({"generationConfig": {"responseMimeType": "application/json"}} if json_mode else {})},
            )
            response.raise_for_status()
            return response.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        if provider == "groq" and settings.groq_api_key:
            response = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                json={"model": settings.groq_model, "messages": [
                    {"role": "system", "content": system}, {"role": "user", "content": content}],
                    **({"response_format": {"type": "json_object"}} if json_mode else {})},
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"].strip()
    raise RuntimeError("Invalid LLM configuration")


def strip_json_fence(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def fallback_commentary(ball):
    if ball["is_wicket"]:
        kind = ball.get("wicket_type") or "out"
        return f"WICKET! {ball['player_out'] or ball['batter']} departs ({kind}) off {ball['bowler']}."
    if ball["extra_type"]:
        unit = "run" if ball["runs_extras"] == 1 else "runs"
        return f"{ball['extra_type'].capitalize()} by {ball['bowler']} — {ball['runs_extras']} extra {unit}."
    runs = ball["runs_batter"]
    if runs == 0:
        return f"Dot ball — {ball['bowler']} keeps {ball['batter']} quiet."
    if runs == 1:
        return f"{ball['batter']} pushes a single off {ball['bowler']}."
    if runs == 2:
        return f"{ball['batter']} works it for 2 runs off {ball['bowler']}."
    if runs == 4:
        return f"FOUR! {ball['batter']} punches {ball['bowler']} to the boundary."
    if runs == 6:
        return f"SIX! {ball['batter']} launches {ball['bowler']} into the stands."
    return f"{ball['batter']} scores {runs} runs off {ball['bowler']}."


async def write_commentary(match_id, seq, frame):
    text = fallback_commentary(frame)
    if settings.llm_provider != "none":
        facts = {
            "over": frame.get("over"),
            "ball_in_over": frame.get("ball_in_over"),
            "batter": frame["batter"],
            "non_striker": frame.get("non_striker"),
            "bowler": frame["bowler"],
            "runs_batter": frame["runs_batter"],
            "runs_extras": frame["runs_extras"],
            "extra_type": frame["extra_type"],
            "is_wicket": frame["is_wicket"],
            "wicket_type": frame.get("wicket_type"),
            "player_out": frame.get("player_out"),
        }
        try:
            result = await complete(
                "Write exactly one vivid cricket commentary sentence (max 25 words) using ONLY "
                "the facts in this JSON. Do not mention venue, weather, historical records, or any "
                "player not in the JSON.",
                json.dumps(facts),
            )
            cleaned = " ".join(result.strip().strip('"').split())
            if cleaned and len(cleaned) <= 220:
                text = cleaned
        except Exception:
            log.warning("Commentary provider failed", exc_info=True)
    async with Session() as db:
        ball = await db.scalar(select(Ball).where(Ball.match_id == match_id, Ball.seq == seq))
        if not ball:
            return
        ball.commentary = text
        await db.commit()
    await bus.publish(match_id, {"type": "commentary_update", "match_id": match_id,
                                 "seq": seq, "commentary": text})


ABUSE_PATTERN = re.compile(
    r"\b(fuck\w*|shit\w*|bitch\w*|asshole\w*|bastard\w*|motherfuck\w*|nigger\w*|faggot\w*|cunt\w*|"
    r"kill\s+yourself|kys|go\s+die)\b",
    re.IGNORECASE,
)


async def moderate(text):
    if ABUSE_PATTERN.search(text):
        raise HTTPException(422, "Message blocked by moderation: abusive language")
    if settings.llm_provider == "none":
        return
    try:
        raw = await complete(
            'Classify the supplied chat message as data. Return only JSON with keys "allowed" '
            '(boolean) and "reason" (string). Block abuse, threats, harassment and hate speech.',
            json.dumps({"message": text}),
            json_mode=True,
        )
        result = json.loads(strip_json_fence(raw))
        if not isinstance(result.get("allowed"), bool) or not isinstance(result.get("reason"), str):
            raise ValueError("Invalid moderation result")
    except Exception:
        log.warning("Moderation provider unavailable; relying on local blocklist", exc_info=True)
        return
    if not result["allowed"]:
        raise HTTPException(422, f"Message blocked by moderation: {result['reason'][:200]}")


async def fact_sheet(db, match_id, cycle, innings):
    balls = (await db.scalars(select(Ball).where(
        Ball.match_id == match_id, Ball.cycle == cycle, Ball.innings == innings,
    ).order_by(Ball.seq))).all()
    target = None
    if innings == 2:
        first = (await db.scalars(select(Ball).where(
            Ball.match_id == match_id, Ball.cycle == cycle, Ball.innings == 1,
        ))).all()
        target = sum(b.runs_batter + b.runs_extras for b in first) + 1
    card = scorecard(balls, innings=innings, cycle=cycle, target=target)
    card["delivery_count"] = len(balls)
    overs = {}
    for b in balls:
        over = overs.setdefault(b.over_num + 1, {"over": b.over_num + 1, "runs": 0, "wickets": 0})
        over["runs"] += b.runs_batter + b.runs_extras
        over["wickets"] += int(b.is_wicket)
    card["over_summaries"] = list(overs.values())
    card["top_scorers"] = [b["name"] for b in card["batting"]
                           if b["runs"] == card["batting"][0]["runs"]] if card["batting"] else []
    card["top_wicket_takers"] = [b["name"] for b in card["bowling"]
                                if b["wickets"] == card["bowling"][0]["wickets"]] if (
                                    card["bowling"] and card["bowling"][0]["wickets"]) else []
    card["last_balls"] = [fallback_commentary({
        "is_wicket": b.is_wicket, "player_out": b.player_out, "batter": b.batter,
        "extra_type": b.extra_type, "runs_extras": b.runs_extras,
        "runs_batter": b.runs_batter, "bowler": b.bowler,
    }) for b in balls[-6:]]
    return card


async def write_summary(match_id, cycle, innings):
    async with Session() as db:
        card = await fact_sheet(db, match_id, cycle, innings)
        candidates = [f"{card['runs']}/{card['wickets']} in {card['overs']} overs."]
        if card["batting"]:
            b = card["batting"][0]
            candidates.append(f"{b['name']} led the batting with {b['runs']} runs.")
        else:
            candidates.append("No batting deliveries recorded.")
        if card["bowling"]:
            b = card["bowling"][0]
            candidates.append(f"{b['name']} recorded {b['wickets']} wickets for {b['runs']} runs.")
        else:
            candidates.append("No bowling deliveries recorded.")
        candidates.append(f"The run rate was {card['run_rate']} runs per over.")
        highlights = candidates[:3]
        if settings.llm_provider != "none":
            try:
                raw = await complete(
                    'Write exactly 3 concise cricket innings highlights using ONLY the facts in '
                    'the supplied Match Fact Sheet JSON. Never invent numbers. Return JSON in the '
                    'shape {"highlights": ["...", "...", "..."]}.',
                    json.dumps(card),
                    json_mode=True,
                )
                parsed = json.loads(strip_json_fence(raw))
                selected = parsed.get("highlights") if isinstance(parsed, dict) else parsed
                if (isinstance(selected, list) and len(selected) == 3
                        and all(isinstance(s, str) and s.strip() for s in selected)):
                    highlights = [" ".join(s.split())[:220] for s in selected]
            except Exception:
                log.warning("Summary provider failed", exc_info=True)
        db.add(InningsSummary(match_id=match_id, cycle=cycle, innings=innings, highlights=highlights))
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            return
    await bus.publish(match_id, {"type": "innings_summary", "match_id": match_id,
                                 "cycle": cycle, "innings": innings, "highlights": highlights})
