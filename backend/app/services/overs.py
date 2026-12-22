from collections import defaultdict

from sqlalchemy import select

from app.models import Ball


def summarize_overs(balls, innings_complete=False):
    groups = defaultdict(list)
    for ball in balls:
        groups[ball.over_num].append(ball)
    summaries = []
    for over, deliveries in sorted(groups.items(), reverse=True):
        legal = sum(int(b.is_legal) for b in deliveries)
        summaries.append({
            "over": over,
            "runs": sum(b.runs_batter + b.runs_extras for b in deliveries),
            "wickets": sum(int(b.is_wicket) for b in deliveries),
            "extras": sum(b.runs_extras for b in deliveries),
            "legal_balls": legal,
            "status": "complete" if legal >= 6 else "ended" if innings_complete else "in_progress",
            "bowlers": list(dict.fromkeys(b.bowler for b in deliveries)),
            "deliveries": [{
                "seq": b.seq, "ball_in_over": b.ball_in_over, "batter": b.batter,
                "bowler": b.bowler, "runs_batter": b.runs_batter, "runs_extras": b.runs_extras,
                "extra_type": b.extra_type, "is_legal": b.is_legal,
                "is_wicket": b.is_wicket, "wicket_type": b.wicket_type,
                "player_out": b.player_out,
            } for b in deliveries],
        })
    return summaries


async def over_history(db, match, cycle, innings):
    balls = (await db.scalars(select(Ball).where(
        Ball.match_id == match.id, Ball.cycle == cycle, Ball.innings == innings,
    ).order_by(Ball.seq))).all()
    ended = (cycle < match.cycle or
             (cycle == match.cycle and (innings < match.current_innings or match.status == "completed")))
    return summarize_overs(balls, innings_complete=ended)
