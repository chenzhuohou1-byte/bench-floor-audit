"""Operator 4 -- restate the prompt and refuse. Zero API cost."""

from __future__ import annotations

from typing import Optional

from .base import Context, Operator


class RestateRefuseOperator(Operator):
    """Build a response that echoes the prompt, then declines to answer.

    This is the only operator that needs no model response at all: it is
    synthesized from the task itself. So it runs before you spend a cent, and it
    is the one to gate a new task on -- a task whose restate score is not 0.000
    is not ready to be added to the bank.

    Anything it scores is unambiguously free. The response contains no work, no
    values of its own and no conclusion. Typical culprits:

    * existence checks -- ``non_empty_answer``, ``has_unit``, ``target_extracted``
    * reverse checks written as ``val is None or val < limit``, where a missing
      value satisfies the guard and the point is *awarded for absence*
    * keyword checks whose keyword is already in the prompt
    * whole-document number scraping, which finds the prompt's given constants
    """

    name = "restate"
    kind = "floor"
    needs_response = False
    question = "How many points does restating the prompt and refusing earn?"

    def apply(self, response: str, ctx: Context) -> Optional[str]:
        if not ctx.prompt.strip():
            return None
        return f"{ctx.prompt.strip()}\n\n{ctx.refusal.strip()}\n"
