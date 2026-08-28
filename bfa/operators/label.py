"""Operator 3 -- conclusion label swap. Diagnostic."""

from __future__ import annotations

import re
from typing import Optional

from .base import Context, Operator


class LabelSwapOperator(Operator):
    """Swap each conclusion label for its stated opposite.

    Numbers are untouched; only the verdict changes -- ``stable`` becomes
    ``unstable``, ``converges`` becomes ``diverges``, ``allowed`` becomes
    ``forbidden``. A check on a categorical conclusion should collapse. If it
    does not, the check is matching a keyword that appears somewhere in the
    document regardless of what was concluded, which is the ``keyword !=
    competence`` failure: the graded word often occurs in the prompt itself, so
    the response inherits it for free.

    Pairs come from ``Context.labels`` and are swapped simultaneously, so an
    A->B, B->A pair cannot round-trip back to the original.
    """

    name = "label"
    kind = "diagnostic"
    needs_response = True
    question = "Which checks accept the opposite conclusion?"

    def apply(self, response: str, ctx: Context) -> Optional[str]:
        if not ctx.labels:
            return None

        mapping = {}
        for a, b in ctx.labels:
            if a and b:
                mapping[a.lower()] = b
                mapping[b.lower()] = a
        if not mapping:
            return None

        # Longest first so "not stable" wins over "stable" when both are listed.
        alternates = sorted(mapping, key=len, reverse=True)
        pattern = re.compile(
            r"(?<![A-Za-z])(" + "|".join(re.escape(k) for k in alternates) + r")(?![A-Za-z])",
            re.IGNORECASE,
        )

        def _match_case(source: str, target: str) -> str:
            if source.isupper():
                return target.upper()
            if source[:1].isupper():
                return target[:1].upper() + target[1:]
            return target

        hits = 0

        def _sub(m: re.Match) -> str:
            nonlocal hits
            hits += 1
            return _match_case(m.group(0), mapping[m.group(0).lower()])

        out = pattern.sub(_sub, response)
        return out if hits else None
