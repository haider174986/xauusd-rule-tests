"""How far is a result from what chance gives?"""
from __future__ import annotations

import numpy as np


def two_sided(real: float, runs: np.ndarray) -> float:
    """Share of the chance runs that land at least as far from their own average as the real figure.
    The real figure counts as one more run, so the answer is never zero."""
    middle = runs.mean()
    as_far = np.sum(np.abs(runs - middle) >= abs(real - middle) - 1e-12)
    return float((as_far + 1) / (len(runs) + 1))


def against_runs(name: str, n: int, real: float, runs: np.ndarray, unit: str = "%", digits: int = 1) -> dict:
    """One row of a result. runs: the same figure in every chance run.
    band95 is where 95% of the chance runs land: if it holds the real figure, chance is enough."""
    def tidy(x) -> float:
        return round(float(x), digits) + 0.0        # + 0.0 turns -0.0 into 0.0

    return {"name": name, "n": int(n), "unit": unit, "real": tidy(real), "chance": tidy(runs.mean()),
            "band95": [tidy(np.quantile(runs, q)) for q in (0.025, 0.975)], "p": round(two_sided(real, runs), 4)}
