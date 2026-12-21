from collections import defaultdict


def overs(legal_balls: int) -> str:
    return f"{legal_balls // 6}.{legal_balls % 6}"


def scorecard(balls, *, innings=1, cycle=1, target=None):
    """Calculate a single innings from deliveries in sequence order."""
    runs = wickets = legal = 0
    extras = dict.fromkeys(("wide", "noball", "bye", "legbye"), 0)
    batting = defaultdict(lambda: {"runs": 0, "balls": 0, "fours": 0, "sixes": 0, "out": False})
    bowling = defaultdict(lambda: {"legal_balls": 0, "runs": 0, "wickets": 0})
    over_runs = defaultdict(int)
    for b in balls:
        total = b.runs_batter + b.runs_extras
        runs += total
        wickets += int(b.is_wicket)
        legal += int(b.is_legal)
        over_runs[b.over_num] += total
        if b.extra_type:
            extras[b.extra_type] += b.runs_extras
        bat = batting[b.batter]
        bat["runs"] += b.runs_batter
        bat["balls"] += int(b.extra_type != "wide")
        bat["fours"] += int(b.runs_batter == 4)
        bat["sixes"] += int(b.runs_batter == 6)
        if b.is_wicket:
            batting[b.player_out or b.batter]["out"] = True
        bowl = bowling[b.bowler]
        bowl["legal_balls"] += int(b.is_legal)
        bowl["runs"] += b.runs_batter + (b.runs_extras if b.extra_type in ("wide", "noball") else 0)
        bowl["wickets"] += int(b.is_wicket and b.wicket_type != "run-out")
    batters = [
        {"name": name, **stats, "strike_rate": round(stats["runs"] * 100 / stats["balls"], 2) if stats["balls"] else 0}
        for name, stats in batting.items()
    ]
    bowlers = [
        {"name": name, **stats, "overs": overs(stats["legal_balls"]),
         "economy": round(stats["runs"] * 6 / stats["legal_balls"], 2) if stats["legal_balls"] else 0}
        for name, stats in bowling.items()
    ]
    batters.sort(key=lambda x: (-x["runs"], x["balls"], x["name"]))
    bowlers.sort(key=lambda x: (-x["wickets"], x["runs"], x["name"]))
    last = balls[-1] if balls else None
    return {
        "runs": runs, "wickets": wickets, "legal_balls": legal, "overs": overs(legal),
        "run_rate": round(runs * 6 / legal, 2) if legal else 0,
        "innings": innings, "cycle": cycle, "target": target, "extras": extras,
        "batting": batters, "bowling": bowlers,
        "highest_over": max(over_runs, key=over_runs.get) if over_runs else None,
        "highest_over_runs": max(over_runs.values()) if over_runs else 0,
        "batter": last.batter if last else None,
        "non_striker": last.non_striker if last else None,
        "bowler": last.bowler if last else None,
    }
