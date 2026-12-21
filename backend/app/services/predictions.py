from sqlalchemy import select

from app.models import Ball, Prediction, User

BUCKETS = ("0-5", "6-10", "11+")


def actual_bucket(runs):
    return BUCKETS[0 if runs <= 5 else 1 if runs <= 10 else 2]


def points(predicted, actual):
    distance = abs(BUCKETS.index(predicted) - BUCKETS.index(actual))
    return 10 if distance == 0 else 3 if distance == 1 else 0


async def settle_over(db, match_id, cycle, innings, over):
    balls = (await db.scalars(select(Ball).where(
        Ball.match_id == match_id, Ball.cycle == cycle,
        Ball.innings == innings, Ball.over_num == over,
    ))).all()
    actual = actual_bucket(sum(b.runs_batter + b.runs_extras for b in balls))
    predictions = (await db.scalars(select(Prediction).where(
        Prediction.match_id == match_id, Prediction.cycle == cycle,
        Prediction.innings == innings, Prediction.over_num == over,
        Prediction.points_awarded.is_(None),
    ))).all()
    for prediction in predictions:
        prediction.points_awarded = points(prediction.bucket, actual)


async def leaderboard(db, match_id, cycle, limit=20):
    from sqlalchemy import func

    rows = (await db.execute(
        select(User.id, User.name, func.sum(Prediction.points_awarded), func.count(Prediction.id))
        .join(Prediction, Prediction.user_id == User.id)
        .where(Prediction.match_id == match_id, Prediction.cycle == cycle,
               Prediction.points_awarded.is_not(None))
        .group_by(User.id, User.name)
        .order_by(func.sum(Prediction.points_awarded).desc(), User.name, User.id)
        .limit(limit)
    )).all()
    return [{"rank": i, "user_id": row[0], "name": row[1], "points": row[2],
             "predictions_count": row[3]} for i, row in enumerate(rows, 1)]
