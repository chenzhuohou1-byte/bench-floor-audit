"""Guards for the audit machinery itself.

These are the invariants that make a floor number trustworthy. If a perturbation
changes anything other than values, a score drop no longer proves the grader was
reading the values -- so the format-preservation tests below are not cosmetic.

Run with: python3 -m pytest tests/ -q   (or python3 tests/test_operators.py)
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bfa.audit import Response, Task, load_bank, run_audit
from bfa.grader import GradeResult, load_grader
from bfa.numbers import find_numbers, format_like, rewrite_numbers
from bfa.operators import build_operators
from bfa.operators.base import Context

HERE = os.path.dirname(os.path.abspath(__file__))
BANK = os.path.join(os.path.dirname(HERE), "examples", "bank.json")
LEAKY = os.path.join(os.path.dirname(HERE), "examples", "leaky.py") + ":grade"
TIGHT = os.path.join(os.path.dirname(HERE), "examples", "tightened.py") + ":grade"


def test_format_like_preserves_shape():
    assert format_like(2.0, "1.00") == "2.00"
    assert format_like(-0.5, "0.250") == "-0.500"
    assert format_like(1.0, "+3.0") == "+1.0"
    assert format_like(2.5e-26, "3.82e-26") == "2.50e-26"
    assert format_like(1.0e-5, "1.00e-05") == "1.00e-05"  # zero padding survives
    assert format_like(7.0, "5") == "7"


def test_find_numbers_skips_identifiers_and_protected():
    text = "x2 = 3.0 and v1_2 stays, but 4.5 counts"
    got = [t.text for t in find_numbers(text)]
    assert got == ["3.0", "4.5"]

    text = "given c = 3.00e8, answer 1.50"
    got = [t.text for t in find_numbers(text, protect=["c = 3.00e8"])]
    assert got == ["1.50"]


def test_unit_exponents_are_not_treated_as_values():
    # s^-1 and m^{2} are dimensions, not magnitudes.
    assert [t.text for t in find_numbers("gamma = 1.00 s^-1")] == ["1.00"]
    assert [t.text for t in find_numbers("area = 3.5 m^{2}")] == ["3.5"]
    # A numeric base keeps its exponent in scope: there it is part of the value.
    assert [t.text for t in find_numbers("k = 2.0 x 10^-3")] == ["2.0", "10", "-3"]


def test_perturb_changes_only_digits():
    src = "Answer: gamma = 1.00 s^-1, underdamped\n"
    (op,) = build_operators(["perturb"], factor=7.3)
    out = op.apply(src, Context())
    assert out is not None
    assert out == "Answer: gamma = 7.30 s^-1, underdamped\n"
    # Everything that is not a digit is byte-identical.
    strip = lambda s: "".join(c for c in s if not c.isdigit())
    assert strip(out) == strip(src)


def test_signflip_negates_and_keeps_magnitude():
    (op,) = build_operators(["signflip"])
    out = op.apply("V = -0.250 V\n", Context())
    assert out == "V = 0.250 V\n"


def test_label_swap_is_simultaneous_and_whole_word():
    (op,) = build_operators(["label"])
    ctx = Context(labels=[("stable", "unstable")])
    assert op.apply("the equilibrium is stable\n", ctx) == "the equilibrium is unstable\n"
    assert op.apply("the equilibrium is unstable\n", ctx) == "the equilibrium is stable\n"
    # A simultaneous swap must not round-trip a mixed document back to itself.
    both = op.apply("stable then unstable\n", ctx)
    assert both == "unstable then stable\n"
    # Case is carried over.
    assert op.apply("Stable.\n", ctx) == "Unstable.\n"


def test_label_swap_not_applicable_without_labels():
    (op,) = build_operators(["label"])
    assert op.apply("anything at all", Context()) is None


def test_restate_needs_no_response():
    (op,) = build_operators(["restate"])
    assert op.needs_response is False
    out = op.apply("", Context(prompt="Report the decay rate."))
    assert out is not None
    assert "Report the decay rate." in out
    assert "cannot produce" in out


def test_grade_result_coercion():
    assert GradeResult.coerce(0.5).score == 0.5
    got = GradeResult.coerce({"a": 1.0, "b": 0.0})
    assert got.score == 0.5 and got.checks == {"a": 1.0, "b": 0.0}
    got = GradeResult.coerce({"score": 0.9, "checks": {"a": 1.0}})
    assert got.score == 0.9


def test_tightening_drives_the_floor_to_zero():
    """The headline claim of the README, asserted so it cannot silently rot."""
    tasks, responses = load_bank(BANK)
    ops = build_operators()

    leaky = run_audit(load_grader(LEAKY), tasks, responses, ops)
    tight = run_audit(load_grader(TIGHT), tasks, responses, ops)

    leaky_mixed = sum(leaky.mixed_floor().values()) / len(leaky.mixed_floor())
    tight_mixed = sum(tight.mixed_floor().values()) / len(tight.mixed_floor())

    assert leaky_mixed > 0.5, f"the leaky example stopped leaking: {leaky_mixed}"
    assert tight_mixed == 0.0, f"the tightened example leaks: {tight_mixed}"

    # Tightening must not have been achieved by simply failing everyone.
    leaky_base = sum(t.baseline for t in leaky.tasks) / len(leaky.tasks)
    tight_base = sum(t.baseline for t in tight.tasks) / len(tight.tasks)
    assert tight_base >= leaky_base, (
        f"real scores fell from {leaky_base} to {tight_base}: the floor went "
        "down because correct answers stopped scoring, not because free points "
        "were removed"
    )


def test_restate_is_the_zero_cost_gate():
    """Every task must score 0 on restate, including ones with no fixture."""
    tasks, responses = load_bank(BANK)
    result = run_audit(load_grader(TIGHT), tasks, responses, build_operators(["restate"]))
    assert len(result.tasks) == len(tasks)
    for task in result.tasks:
        (op,) = task.operators
        assert op.perturbed == 0.0, f"{task.task_id} scores {op.perturbed} on restate"


def test_tasks_without_fixtures_are_still_audited():
    tasks, responses = load_bank(BANK)
    ids = {r.task_id for r in responses}
    orphans = [t.task_id for t in tasks if t.task_id not in ids]
    assert orphans, "the example bank should keep one fixture-less task"

    result = run_audit(load_grader(TIGHT), tasks, responses, build_operators())
    for task in result.tasks:
        if task.task_id not in orphans:
            continue
        by_name = {op.operator: op for op in task.operators}
        assert by_name["restate"].perturbed == 0.0
        assert by_name["perturb"].perturbed is None
        assert "no response fixture" in by_name["perturb"].skipped


def test_mixed_floor_is_the_worst_case_per_task():
    tasks, responses = load_bank(BANK)
    result = run_audit(load_grader(LEAKY), tasks, responses, build_operators())
    for task in result.tasks:
        floors = [
            op.perturbed
            for op in task.operators
            if op.kind == "floor" and op.perturbed is not None
        ]
        assert result.mixed_floor()[task.task_id] == max(floors)


def test_diagnostics_are_excluded_from_the_floor():
    tasks, responses = load_bank(BANK)
    result = run_audit(load_grader(LEAKY), tasks, responses, build_operators())
    assert set(result.floor_by_operator()) == {"perturb", "restate"}


def test_cli_gate_exit_codes():
    from bfa.cli import main

    common = ["--bank", BANK, "--gate", "--out", os.devnull]
    assert main(["--grader", TIGHT] + common) == 0
    assert main(["--grader", LEAKY] + common) == 1
    assert main(["--grader", "examples/nope.py:grade", "--bank", BANK]) == 2
    assert main(["--grader", TIGHT, "--bank", BANK, "--operators", "bogus"]) == 2


def _run_all():
    failures = 0
    for name, fn in sorted(globals().items()):
        if not name.startswith("test_") or not callable(fn):
            continue
        try:
            fn()
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {name}: {exc}")
        except Exception as exc:  # noqa: BLE001 -- a broken test is a failure too
            failures += 1
            print(f"ERROR {name}: {type(exc).__name__}: {exc}")
        else:
            print(f"ok   {name}")
    print(f"\n{'FAILED' if failures else 'PASSED'} ({failures} failing)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(_run_all())
