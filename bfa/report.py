"""Turn an AuditResult into something a human will actually read."""

from __future__ import annotations

from typing import List

from .audit import AuditResult

BAR_WIDTH = 24


def _bar(value: float) -> str:
    filled = int(round(max(0.0, min(1.0, value)) * BAR_WIDTH))
    return "#" * filled + "." * (BAR_WIDTH - filled)


def render_text(result: AuditResult, threshold: float = 0.30) -> str:
    """A terminal report. Floors first, diagnostics second, per-check last."""
    lines: List[str] = []
    data = result.to_dict()
    summary = data["summary"]

    lines.append(f"grader        {result.grader}")
    lines.append(f"tasks         {summary['tasks']}")
    lines.append(f"mean score    {summary['mean_baseline']:.4f}")
    lines.append("")

    lines.append("FLOOR  (points earned regardless of correctness -- lower is better)")
    mixed = result.mixed_floor()
    if mixed:
        mean_mixed = summary["mixed_floor_mean"]
        lines.append(f"  mixed        {_bar(mean_mixed)}  {mean_mixed:.4f}")
    for name, value in sorted(
        result.floor_by_operator().items(), key=lambda kv: -kv[1]
    ):
        lines.append(f"  {name:<12} {_bar(value)}  {value:.4f}")
    lines.append("")

    over = sorted(
        ((tid, f) for tid, f in mixed.items() if f > threshold),
        key=lambda kv: -kv[1],
    )
    if over:
        lines.append(f"OVER THRESHOLD ({threshold:.0%})")
        for tid, value in over:
            lines.append(f"  {tid:<28} {value:.4f}")
    else:
        lines.append(f"OVER THRESHOLD ({threshold:.0%})  none")
    lines.append("")

    hollow: List[str] = []
    for task in result.tasks:
        for op in task.operators:
            if op.kind != "floor" or op.perturbed is None:
                continue
            for check in op.surviving_checks:
                hollow.append(f"  {task.task_id:<28} {op.operator:<10} {check}")
    if hollow:
        lines.append("HOLLOW CHECKS  (scored full marks on a wrong answer)")
        lines.extend(sorted(set(hollow)))
    else:
        lines.append("HOLLOW CHECKS  none")
    lines.append("")

    inert: List[str] = []
    for task in result.tasks:
        for op in task.operators:
            if op.kind != "diagnostic" or op.perturbed is None:
                continue
            if op.perturbed >= op.baseline and op.baseline > 0:
                inert.append(f"  {task.task_id:<28} {op.operator:<10} {op.question}")
    if inert:
        lines.append("INERT DIAGNOSTICS  (perturbation left the score untouched)")
        lines.extend(sorted(set(inert)))
    else:
        lines.append("INERT DIAGNOSTICS  none")

    return "\n".join(lines) + "\n"


def render_markdown(result: AuditResult, threshold: float = 0.30) -> str:
    """A report to paste into a PR description."""
    data = result.to_dict()
    summary = data["summary"]
    mixed = result.mixed_floor()

    out: List[str] = ["# Floor audit", ""]
    out.append(f"- grader: `{result.grader}`")
    out.append(f"- tasks: {summary['tasks']}")
    out.append(f"- mean score: {summary['mean_baseline']:.4f}")
    out.append(f"- **mixed floor: {summary['mixed_floor_mean']:.4f}**")
    out.append("")

    out.append("## Floor by operator")
    out.append("")
    out.append("| operator | floor | question |")
    out.append("| --- | --- | --- |")
    per_op = result.floor_by_operator()
    questions = {
        op.operator: op.question for task in result.tasks for op in task.operators
    }
    for name, value in sorted(per_op.items(), key=lambda kv: -kv[1]):
        out.append(f"| `{name}` | {value:.4f} | {questions.get(name, '')} |")
    out.append("")

    out.append("## Per task")
    out.append("")
    out.append("| task | score | mixed floor | over threshold |")
    out.append("| --- | --- | --- | --- |")
    for task in result.tasks:
        floor = mixed.get(task.task_id)
        floor_cell = "n/a" if floor is None else f"{floor:.4f}"
        flag = "yes" if floor is not None and floor > threshold else ""
        out.append(
            f"| `{task.task_id}` | {task.baseline:.4f} | {floor_cell} | {flag} |"
        )
    out.append("")

    rows: List[str] = []
    for task in result.tasks:
        for op in task.operators:
            if op.kind != "floor" or op.perturbed is None:
                continue
            for check in op.surviving_checks:
                rows.append(f"| `{task.task_id}` | `{op.operator}` | `{check}` |")
    out.append("## Hollow checks")
    out.append("")
    out.append("Scored full marks on an answer whose values were all wrong.")
    out.append("")
    if rows:
        out.append("| task | operator | check |")
        out.append("| --- | --- | --- |")
        out.extend(sorted(set(rows)))
    else:
        out.append("None -- every check responded to every floor operator.")
    out.append("")

    inert: List[str] = []
    for task in result.tasks:
        for op in task.operators:
            if op.kind != "diagnostic" or op.perturbed is None:
                continue
            if op.perturbed >= op.baseline and op.baseline > 0:
                inert.append(f"| `{task.task_id}` | `{op.operator}` | {op.question} |")
    out.append("## Inert diagnostics")
    out.append("")
    out.append("The perturbation left the score untouched, so nothing in the")
    out.append("rubric is testing the property this operator attacks.")
    out.append("")
    if inert:
        out.append("| task | operator | question |")
        out.append("| --- | --- | --- |")
        out.extend(sorted(set(inert)))
    else:
        out.append("None -- every diagnostic moved the score on every task.")
    out.append("")

    return "\n".join(out)
