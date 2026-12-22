import asyncio
import random
from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import select

from app.config import settings
from app.models import Ball, Match, Prediction, timestamp
from app.schemas import Delivery
from app.services.events import bus
from app.services.lifecycle import advance_match, start_next_cycle
from app.services.predictions import leaderboard, settle_over
from app.services.scorecard import scorecard

# SQLite serializes writes within this process. PostgreSQL also locks the match row.
match_locks = defaultdict(asyncio.Lock)


async def get_match(db, match_id, lock=False):
    query = select(Match).where(Match.id == match_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    match = await db.scalar(query)
    if not match:
        raise HTTPException(404, "Match not found")
    return match


async def innings_balls(db, match_id, cycle, innings):
    return (await db.scalars(select(Ball).where(
        Ball.match_id == match_id, Ball.cycle == cycle, Ball.innings == innings,
    ).order_by(Ball.seq))).all()


async def current_card(db, match):
    balls = await innings_balls(db, match.id, match.cycle, match.current_innings)
    target = None
    if match.current_innings == 2:
        first = await innings_balls(db, match.id, match.cycle, 1)
        target = sum(b.runs_batter + b.runs_extras for b in first) + 1
    return scorecard(balls, innings=match.current_innings, cycle=match.cycle, target=target)


def ball_frame(ball):
    return {
        "type": "ball", "match_id": ball.match_id, "seq": ball.seq,
        "cycle": ball.cycle, "innings": ball.innings, "over": ball.over_num,
        "ball_in_over": ball.ball_in_over, "batter": ball.batter,
        "non_striker": ball.non_striker, "bowler": ball.bowler,
        "runs_batter": ball.runs_batter, "runs_extras": ball.runs_extras,
        "extra_type": ball.extra_type, "is_legal": ball.is_legal,
        "is_wicket": ball.is_wicket, "wicket_type": ball.wicket_type,
        "player_out": ball.player_out, "commentary": ball.commentary,
        "scorecard": ball.scorecard, "created_at": timestamp(ball.created_at),
    }


def match_frame(match, card):
    return {
        "id": match.id, "title": match.title, "team_a": match.team_a, "team_b": match.team_b,
        "status": match.status, "current_innings": match.current_innings,
        "current_over": match.current_over, "last_seq": match.last_seq,
        "cycle": match.cycle, "format_overs": match.format_overs, "scorecard": card,
    }


async def replay(db, match_id, since):
    rows = (await db.scalars(select(Ball).where(
        Ball.match_id == match_id, Ball.seq > since,
    ).order_by(Ball.seq))).all()
    return [ball_frame(b) for b in rows]


def simulated_delivery(balls, innings):
    names = (["R. Sharma", "S. Gill", "V. Kohli", "S. Yadav", "H. Pandya", "R. Jadeja",
              "R. Pant", "A. Patel", "J. Bumrah", "K. Yadav", "M. Siraj"] if innings == 1 else
             ["T. Head", "D. Warner", "M. Marsh", "G. Maxwell", "S. Smith", "M. Stoinis",
              "A. Carey", "P. Cummins", "M. Starc", "A. Zampa", "J. Hazlewood"])
    bowlers = ["M. Starc", "P. Cummins", "A. Zampa", "J. Hazlewood"] if innings == 1 else [
        "J. Bumrah", "M. Siraj", "K. Yadav", "R. Jadeja"]
    outs = {b.player_out or b.batter for b in balls if b.is_wicket}
    available = [name for name in names if name not in outs]
    legal = sum(b.is_legal for b in balls)
    batter = available[(legal // 6) % 2] if len(available) > 1 else available[0]
    other = next((name for name in available if name != batter), "Non-striker")
    outcome = random.choices(["dot", "one", "two", "four", "six", "extra", "wicket"],
                             weights=[30, 30, 10, 12, 6, 6, 6])[0]
    values = {"batter": batter, "non_striker": other, "bowler": bowlers[(legal // 6) % len(bowlers)]}
    if outcome == "extra":
        values.update(runs_extras=1, extra_type=random.choice(["wide", "noball"]))
    elif outcome == "wicket":
        values.update(is_wicket=True, wicket_type="caught", player_out=batter)
    else:
        values["runs_batter"] = {"dot": 0, "one": 1, "two": 2, "four": 4, "six": 6}[outcome]
    return Delivery(**values)


async def begin_next_cycle(db, match_id):
    async with match_locks[match_id]:
        match = await get_match(db, match_id, lock=True)
        if match.id != settings.demo_match_id or match.status != "completed":
            raise HTTPException(409, "Only a completed demo match can start a new cycle")
        start_next_cycle(match)
        state = match_frame(match, await current_card(db, match))
        await db.commit()
        await bus.publish(match_id, {"type": "match_state", "phase": "cycle_started",
                                     "reason": None, "match": state})
        return state


async def ingest(db, match_id, delivery=None):
    async with match_locks[match_id]:
        match = await get_match(db, match_id, lock=True)
        if match.status != "live":
            raise HTTPException(409, "Match is not live")
        innings, cycle = match.current_innings, match.cycle
        balls = await innings_balls(db, match_id, cycle, innings)
        legal = sum(b.is_legal for b in balls)
        delivery = delivery or simulated_delivery(balls, innings)
        target = None
        if innings == 2:
            first = await innings_balls(db, match_id, cycle, 1)
            target = sum(b.runs_batter + b.runs_extras for b in first) + 1
        match.last_seq += 1
        ball = Ball(match_id=match_id, seq=match.last_seq, cycle=cycle, innings=innings,
                    over_num=legal // 6, ball_in_over=legal % 6 + 1,
                    is_legal=delivery.is_legal, scorecard={}, **delivery.model_dump())
        db.add(ball)
        await db.flush()
        card = scorecard([*balls, ball], innings=innings, cycle=cycle, target=target)
        ball.scorecard = card
        over_done = ball.is_legal and ball.ball_in_over == 6
        phase, reason = advance_match(match, card)
        if over_done:
            await settle_over(db, match_id, cycle, innings, ball.over_num)
        state = match_frame(match, await current_card(db, match)) if phase else None
        await db.commit()
        frame = ball_frame(ball)
        await bus.publish(match_id, frame)
        if phase:
            await bus.publish(match_id, {"type": "match_state", "phase": phase,
                                         "reason": reason, "match": state})
        if over_done or phase:
            board = await leaderboard(db, match_id, cycle)
            await bus.publish(match_id, {"type": "leaderboard_update", "match_id": match_id,
                                         "over": ball.over_num, "leaderboard": board})
        from app.services.ai_service import spawn, write_commentary, write_summary
        spawn(write_commentary(match_id, ball.seq, frame))
        if phase:
            spawn(write_summary(match_id, cycle, innings))
        return frame
