from sqlalchemy import func, select

from app.models import Ball
from app.services.lifecycle import cycle_result


async def cycle_history(db, match, limit):
    oldest = max(1, match.cycle - limit + 1)
    # The last stored snapshot in each innings is enough to reconstruct the history.
    rows = (await db.execute(select(
        Ball.cycle, Ball.innings, func.max(Ball.seq),
    ).where(Ball.match_id == match.id, Ball.cycle >= oldest)
      .group_by(Ball.cycle, Ball.innings))).all()
    sequences = [row[2] for row in rows]
    snapshots = {}
    if sequences:
        balls = (await db.scalars(select(Ball).where(
            Ball.match_id == match.id, Ball.seq.in_(sequences),
        ))).all()
        snapshots = {(b.cycle, b.innings): b.scorecard for b in balls}
    result = []
    for cycle in range(match.cycle, oldest - 1, -1):
        first = snapshots.get((cycle, 1))
        second = snapshots.get((cycle, 2))
        completed = cycle < match.cycle or match.status == "completed"
        result.append({
            "cycle": cycle, "status": "completed" if completed else "live",
            "innings": {"1": first, "2": second},
            "result": cycle_result(first, second, match.team_a, match.team_b) if completed else None,
        })
    return result
