"""Number tokenizing and format-preserving rewriting.

The whole point of a floor probe is that *only* the values change. Anything the
grader could look at other than the value -- wording, units, LaTeX, spacing,
digit count, notation -- has to survive byte-identical, otherwise a drop in
score no longer proves the grader was reading the value.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, Tuple

NUMBER_RE = re.compile(
    r"""
    (?<![A-Za-z0-9_.])          # not glued to an identifier or another number
    [+-]?
    (?: \d+\.\d* | \.\d+ | \d+ )
    (?: [eE][+-]?\d+ )?
    (?![A-Za-z0-9_.])
    """,
    re.VERBOSE,
)


@dataclass(frozen=True)
class NumberToken:
    """One numeric literal found in a response."""

    start: int
    end: int
    text: str

    @property
    def value(self) -> float:
        return float(self.text)


def _protected_spans(text: str, protect: Sequence[str]) -> List[Tuple[int, int]]:
    spans: List[Tuple[int, int]] = []
    for needle in protect:
        if not needle:
            continue
        pos = text.find(needle)
        while pos != -1:
            spans.append((pos, pos + len(needle)))
            pos = text.find(needle, pos + 1)
    return spans


def _in_unit_exponent(text: str, start: int) -> bool:
    """True if this literal is the exponent of a *unit*, e.g. ``s^-1``, ``m^{2}``.

    ``s^-1`` and ``m^2`` carry dimension, not magnitude: rewriting them changes
    what the response claims its units are, and a grader that then drops points
    did so because the units broke, not because the value was wrong. Numeric
    exponents such as ``10^{-3}`` are left in scope -- there the exponent really
    is part of the value -- so the test is whether the base is a letter.
    """
    i = start
    if i > 0 and text[i - 1] == "{":
        i -= 1
    if i == 0 or text[i - 1] != "^":
        return False
    i -= 1  # step over the caret
    while i > 0 and text[i - 1] == " ":
        i -= 1
    return i > 0 and text[i - 1].isalpha()


def find_numbers(text: str, protect: Sequence[str] = ()) -> List[NumberToken]:
    """All numeric literals in ``text``, skipping any inside ``protect`` strings.

    ``protect`` exists for values that are part of the question rather than part
    of the answer -- given constants, equation numbers, a version string. Moving
    those would change what the response *claims*, not just whether it is right.
    Unit exponents are skipped automatically; see ``_in_unit_exponent``.
    """
    blocked = _protected_spans(text, protect)
    out: List[NumberToken] = []
    for m in NUMBER_RE.finditer(text):
        s, e = m.start(), m.end()
        if any(s < be and bs < e for bs, be in blocked):
            continue
        if _in_unit_exponent(text, s):
            continue
        out.append(NumberToken(s, e, m.group(0)))
    return out


def _decimals(mantissa: str) -> int:
    return len(mantissa.split(".", 1)[1]) if "." in mantissa else 0


def format_like(value: float, token: str) -> str:
    """Render ``value`` in the same shape as the literal ``token``.

    Same notation, same digits after the point, same explicit leading ``+``.
    """
    explicit_plus = token.startswith("+")
    body = token[1:] if token[0] in "+-" else token

    sci = re.match(r"(?P<mantissa>[^eE]+)(?P<marker>[eE])(?P<exponent>[+-]?\d+)$", body)
    if sci:
        digits = _decimals(sci.group("mantissa"))
        new_mant, new_exp = f"{value:.{digits}e}".split("e")
        old_exp = sci.group("exponent")
        width = len(old_exp.lstrip("+-"))  # preserve zero padding, e.g. e-05
        exp_int = int(new_exp)
        sign = "-" if exp_int < 0 else ("+" if old_exp.startswith("+") else "")
        out = f"{new_mant}{sci.group('marker')}{sign}{abs(exp_int):0{width}d}"
    else:
        out = f"{value:.{_decimals(body)}f}"

    if explicit_plus and not out.startswith("-"):
        out = "+" + out
    return out


def rewrite_numbers(
    text: str,
    mapper: Callable[[NumberToken], Optional[str]],
    protect: Sequence[str] = (),
) -> Tuple[str, int]:
    """Replace every numeric literal with ``mapper``'s output.

    ``mapper`` returning ``None`` leaves that literal alone. Returns the new
    text and how many literals actually changed.
    """
    tokens = find_numbers(text, protect)
    pieces: List[str] = []
    cursor = 0
    changed = 0
    for tok in tokens:
        replacement = mapper(tok)
        if replacement is None or replacement == tok.text:
            continue
        pieces.append(text[cursor : tok.start])
        pieces.append(replacement)
        cursor = tok.end
        changed += 1
    pieces.append(text[cursor:])
    return "".join(pieces), changed
