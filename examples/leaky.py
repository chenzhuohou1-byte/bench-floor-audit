"""A deliberately leaky grader, written the way graders actually get written.

Every check here looks reasonable in isolation. Run the audit and most of the
score survives having every number replaced. See ``tightened.py`` for the same
rubric with the four causes removed.

Each of the four causes appears once:

* existence != correctness  -> ``has_unit``, ``non_empty``
* reverse check is a gift   -> ``not_negative``
* keyword != competence     -> ``mentions_regime``
* scrape the whole document -> ``value_close`` searching everywhere
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

NUMBER = re.compile(r"[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?")


def _all_numbers(text: str) -> List[float]:
    return [float(m.group(0)) for m in NUMBER.finditer(text)]


def grade(response: str, task: Dict[str, Any]) -> Dict[str, Any]:
    target = float(task["target"])
    unit = str(task.get("unit", ""))
    regime = str(task.get("regime", ""))
    checks: Dict[str, float] = {}

    checks["non_empty"] = 1.0 if response.strip() else 0.0

    checks["has_unit"] = 1.0 if unit and unit in response else 0.0

    values = _all_numbers(response)
    # Anywhere in the document is fine, right?
    checks["value_close"] = (
        1.0
        if any(abs(v - target) <= 0.01 * abs(target) for v in values)
        else 0.0
    )

    # "Sanity check: the answer must not be negative." Absence satisfies it.
    reported = values[0] if values else None
    checks["not_negative"] = 1.0 if reported is None or reported >= 0 else 0.0

    checks["mentions_regime"] = 1.0 if regime and regime.lower() in response.lower() else 0.0

    score = sum(checks.values()) / len(checks)
    return {"score": score, "checks": checks}
