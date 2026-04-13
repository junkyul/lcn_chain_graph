from __future__ import annotations

from dataclasses import dataclass
import random


@dataclass
class IntervalParameterizer:
    seed: int = 42

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)
        self._role_ranges = {
            "atom_prior": ((0.08, 0.35), (0.03, 0.12)),
            "component_relation": ((0.18, 0.60), (0.04, 0.16)),
            "conditional_link": ((0.20, 0.78), (0.04, 0.18)),
        }

    def bounds_for(self, role: str, *, scope_size: int = 1) -> tuple[float, float]:
        center_range, width_range = self._role_ranges.get(role, ((0.2, 0.7), (0.05, 0.12)))
        center = self._rng.uniform(*center_range)
        half_width = self._rng.uniform(*width_range) / max(1.0, scope_size / 2.0)
        lower = max(0.0, round(center - half_width, 3))
        upper = min(1.0, round(center + half_width, 3))
        if lower == upper:
            upper = min(1.0, round(lower + 0.01, 3))
        return lower, upper
