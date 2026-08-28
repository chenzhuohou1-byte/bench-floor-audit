"""Grader adapter.

A grader is anything that turns a response into a score. To be auditable it
must also report *per-check* scores: the floor is only actionable once you know
which check handed the points over.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import sys
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Mapping


@dataclass
class GradeResult:
    """Total score plus the breakdown that produced it."""

    score: float
    checks: Dict[str, float] = field(default_factory=dict)

    @classmethod
    def coerce(cls, raw: Any) -> "GradeResult":
        if isinstance(raw, GradeResult):
            return raw
        if isinstance(raw, (int, float, bool)):
            return cls(score=float(raw))
        if isinstance(raw, Mapping):
            checks = {str(k): float(v) for k, v in dict(raw.get("checks", {})).items()}
            if "score" in raw:
                return cls(score=float(raw["score"]), checks=checks)
            if checks:
                return cls(score=sum(checks.values()) / len(checks), checks=checks)
            # A bare {check_name: value} mapping.
            checks = {str(k): float(v) for k, v in raw.items()}
            if not checks:
                return cls(score=0.0)
            return cls(score=sum(checks.values()) / len(checks), checks=checks)
        raise TypeError(f"grader returned an unsupported type: {type(raw)!r}")


class Grader:
    """Wraps a ``grade(response, task) -> float | dict | GradeResult`` callable."""

    def __init__(self, fn: Callable[..., Any], name: str = ""):
        self._fn = fn
        self.name = name or getattr(fn, "__name__", "grader")

    def grade(self, response: str, task: Any) -> GradeResult:
        try:
            raw = self._fn(response, task)
        except TypeError:
            raw = self._fn(response)
        return GradeResult.coerce(raw)


def load_grader(spec: str) -> Grader:
    """Load a grader from ``module.path:attr`` or ``./path/to/file.py:attr``.

    The attribute may be a callable or an object with a ``grade`` method.
    """
    if ":" not in spec:
        raise ValueError(f"grader spec must be 'module_or_path:attr', got {spec!r}")
    target, attr = spec.rsplit(":", 1)

    if target.endswith(".py") or os.sep in target:
        path = os.path.abspath(target)
        if not os.path.isfile(path):
            raise ImportError(f"no such grader file: {path}")
        mod_name = "_bfa_grader_" + os.path.splitext(os.path.basename(path))[0]
        module_spec = importlib.util.spec_from_file_location(mod_name, path)
        if module_spec is None or module_spec.loader is None:
            raise ImportError(f"cannot import grader from {path}")
        module = importlib.util.module_from_spec(module_spec)
        sys.modules[mod_name] = module
        module_spec.loader.exec_module(module)
    else:
        module = importlib.import_module(target)

    obj = getattr(module, attr)
    if hasattr(obj, "grade") and not callable(obj):
        obj = obj.grade
    elif hasattr(obj, "grade") and callable(getattr(obj, "grade")):
        obj = getattr(obj, "grade")
    if not callable(obj):
        raise TypeError(f"{spec} is not callable and has no grade()")
    return Grader(obj, name=spec)
