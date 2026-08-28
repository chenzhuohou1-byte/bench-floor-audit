"""Operator 2 -- sign flip. Diagnostic, not a floor."""

from __future__ import annotations

from typing import Optional

from ..numbers import format_like, rewrite_numbers
from .base import Context, Operator


class SignFlipOperator(Operator):
    """Negate every value, leaving magnitudes intact.

    This is the blind spot of ``perturb``: a positive factor never changes a
    sign, so a check that only ever looks at ``abs(x)`` -- or that compares
    against a tolerance window symmetric about zero -- passes the floor probe
    while being indifferent to direction.

    Read this per check rather than as a total. Physics answers where the sign
    *is* the answer (a direction, a phase, a stability criterion) should collapse
    here; magnitudes-only checks legitimately should not. The finding is a check
    that claims to test direction and does not move.
    """

    name = "signflip"
    kind = "diagnostic"
    needs_response = True
    question = "Which checks are indifferent to the sign of the answer?"

    def apply(self, response: str, ctx: Context) -> Optional[str]:
        def mapper(tok):
            if tok.value == 0:
                return None
            return format_like(-tok.value, tok.text)

        out, changed = rewrite_numbers(response, mapper, ctx.protect)
        return out if changed else None
