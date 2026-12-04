"""Source-bound audit and deterministic postprocessing, no free-form ingredient generation."""

from __future__ import annotations

import random
import re
from random import Random
from typing import Any

from receitas.domain.arrange import mix_lines
from receitas.domain.extraction import clean_text, source_lines, validate_selection
from receitas.domain.parts import is_heading, is_part


def flagged(result: dict[str, Any], note: str) -> dict[str, Any]:
    """The result marked for a look by the person, with ``note`` added to its explanation."""
    return dict(result, status='review', note=' | '.join(filter(None, [result.get('note', ''), note])))


def reconcile(primary: dict[str, Any], raw: dict[str, Any], description: str) -> dict[str, Any]:
    """Apply a complete source selection; reject the whole audit if any item is unsupported."""
    candidate = validate_selection(raw, description)
    if raw['status'] == 'ausente' and raw['items']:
        return flagged(
            primary,
            'A segunda leitura se contradisse, então mantive a primeira lista.',
        )
    # Validate each submitted item individually so duplicates and overlap cannot hide invalid entries.
    for item in raw['items']:
        if not validate_selection({'status': 'encontrada', 'items': [item]}, description)['evidence']:
            return flagged(
                primary,
                'A segunda leitura sugeriu algo que não está na descrição, então mantive a primeira lista.',
            )
    unique = {(x['line'], clean_text(x['quote'])) for x in raw['items']}
    if len(unique) != len(candidate['evidence']):
        return flagged(primary, 'A segunda leitura repetiu trechos, então mantive a primeira lista.')
    if not candidate['evidence']:
        return flagged(primary, 'A segunda leitura não confirmou os ingredientes. Confira a lista no vídeo.')
    # A shorter quotation of an already complete source line can remove quantity or qualifiers.
    lines = source_lines(description)
    full = {x['line'] for x in primary['evidence'] if x['quote'] == lines.get(x['line'])}
    if any(x['line'] in full and x['quote'] != lines[x['line']] for x in candidate['evidence']):
        return flagged(
            primary, 'A segunda leitura cortou um pedaço de um ingrediente, então mantive a primeira lista.'
        )
    if candidate['evidence'] != primary['evidence']:
        return flagged(
            dict(candidate, issues=candidate.get('issues', []) + ['audit_corrected']),
            'A segunda leitura ajustou a lista. Confira o que entrou e o que saiu.',
        )
    if primary['status'] != 'grounded' or candidate['status'] != 'grounded':
        return flagged(candidate, 'Uma das leituras ficou em dúvida. Compare com a descrição.')
    return candidate


# Part headings (Massa:, Frango:…) keep their ingredients together: see domain/parts.py.
_SECTION = re.compile(r'(?!)')  # kept for older imports; the rule now lives in domain.parts


def lowercase_result(result: dict[str, Any]) -> dict[str, Any]:
    """Lowercase the display text only; evidence and editorial warnings remain verbatim."""
    return dict(result, ingredients=result['ingredients'].lower())


def shuffle_result(
    result: dict[str, Any], rng: Random | None = None, description: str | None = None
) -> dict[str, Any]:
    """Shuffle complete lines inside each part of the recipe; part headings stay where they are.

    The list carries its part headings ("Massa:", "Frango:"), put back by ``validate_selection``:
    each part is shuffled on its own and never mixed with another. A list without headings whose
    description has parts can't be separated safely, so it keeps its order.
    """
    lines = result['ingredients'].splitlines()
    headed = any(is_part(line) for line in lines)
    parts_in_source = any(is_part(text) for text in source_lines(description or '').values())
    if len(lines) < 2:
        if parts_in_source:
            return flagged(result, 'A receita tem partes separadas (massa, recheio…). Confira no vídeo.')
        return result
    rng = rng or random.SystemRandom()
    groups: list[int] = [0] * len(lines)
    if parts_in_source and not headed:
        # A list from before 3.16 (no headings in it): the evidence says which part each line is from.
        evidence = result.get('evidence', [])
        headers = [n for n, text in source_lines(description or '').items() if is_part(text)]
        if len(evidence) != len(lines):
            return flagged(
                result,
                'Não deu para separar as partes da receita com segurança, então mantive a ordem original.',
            )
        groups = [sum(h <= e['line'] for h in headers) for e in evidence]
    output: list[str] = []
    part: list[str] = []
    group = groups[0]
    for i, line in enumerate(lines):
        anchor = not line.strip() or is_heading(line)
        if anchor or groups[i] != group:
            output.extend(mix_lines(part, rng))
            part = []
            group = groups[i]
        if anchor:
            output.append(line)
        else:
            part.append(line)
    output.extend(mix_lines(part, rng))
    final = dict(result, ingredients='\n'.join(output))
    if headed or parts_in_source:
        final = flagged(
            final,
            'A receita tem partes separadas (massa, recheio…). Misturei a ordem só dentro de cada parte. Confira no vídeo.',
        )
    return final


def finish_list(result: dict[str, Any], settings: dict[str, Any], source: str = '') -> dict[str, Any]:
    """Last step for every recipe, after both readings and any fallback: mix the order locally.

    The models only cite lines in their original order; mixing is the program's job, done once.
    """
    if not settings.get('shuffle_ingredients', True) or not result.get('ingredients', '').strip():
        return result
    return shuffle_result(result, description=source)
