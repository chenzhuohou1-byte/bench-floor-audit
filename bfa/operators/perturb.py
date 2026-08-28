"""Operator 1 -- per-value numeric perturbation. The headline floor probe."""

from __future__ import annotations

from typing import Optional

from ..numbers import format_like, rewrite_numbers
from .base import Context, Operator


class PerturbOperator(Operator):
    """Multiply every value in the response by a constant factor.

    Text, units, LaTeX, ordering and digit count stay byte-identical, so any
    surviving score was awarded without reading the numbers. That surviving
    score is the false-positive floor.

    The factor is deliberately not 1.0-ish and not a round ratio -- see the
    limitations in the README: a positive factor preserves every sign, and a
    single global factor preserves ratios between values. Run ``signflip`` for
    the first, and vary ``--factor`` for the second.
    """

    name = "perturb"
    kind = "floor"
    needs_response = True
    question = "How many points survive when every value is wrong?"
    accepts = ("factor", "offset")

    def __init__(self, factor: float = 7.3, offset: float = 0.0):
        if factor == 1.0 and offset == 0.0:
            raise ValueError("factor=1.0 with offset=0.0 is a no-op")
        self.factor = factor
        self.offset = offset

    def apply(self, response: str, ctx: Context) -> Optional[str]:
        def mapper(tok):
            new = tok.value * self.factor + self.offset
            if new == tok.value:
                return None  # zeros under a pure factor; nothing to say
            return format_like(new, tok.text)

        out, changed = rewrite_numbers(response, mapper, ctx.protect)
        return out if changed else None
