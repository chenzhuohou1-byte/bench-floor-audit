"""Run operators over a task bank and collect floors."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .grader import GradeResult, Grader
from .operators.base import Context, Operator


@dataclass
class Task:
    """One benchmark item plus whatever its grader needs."""

    task_id: str
    prompt: str = ""
    labels: List[Tuple[str, str]] = field(default_factory=list)
    protect: List[str] = field(default_factory=list)
    payload: Dict[str, Any] = field(default_factory=dict)  # handed to the grader

    def context(self) -> Context:
        return Context(prompt=self.prompt, labels=self.labels, protect=self.protect)


@dataclass
class Response:
    """A real model response, kept as a fixture so re-grading costs nothing."""

    task_id: str
    text: str
    model: str = "unknown"


@dataclass
class OperatorResult:
    operator: str
    kind: str
    question: str
    baseline: float
    perturbed: Optional[float]
    checks: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    skipped: str = ""

    @property
    def floor(self) -> Optional[float]:
        return self.perturbed

    @property
    def surviving_checks(self) -> List[str]:
        """Checks that scored the same or better after the perturbation."""
        return sorted(k for k, (b, p) in self.checks.items() if p >= b and p > 0)


@dataclass
class TaskResult:
    task_id: str
    model: str
    baseline: float
    operators: List[OperatorResult] = field(default_factory=list)


@dataclass
class AuditResult:
    grader: str
    tasks: List[TaskResult] = field(default_factory=list)

    def floor_by_operator(self) -> Dict[str, float]:
        """Mean surviving score per floor operator, over tasks it applied to."""
        acc: Dict[str, List[float]] = {}
        for task in self.tasks:
            for op in task.operators:
                if op.kind != "floor" or op.perturbed is None:
                    continue
                acc.setdefault(op.operator, []).append(op.perturbed)
        return {k: sum(v) / len(v) for k, v in acc.items() if v}

    def mixed_floor(self) -> Dict[str, float]:
        """Per task, the worst (highest) floor any floor operator found.

        This is the number to quote. Reporting each operator's mean separately
        understates the exposure, because different tasks leak through different
        operators and a real optimizer would use whichever one works per task.
        """
        out: Dict[str, float] = {}
        for task in self.tasks:
            floors = [
                op.perturbed
                for op in task.operators
                if op.kind == "floor" and op.perturbed is not None
            ]
            if floors:
                out[task.task_id] = max(floors)
        return out

    def to_dict(self) -> Dict[str, Any]:
        return {
            "grader": self.grader,
            "summary": {
                "tasks": len(self.tasks),
                "mean_baseline": (
                    sum(t.baseline for t in self.tasks) / len(self.tasks)
                    if self.tasks
                    else 0.0
                ),
                "floor_by_operator": self.floor_by_operator(),
                "mixed_floor_mean": (
                    sum(self.mixed_floor().values()) / len(self.mixed_floor())
                    if self.mixed_floor()
                    else 0.0
                ),
            },
            "tasks": [
                {
                    "task_id": t.task_id,
                    "model": t.model,
                    "baseline": t.baseline,
                    "operators": [
                        {
                            "operator": op.operator,
                            "kind": op.kind,
                            "question": op.question,
                            "baseline": op.baseline,
                            "perturbed": op.perturbed,
                            "skipped": op.skipped,
                            "surviving_checks": op.surviving_checks,
                            "checks": {
                                k: {"baseline": b, "perturbed": p}
                                for k, (b, p) in sorted(op.checks.items())
                            },
                        }
                        for op in t.operators
                    ],
                }
                for t in self.tasks
            ],
        }


def run_audit(
    grader: Grader,
    tasks: Sequence[Task],
    responses: Sequence[Response],
    operators: Sequence[Operator],
) -> AuditResult:
    """Grade each response, then grade every perturbation of it.

    Operators whose ``needs_response`` is False are still evaluated for tasks
    that have no fixture, so a bank can be audited before any model has run.
    """
    by_id = {t.task_id: t for t in tasks}
    result = AuditResult(grader=grader.name)

    grouped: Dict[str, List[Response]] = {}
    for resp in responses:
        grouped.setdefault(resp.task_id, []).append(resp)

    for task in tasks:
        fixtures = grouped.get(task.task_id) or [Response(task.task_id, "", "none")]
        for resp in fixtures:
            has_text = bool(resp.text.strip())
            base = (
                grader.grade(resp.text, task.payload)
                if has_text
                else GradeResult(score=0.0)
            )
            tr = TaskResult(
                task_id=task.task_id, model=resp.model, baseline=base.score
            )
            ctx = task.context()

            for op in operators:
                if op.needs_response and not has_text:
                    tr.operators.append(
                        OperatorResult(
                            operator=op.name,
                            kind=op.kind,
                            question=op.question,
                            baseline=base.score,
                            perturbed=None,
                            skipped="no response fixture for this task",
                        )
                    )
                    continue

                perturbed_text = op.apply(resp.text, ctx)
                if perturbed_text is None:
                    tr.operators.append(
                        OperatorResult(
                            operator=op.name,
                            kind=op.kind,
                            question=op.question,
                            baseline=base.score,
                            perturbed=None,
                            skipped="operator not applicable to this response",
                        )
                    )
                    continue

                got = grader.grade(perturbed_text, task.payload)
                checks = {
                    name: (base.checks.get(name, 0.0), got.checks.get(name, 0.0))
                    for name in set(base.checks) | set(got.checks)
                }
                tr.operators.append(
                    OperatorResult(
                        operator=op.name,
                        kind=op.kind,
                        question=op.question,
                        baseline=base.score,
                        perturbed=got.score,
                        checks=checks,
                    )
                )

            result.tasks.append(tr)

    _ = by_id  # tasks drive the loop; kept for symmetry with load_bank
    return result


def load_bank(path: str) -> Tuple[List[Task], List[Response]]:
    """Read a bank directory or a single JSON file.

    A bank file is ``{"tasks": [...], "responses": [...]}``. A bank directory is
    any number of such files; ``tasks`` and ``responses`` accumulate across them.
    """
    files: List[str] = []
    if os.path.isdir(path):
        for entry in sorted(os.listdir(path)):
            if entry.endswith(".json"):
                files.append(os.path.join(path, entry))
    else:
        files.append(path)

    tasks: List[Task] = []
    responses: List[Response] = []
    for file_path in files:
        with open(file_path, "r", encoding="utf-8") as fh:
            blob = json.load(fh)
        for raw in blob.get("tasks", []):
            tasks.append(
                Task(
                    task_id=raw["task_id"],
                    prompt=raw.get("prompt", ""),
                    labels=[tuple(pair) for pair in raw.get("labels", [])],
                    protect=list(raw.get("protect", [])),
                    payload=raw.get("payload", {}),
                )
            )
        for raw in blob.get("responses", []):
            responses.append(
                Response(
                    task_id=raw["task_id"],
                    text=raw.get("text", ""),
                    model=raw.get("model", "unknown"),
                )
            )
    return tasks, responses
