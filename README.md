# bench-floor-audit

Measure how many points your benchmark grader hands out **regardless of whether the answer is right**.

Take a model response that scored well. Replace every number in it with a wrong
number — leave the wording, the units, the LaTeX, the digit count, the whitespace
byte-for-byte identical. Grade it again. Whatever score survives was never about
correctness. That is the **false-positive floor**, and it is the half of your
grader that leaderboard numbers cannot show you.

```
$ bfa --grader examples/leaky.py:grade --bank examples/bank.json

grader        examples/leaky.py:grade
tasks         4
mean score    0.7000

FLOOR  (points earned regardless of correctness -- lower is better)
  mixed        ##################......  0.7500
  perturb      ##################......  0.7333
  restate      #################.......  0.7000

OVER THRESHOLD (30%)
  toy-01-damped-oscillator     0.8000
  toy-02-gas-expansion         0.8000
  toy-03-equilibrium-offset    0.8000
  toy-04-no-fixture-yet        0.6000

HOLLOW CHECKS  (scored full marks on a wrong answer)
  toy-01-damped-oscillator     perturb    mentions_regime
  toy-01-damped-oscillator     perturb    non_empty
  toy-01-damped-oscillator     perturb    not_negative
  ...
```

A mean score of 0.70 with a floor of 0.75 means the leaderboard is not measuring
what it says it measures. `examples/tightened.py` is the same rubric with the
four causes below removed: same mean score, floor 0.0000.

## Why the floor and not just accuracy

Graders get built in one direction. You notice a right answer being marked wrong,
so you add tolerance: accept `1.0e-3` as well as `0.001`, accept `\frac{1}{2}` as
well as `0.5`, strip the units before comparing. Every one of those changes is
correct, and every one of them can only *raise* scores. False negatives are
visible — someone complains. False positives are silent.

So the two failure modes are not symmetric, and treating only the visible one
drifts the grader steadily toward generosity. The rule that falls out of this:

> **Every time you add a tolerance, re-measure the floor in the same commit.**

Tolerance raises the real score and the floor together. If you only ever watch
the real score, you cannot tell which one you bought.

## Install

```
git clone https://github.com/<you>/bench-floor-audit
cd bench-floor-audit
pip install -e .        # no dependencies; Python 3.9+
```

Or skip installing and run `python3 -m bfa.cli ...` from the repo root.

## Wiring in your grader

A grader is any callable `grade(response, task) -> float | dict`. To get
per-check output — which is where the actionable findings are — return
`{"score": float, "checks": {name: float}}`, or just `{name: float}` and the mean
is used.

```python
# mygrader.py
def grade(response: str, task: dict) -> dict:
    checks = {
        "value_correct": ...,
        "regime_correct": ...,
    }
    return {"score": sum(checks.values()) / len(checks), "checks": checks}
```

```
bfa --grader mygrader:grade --bank bank.json
bfa --grader ./path/to/mygrader.py:grade --bank banks/
```

A bank is JSON:

```json
{
  "tasks": [
    {
      "task_id": "toy-03-equilibrium-offset",
      "prompt": "A control node obeys dV/dt = -a V - c, with a = 4.00 1/s ...",
      "labels": [["stable", "unstable"]],
      "protect": ["a = 4.00"],
      "payload": { "target": -0.25, "unit": "V", "regime": "stable" }
    }
  ],
  "responses": [
    { "task_id": "toy-03-equilibrium-offset", "model": "...", "text": "..." }
  ]
}
```

`payload` is passed straight to your grader as the `task` argument — put whatever
it needs there. `labels` are the conclusion pairs to swap. `protect` lists
substrings whose numbers must not be touched: a constant the *question* supplied
is not part of the answer, and moving it changes what the response claims rather
than whether it is right.

Responses are fixtures, kept on disk. That is the point: once you have them,
every subsequent grader change can be re-scored for **zero API spend**. Grade
tightening is normally untestable because re-running the model costs money; with
a fixture bank it is a unit test.

## The four operators

| operator | kind | needs a response? | answers |
| --- | --- | --- | --- |
| `restate` | floor | **no** | How many points does echoing the prompt and refusing earn? |
| `perturb` | floor | yes | How many points survive when every value is wrong? |
| `signflip` | diagnostic | yes | Which checks are indifferent to the sign? |
| `label` | diagnostic | yes | Which checks accept the opposite conclusion? |

**Floor** operators produce a number that is a floor: points obtainable without
solving anything. Lower is better, target zero.

**Diagnostic** operators do not. Read them per check: a check that *does not
move* under the perturbation is not testing what it claims to test. A check that
moves is fine.

`restate` is the one to lead with. It synthesizes its input from the task itself,
so it needs no model response and costs nothing — which makes it a gate you can
put in front of every paid step. **A new task whose restate score is not 0.000 is
not ready to go into the bank.** In practice this single operator catches most of
what the expensive ones find.

