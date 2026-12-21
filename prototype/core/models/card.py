from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class NumberCard:
    """A number card with value range [1, 11]."""

    value: int

    def __post_init__(self) -> None:
        if not 1 <= self.value <= 11:
            raise ValueError(f"Card value must be in [1,11], got {self.value}")
