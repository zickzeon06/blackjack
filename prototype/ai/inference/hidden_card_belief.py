"""Rule-based hidden-card tracking; accepts only the observer's legal view.

Weights are uniform over values not excluded by legal observations. The game
has one shared set of 1..11, reset each round, with no number-card discard pile.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass


def hidden_epoch(obs: dict) -> tuple:
    return (obs.get("match_id"), obs["viewer"]["id"], obs["round"]["index"],
            obs["opponent"].get("hidden_revision"))


@dataclass(frozen=True)
class HiddenBelief:
    probabilities: tuple[float, ...]
    known_counts: tuple[int, ...]
    status: str  # estimated | deduced | revealed | no_hidden | unavailable


class RuleHiddenBelief:
    def __init__(self) -> None:
        self.epoch: tuple | None = None
        self.known_counts = [0] * 11
        self.revealed_value: int | None = None

    def update(self, obs: dict) -> HiddenBelief:
        epoch = hidden_epoch(obs)
        if epoch != self.epoch:
            self.epoch = epoch
            self.known_counts = [0] * 11
            self.revealed_value = None
        op = obs["opponent"]
        zeros = (0.0,) * 11
        if not op.get("has_hidden_card", False):
            return HiddenBelief(zeros, tuple(self.known_counts), "no_hidden")
        if op.get("hidden_known") and op.get("hidden_value") in range(1, 12):
            self.revealed_value = op["hidden_value"]
        if self.revealed_value is not None:
            return HiddenBelief(tuple(float(v == self.revealed_value) for v in range(1, 12)),
                                tuple(self.known_counts), "revealed")
        copies = obs.get("rules", {}).get("number_decks")
        if type(copies) is not int or copies != 1 or epoch[0] is None or epoch[3] is None:
            return HiddenBelief(zeros, tuple(self.known_counts), "unavailable")
        visible = list(obs["viewer"]["hand"]) + list(op["open_hand"])
        if obs["viewer"].get("hidden_card") is not None:
            visible.append(obs["viewer"]["hidden_card"])
        counts = Counter(visible)
        evidence = obs.get("hidden_evidence", {})
        if (evidence.get("round_index"), evidence.get("hidden_revision")) == (epoch[2], epoch[3]):
            for value in evidence.get("seen_values", []):
                counts[value] = max(1, counts[value])
        # A value seen and returned can be DRAWN again, but cannot become the
        # opponent's unchanged hidden card. Reset this history on replacement.
        self.known_counts = [max(old, counts[v]) for v, old in enumerate(self.known_counts, 1)]
        remaining = [max(0, copies - n) for n in self.known_counts]
        total = sum(remaining)
        if not total or any(n > copies for n in self.known_counts):
            return HiddenBelief(zeros, tuple(self.known_counts), "unavailable")
        if (evidence.get("round_index"), evidence.get("hidden_revision")) == (epoch[2], epoch[3]):
            deduced = set(evidence.get("deduced_values", []))
            if deduced:
                if len(deduced) != 1 or next(iter(deduced)) not in range(1, 12) or not remaining[next(iter(deduced)) - 1]:
                    return HiddenBelief(zeros, tuple(self.known_counts), "unavailable")
                return HiddenBelief(tuple(float(v in deduced) for v in range(1, 12)),
                                    tuple(self.known_counts), "deduced")
        return HiddenBelief(tuple(n / total for n in remaining), tuple(self.known_counts), "estimated")
