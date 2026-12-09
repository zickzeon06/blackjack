from __future__ import annotations


def is_bust(score: int, bust_limit: int) -> bool:
    return score > bust_limit


def hits_target(score: int, target: int) -> bool:
    return score == target
