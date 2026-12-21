from types import SimpleNamespace

from app.services.predictions import actual_bucket, points
from app.services.scorecard import overs, scorecard


def delivery(**overrides):
    values = dict(batter="A", non_striker="B", bowler="C", runs_batter=0,
                  runs_extras=0, extra_type=None, is_legal=True, is_wicket=False,
                  wicket_type=None, player_out=None, over_num=0)
    values.update(overrides)
    return SimpleNamespace(**values)


def test_extras_and_legal_balls():
    balls = [
        delivery(runs_extras=1, extra_type="wide", is_legal=False),
        delivery(runs_batter=4),
        delivery(runs_extras=1, extra_type="noball", is_legal=False),
        delivery(runs_extras=2, extra_type="bye"),
        *[delivery() for _ in range(4)],
    ]
    card = scorecard(balls)
    assert card["runs"] == 8
    assert card["legal_balls"] == 6
    assert card["overs"] == "1.0"
    assert card["run_rate"] == 8
    assert card["batting"][0]["runs"] == 4
    assert card["bowling"][0]["runs"] == 6
    assert card["extras"] == {"wide": 1, "noball": 1, "bye": 2, "legbye": 0}


def test_rollover_and_run_out():
    card = scorecard([delivery(is_wicket=True, wicket_type="run-out", player_out="B")])
    assert card["wickets"] == 1
    assert card["bowling"][0]["wickets"] == 0
    assert next(b for b in card["batting"] if b["name"] == "B")["out"]
    assert overs(41) == "6.5"
    assert overs(42) == "7.0"


def test_prediction_scoring():
    assert [actual_bucket(n) for n in (0, 5, 6, 10, 11)] == ["0-5", "0-5", "6-10", "6-10", "11+"]
    assert points("0-5", "0-5") == 10
    assert points("0-5", "6-10") == 3
    assert points("0-5", "11+") == 0
