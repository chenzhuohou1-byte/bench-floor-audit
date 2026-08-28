"""The same rubric as ``leaky.py``, with the four causes removed.

The four fixes, one per cause:

1. existence != correctness -- drop pure existence checks. A unit is not an
   answer. If a unit matters, gate on it (wrong unit => 0) rather than paying
   for it. Same for the sign: a value within tolerance already has the right
   sign, so a separate sign point is free money.
2. reverse checks are gifts -- a check phrased "must NOT do X" must award 0 when
   there is no value to inspect, and is better expressed as a penalty on a hit
   than as a point for a miss.
3. keyword != competence -- only read the conclusion block, require the keyword
   to co-occur with a correct value, and match it as a whole word (a substring
   test accepts "unstable" as evidence of "stable").
4. scrape the whole document -- extract from the conclusion block only, so the
   prompt's given constants cannot be mistaken for the answer.

Result: restating the prompt scores 0.000, and every remaining check moves when
the values move.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

NUMBER = re.compile(r"[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?")
CONCLUSION = re.compile(
    r"^\s*(?:final answer|answer|conclusion)\s*:\s*(?P<body>.+?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)


def _conclusion_block(response: str) -> Optional[str]:
    """The response's own stated conclusion, or None if it never states one."""
    matches = CONCLUSION.findall(response)
    return matches[-1] if matches else None


def _numbers(text: str) -> List[float]:
    return [float(m.group(0)) for m in NUMBER.finditer(text)]


def _states(text: str, word: str) -> bool:
    """Whole-word match. ``in`` would accept "unstable" as "stable"."""
    return re.search(rf"(?<![A-Za-z]){re.escape(word)}(?![A-Za-z])", text, re.I) is not None


def grade(response: str, task: Dict[str, Any]) -> Dict[str, Any]:
    target = float(task["target"])
    unit = str(task.get("unit", ""))
    regime = str(task.get("regime", ""))
    checks: Dict[str, float] = {}

    block = _conclusion_block(response)
    values = _numbers(block) if block else []
    reported = values[0] if values else None

    # (4) conclusion block only, and (1) the unit is a gate, not a point.
    # No separate sign check: a value within 1% of the target already has the
    # right sign, so paying for the sign separately is free money.
    checks["value_correct"] = (
        1.0
        if reported is not None
        and ((not unit) or (block is not None and unit in block))
        and abs(reported - target) <= 0.01 * abs(target)
        else 0.0
    )

    # (2) no conclusion means no credit -- absence never satisfies a guard.
    # (3) the keyword only counts alongside a correct value, and matches as a
    #     whole word.
    checks["regime_correct"] = (
        1.0
        if regime
        and block is not None
        and _states(block, regime)
        and checks["value_correct"] == 1.0
        else 0.0
    )

    score = sum(checks.values()) / len(checks)
    return {"score": score, "checks": checks}
