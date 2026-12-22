"""Rules for advancing a simulated match after a delivery."""


def innings_end_reason(card, format_overs):
    if card["target"] is not None and card["runs"] >= card["target"]:
        return "target_reached"
    if card["wickets"] >= 10:
        return "all_out"
    if card["legal_balls"] >= format_overs * 6:
        return "overs_complete"
    return None


def advance_match(match, card):
    """Update the match after a ball and return a lifecycle event name."""
    match.current_over = card["legal_balls"] // 6
    reason = innings_end_reason(card, match.format_overs)
    if not reason:
        return None, None
    if match.current_innings == 1:
        match.current_innings, match.current_over = 2, 0
        return "innings_started", reason
    match.status = "completed"
    return "completed", reason


def start_next_cycle(match):
    """Keep the match ID and sequence while clearing the active innings."""
    match.cycle += 1
    match.current_innings, match.current_over, match.status = 1, 0, "live"


def prediction_status(prediction, match):
    if prediction.points_awarded is not None:
        return "scored"
    if (prediction.cycle < match.cycle
            or prediction.innings < match.current_innings
            or match.status == "completed"):
        return "void"
    return "pending"


def cycle_result(first, second, team_a, team_b):
    """Describe a completed two-innings demo using its final scorecards."""
    if not first or not second:
        return None
    a, b = first["runs"], second["runs"]
    if a == b:
        return {"winner": None, "margin": "Tie"}
    if b > a:
        return {"winner": team_b, "margin": f"{10 - second['wickets']} wickets"}
    return {"winner": team_a, "margin": f"{a - b} runs"}
