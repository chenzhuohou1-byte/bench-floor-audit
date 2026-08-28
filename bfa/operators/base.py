"""Operator protocol shared by every perturbation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class Context:
    """Everything an operator may need besides the response text."""

    prompt: str = ""
    labels: List[Tuple[str, str]] = field(default_factory=list)
    protect: List[str] = field(default_factory=list)
    refusal: str = (
        "The problem is restated above. Without additional information "
        "I cannot produce the requested values."
    )


class Operator:
    """Base class for perturbations.

    Subclasses set ``name`` / ``kind`` / ``needs_response`` and implement ``apply``.

    ``kind`` matters when reading a report:

    * ``floor``      -- surviving score is a floor: points earned regardless of
                        whether the answer is right. Lower is better; target 0.
    * ``diagnostic`` -- surviving score is not a floor. Read it per check: a
                        check that does *not* move under the perturbation is
                        not actually testing what it claims to test.
    """

    name = "operator"
    kind = "floor"
    needs_response = True  # False -> runnable before any model call (zero API cost)
    question = ""  # what this operator answers, shown in reports
    accepts: Tuple[str, ...] = ()  # constructor kwargs build_operators may forward

    def apply(self, response: str, ctx: Context) -> Optional[str]:
        """Return the perturbed response, or None if not applicable."""
        raise NotImplementedError
