"""Mix the order of ingredient lines so the list really looks mixed (done by the program, not the AI)."""

from __future__ import annotations

import random
from random import Random


def unmixed_score(original: list[str], mixed: list[str]) -> int:
    """How much ``mixed`` still looks like ``original`` (0 = looks fully mixed).

    Lines are compared by their text, so two identical lines ("1 pitada de sal" twice)
    count as the same line wherever they are.
    """
    pairs = {(a, b) for a, b in zip(original, original[1:], strict=False) if a != b}
    score = 3 * sum(a == b for a, b in zip(original, mixed, strict=True))
    for a, b in zip(mixed, mixed[1:], strict=False):
        if (a, b) in pairs:
            score += 2  # original neighbours still together, same order
        elif (b, a) in pairs:
            score += 1  # together, just reversed
    if mixed and mixed[0] == original[0]:
        score += 2
    if mixed and mixed[-1] == original[-1]:
        score += 2
    return score


def mix_lines(lines: list[str], rng: Random | None = None, tries: int = 300) -> list[str]:
    """A shuffle of ``lines`` that looks shuffled. Never adds, drops or changes a line.

    It draws random orders and keeps the first one with nothing left in place and no original
    neighbours together; if none turns up (very short lists), the least unmixed one. Results
    still vary from one run to the next.
    """
    lines = list(lines)
    if len(set(lines)) < 2:
        return lines
    if len(lines) == 2:
        return [lines[1], lines[0]]
    rng = rng or random.SystemRandom()
    best: list[str] | None = None
    best_score = 0
    for _ in range(tries):
        order = lines[:]
        rng.shuffle(order)
        score = unmixed_score(lines, order)
        if best is None or score < best_score:
            best, best_score = order, score
        if score == 0:
            break  # the first fully mixed order found is as random as any other
    assert best is not None and sorted(best) == sorted(lines)
    return best