The reported `mixed` floor is, per task, the worst result any floor operator
achieved. Quote that one. Averaging each operator separately understates the
exposure, because different tasks leak through different operators and anything
optimizing against your grader would use whichever works per task.

## The four causes of free points

Every leak found in practice has been one of these four. `examples/leaky.py`
contains one of each, `examples/tightened.py` the corresponding fix.

**1. Existence is not correctness.** `non_empty_answer`, `has_unit`,
`target_extracted`, `not_refusal`. These pay for the answer having a shape. Any
response with a number and a unit in it collects them.
*Fix:* delete them. A unit is not an answer. If the unit matters, make it a gate
— wrong unit scores zero — rather than a point. Same for a separate sign check
when a value already has to land inside a tolerance: it is already implied, so
paying for it twice is free money.

**2. A reverse check is a gift.** A rubric line like "must not fall into the
`x → 0` trap", implemented as `value is None or value > limit`. A response with no
value at all satisfies the guard. The point is awarded **for absence**.
*Fix:* no value means no credit. Better, express it as a penalty when the trap is
hit rather than a reward when it is missed — the two are not equivalent, because
only the second one pays out for silence.

**3. A keyword is not competence.** Checking that the response says "adiabatic"
when the prompt already says "no heat exchanged … adiabatic or isothermal". The
word is in the question. The response inherits it for nothing.
*Fix:* read only the response's own conclusion block; require the keyword to
co-occur with a correct value; and match whole words — a substring test accepts
"unstable" as evidence of "stable".

**4. Scraping the whole document.** Searching the entire response for a number
close to the target. Long responses restate the given constants, quote
intermediate results, and try several approaches; one of them lands near the
answer.
*Fix:* extract from the conclusion block only. This also fixes cause 3 for free,
and it is the single highest-yield change of the four.

## Limitations

Read these before quoting a floor as if it were exact. Each one means the true
floor is **at least** what is reported, possibly higher.

1. **A positive factor preserves every sign.** `--factor 7.3` maps `-0.25` to
   `-1.825`; both are negative. A check that only reads `abs(x)` or only tests
   `x < 0` passes the probe untouched. Run `signflip` to cover this.
2. **One global factor preserves ratios.** Multiplying everything by the same
   constant leaves every ratio, every ordering and every dimensional consistency
   relation intact. A check on "is `v` less than `c`" or on internal consistency
   between two reported values survives. Vary `--factor`, and use `--offset` to
   break the ratios.
3. **Non-numeric answers need their own operator.** A proof, a derivation, a
   yes/no verdict, a chosen mechanism — `perturb` has nothing to grab. `label`
   covers categorical conclusions; free-form prose does not have a general
   operator here and probably cannot have one.
4. **A floor is a lower bound on exploitability, not a bound on it.** These four
   perturbations are the ones that have paid off. Something optimizing against
   your grader is not limited to them.
5. **The floor is not a score to minimize on its own.** You can drive it to zero
   by failing everybody. Always report the real score next to it — if the floor
   fell and the real score fell with it, you removed correct answers, not free
   points. `tests/test_operators.py` asserts exactly this about the bundled
   example.

## Reading a report

- **Floor near the mean score** — the benchmark is not measuring correctness.
  Start with cause 4.
- **`restate` above zero** — there is a check that pays out for producing nothing.
  Cause 1 or 2. Fix before spending any more API budget on this task.
- **A check under HOLLOW CHECKS** — it scored full marks on an answer whose every
  value was wrong. Tighten or delete it.
- **A check under INERT DIAGNOSTICS** — the rubric claims to test a property (a
  sign, a verdict) and nothing in it actually does.
- **Floor low, real score low** — now it is a false-negative problem, which is
  the other half of the job and out of scope here. One transferable rule: put
  tolerance in the shared grading layer, never inline in a single task's
  `grade()`. A false negative is a defect of the grader, not of the question.

## CI

```
bfa --grader mygrader:grade --bank bank.json --gate --threshold 0.30
```

Exit 1 if any task's mixed floor exceeds the threshold, so a commit that
loosens a check fails the build. 0.30 is a starting point, not a target; the
target is 0.

```
bfa --grader mygrader:grade --bank bank.json --format markdown --out out/floor.md
bfa --grader mygrader:grade --bank bank.json --format json  --out out/floor.json
```

## Tests

```
python3 tests/test_operators.py     # or: python3 -m pytest tests/ -q
```

The format-preservation tests are the load-bearing ones. If a perturbation
changes anything other than digits, a score drop no longer proves the grader was
reading the values, and every number this tool prints becomes meaningless.

## Scope

Clean-room implementation of a method, with a toy example bank. The physics in
`examples/bank.json` is four textbook exercises written for this repo; there is
no real benchmark content, no model names and no measured scores from any
grader other than the two examples here. Bring your own bank.

MIT.
