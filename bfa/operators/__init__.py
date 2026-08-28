"""The perturbation operators.

Four of them, answering four different questions about a grader. Order matters
when you read a report: ``restate`` costs nothing and needs no model response,
so run it first; ``perturb`` is the headline floor; ``signflip`` and ``label``
localize *which* checks are hollow.
"""

from __future__ import annotations

from typing import Dict, List, Sequence, Type

from .base import Context, Operator
from .label import LabelSwapOperator
from .perturb import PerturbOperator
from .restate import RestateRefuseOperator
from .signflip import SignFlipOperator

REGISTRY: Dict[str, Type[Operator]] = {
    PerturbOperator.name: PerturbOperator,
    SignFlipOperator.name: SignFlipOperator,
    LabelSwapOperator.name: LabelSwapOperator,
    RestateRefuseOperator.name: RestateRefuseOperator,
}

# Cheapest-and-most-decisive first.
DEFAULT_OPERATORS: List[str] = [
    RestateRefuseOperator.name,
    PerturbOperator.name,
    SignFlipOperator.name,
    LabelSwapOperator.name,
]


def build_operators(names: Sequence[str] = (), **kwargs) -> List[Operator]:
    """Instantiate operators by name; unknown names raise."""
    selected = list(names) or DEFAULT_OPERATORS
    out: List[Operator] = []
    for name in selected:
        if name not in REGISTRY:
            known = ", ".join(sorted(REGISTRY))
            raise KeyError(f"unknown operator {name!r}; known operators: {known}")
        cls = REGISTRY[name]
        accepted = {k: v for k, v in kwargs.items() if k in cls.accepts}
        out.append(cls(**accepted))
    return out


__all__ = [
    "Context",
    "DEFAULT_OPERATORS",
    "LabelSwapOperator",
    "Operator",
    "PerturbOperator",
    "REGISTRY",
    "RestateRefuseOperator",
    "SignFlipOperator",
    "build_operators",
]
