"""Batting ends and bowling allocations for simulated deliveries."""
from collections import Counter
from dataclasses import dataclass, field
from random import choices, choice

from app.schemas import Delivery

BATTING = {
    1: ("R. Sharma", "S. Gill", "V. Kohli", "S. Yadav", "H. Pandya", "R. Jadeja",
        "R. Pant", "A. Patel", "J. Bumrah", "K. Yadav", "M. Siraj"),
    2: ("T. Head", "D. Warner", "M. Marsh", "G. Maxwell", "S. Smith", "M. Stoinis",
        "A. Carey", "P. Cummins", "M. Starc", "A. Zampa", "J. Hazlewood"),
}
# Five primary bowlers, followed by backups for manually injected or older logs.
BOWLING = {
    1: ("M. Starc", "P. Cummins", "A. Zampa", "J. Hazlewood", "G. Maxwell", "M. Marsh", "M. Stoinis"),
    2: ("J. Bumrah", "M. Siraj", "K. Yadav", "R. Jadeja", "H. Pandya", "A. Patel", "S. Yadav"),
}


def running_runs(ball):
    """Exclude the automatic one-run penalty for a wide or no-ball."""
    penalty = int(ball.extra_type in ("wide", "noball"))
    return ball.runs_batter + ball.runs_extras - penalty


@dataclass
class BattingEnds:
    order: tuple
    striker: str | None
    non_striker: str | None
    entered: set = field(default_factory=set)
    dismissed: set = field(default_factory=set)

    @classmethod
    def opening(cls, order):
        return cls(order, order[0], order[1], set(order[:2]))

    def apply(self, ball, legal_count):
        # Older logs used a simplified rotation. Adopt their recorded pair when
        # possible, then follow the new rules from the most recent delivery.
        if (ball.batter in self.order and ball.non_striker in self.order
                and ball.batter != ball.non_striker
                and not {ball.batter, ball.non_striker} & self.dismissed):
            self.striker, self.non_striker = ball.batter, ball.non_striker
            self.entered.update((ball.batter, ball.non_striker))
        if running_runs(ball) % 2:
            self.striker, self.non_striker = self.non_striker, self.striker
        if ball.is_wicket:
            out = ball.player_out or ball.batter
            self.dismissed.add(out)
            replacement = next((p for p in self.order if p not in self.entered), None)
            if replacement is None:
                replacement = next((p for p in self.order
                                    if p not in self.dismissed and p not in (self.striker, self.non_striker)), None)
            if self.striker == out:
                self.striker = replacement
            elif self.non_striker == out:
                self.non_striker = replacement
            if replacement:
                self.entered.add(replacement)
        if ball.is_legal and legal_count % 6 == 0:
            self.striker, self.non_striker = self.non_striker, self.striker


def batting_ends(balls, innings):
    ends = BattingEnds.opening(BATTING[innings])
    legal = 0
    for ball in balls:
        legal += int(ball.is_legal)
        ends.apply(ball, legal)
    return ends


def bowling_options(balls, innings, format_overs):
    bowlers = BOWLING[innings]
    legal = 0
    counts = Counter()
    by_over = {}
    for ball in balls:
        by_over.setdefault(legal // 6, ball.bowler)
        counts[ball.bowler] += int(ball.is_legal)
        legal += int(ball.is_legal)
    over = legal // 6
    if over in by_over:
        return [by_over[over]]
    limit = ((format_overs + 4) // 5) * 6
    previous = by_over.get(over - 1)
    # Rotate the five primary bowlers. Backups help recover older logs.
    rotation = over % 5
    ordered = bowlers[rotation:5] + bowlers[:rotation] + bowlers[5:]
    return [b for b in ordered if b != previous and counts[b] < limit]


def random_delivery():
    outcome = choices(("dot", "one", "two", "four", "six", "extra", "wicket"),
                      weights=(30, 30, 10, 12, 6, 6, 6))[0]
    if outcome == "extra":
        return Delivery(runs_extras=1, extra_type=choice(("wide", "noball")))
    if outcome == "wicket":
        return Delivery(is_wicket=True, wicket_type="caught")
    return Delivery(runs_batter={"dot": 0, "one": 1, "two": 2, "four": 4, "six": 6}[outcome])


def prepare_delivery(balls, innings, format_overs, delivery=None):
    ends = batting_ends(balls, innings)
    options = bowling_options(balls, innings, format_overs)
    if not ends.striker or not ends.non_striker or not options:
        raise ValueError("No eligible batting pair or bowler")
    delivery = delivery or random_delivery()
    supplied = delivery.model_fields_set
    if "batter" in supplied and delivery.batter != ends.striker:
        raise ValueError(f"Striker must be {ends.striker}")
    if "non_striker" in supplied and delivery.non_striker != ends.non_striker:
        raise ValueError(f"Non-striker must be {ends.non_striker}")
    if "bowler" in supplied and delivery.bowler not in options:
        raise ValueError("Bowler is ineligible for this over")
    out = delivery.player_out
    if delivery.is_wicket:
        out = out or ends.striker
        if out not in (ends.striker, ends.non_striker):
            raise ValueError("Dismissed player must be at the crease")
        if out != ends.striker and delivery.wicket_type != "run-out":
            raise ValueError("Only a run-out can dismiss the non-striker")
    elif out or delivery.wicket_type:
        raise ValueError("Wicket details require a dismissal")
    return delivery.model_copy(update={
        "batter": ends.striker, "non_striker": ends.non_striker,
        "bowler": delivery.bowler if "bowler" in supplied else options[0],
        "player_out": out,
    })
