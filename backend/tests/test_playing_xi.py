from collections import Counter
from types import SimpleNamespace

import pytest

from app.schemas import Delivery
from app.services.playing_xi import BATTING, BOWLING, batting_ends, bowling_options, prepare_delivery
from app.services.scorecard import scorecard


def bowl(log, delivery=None, innings=1, overs=20):
    prepared = prepare_delivery(log, innings, overs, delivery or Delivery())
    ball = SimpleNamespace(**prepared.model_dump(), is_legal=prepared.is_legal,
                           over_num=sum(b.is_legal for b in log) // 6)
    log.append(ball)
    return ball


def test_odd_runs_and_over_end_rotate_strike():
    log = []
    first = bowl(log, Delivery(runs_batter=1))
    assert (first.batter, first.non_striker) == BATTING[1][:2]
    assert batting_ends(log, 1).striker == "S. Gill"
    for _ in range(5):
        assert bowl(log).batter == "S. Gill"
    next_ball = bowl(log)
    assert (next_ball.batter, next_ball.non_striker) == ("R. Sharma", "S. Gill")
    assert next_ball.bowler == BOWLING[1][1]


def test_wicket_at_over_end_and_non_striker_run_out():
    log = []
    for _ in range(5):
        bowl(log)
    wicket = bowl(log, Delivery(is_wicket=True, wicket_type="caught"))
    assert wicket.player_out == "R. Sharma"
    next_ball = bowl(log)
    assert (next_ball.batter, next_ball.non_striker) == ("S. Gill", "V. Kohli")
    bowl(log, Delivery(is_wicket=True, wicket_type="run-out", player_out="V. Kohli"))
    ends = batting_ends(log, 1)
    assert (ends.striker, ends.non_striker) == ("S. Gill", "S. Yadav")
    assert ends.dismissed == {"R. Sharma", "V. Kohli"}
    card = scorecard(log)
    assert card["wickets"] == 2
    assert sum(b["wickets"] for b in card["bowling"]) == 1


def test_extras_rotate_only_for_runs_taken_and_keep_bowler():
    log = []
    bowl(log, Delivery(runs_extras=1, extra_type="wide"))
    assert batting_ends(log, 1).striker == "R. Sharma"
    bowl(log, Delivery(runs_batter=1, runs_extras=1, extra_type="noball"))
    assert batting_ends(log, 1).striker == "S. Gill"
    bowl(log, Delivery(runs_extras=2, extra_type="wide"))
    assert batting_ends(log, 1).striker == "R. Sharma"
    bowl(log, Delivery(runs_extras=1, extra_type="bye"))
    assert batting_ends(log, 1).striker == "S. Gill"
    card = scorecard(log)
    assert card["legal_balls"] == 1
    assert card["runs"] == 6
    assert card["bowling"][0]["runs"] == 5
    assert len({b.bowler for b in log}) == 1


@pytest.mark.parametrize("innings", [1, 2])
def test_t20_bowling_quota_and_no_consecutive_overs(innings):
    log = []
    for _ in range(120):
        bowl(log, innings=innings)
    overs = [log[i].bowler for i in range(0, 120, 6)]
    assert all(a != b for a, b in zip(overs, overs[1:]))
    assert sorted(Counter(overs).values()) == [4, 4, 4, 4, 4]
    assert set(overs) == set(BOWLING[innings][:5])
    assert all(len({b.bowler for b in log[i:i + 6]}) == 1 for i in range(0, 120, 6))


def test_all_out_uses_each_batter_once_and_rejects_invalid_inputs():
    log = []
    dismissed = []
    for _ in range(10):
        dismissed.append(bowl(log, Delivery(is_wicket=True, wicket_type="caught")).player_out)
    assert dismissed[:2] == ["R. Sharma", "V. Kohli"]
    assert len(set(dismissed)) == 10
    assert scorecard(log)["wickets"] == 10
    with pytest.raises(ValueError, match="No eligible"):
        prepare_delivery(log, 1, 20, Delivery())
    with pytest.raises(ValueError, match="Striker"):
        prepare_delivery([], 1, 20, Delivery(batter="V. Kohli"))
    with pytest.raises(ValueError, match="Bowler"):
        prepare_delivery([], 1, 20, Delivery(bowler="R. Sharma"))
    with pytest.raises(ValueError, match="Only a run-out"):
        prepare_delivery([], 1, 20, Delivery(is_wicket=True, wicket_type="caught", player_out="S. Gill"))


def test_manual_bowler_cannot_bowl_consecutive_overs_or_change_mid_over():
    log = []
    bowl(log)
    with pytest.raises(ValueError, match="Bowler"):
        prepare_delivery(log, 1, 20, Delivery(bowler="P. Cummins"))
    for _ in range(5):
        bowl(log)
    with pytest.raises(ValueError, match="Bowler"):
        prepare_delivery(log, 1, 20, Delivery(bowler="M. Starc"))
    assert "M. Starc" not in bowling_options(log, 1, 20)


def test_manual_bowler_cannot_exceed_four_t20_overs():
    log = []
    for over in range(8):
        bowler = "M. Starc" if over % 2 == 0 else "P. Cummins"
        for _ in range(6):
            bowl(log, Delivery(bowler=bowler))
    assert "M. Starc" not in bowling_options(log, 1, 20)
    with pytest.raises(ValueError, match="Bowler"):
        prepare_delivery(log, 1, 20, Delivery(bowler="M. Starc"))
