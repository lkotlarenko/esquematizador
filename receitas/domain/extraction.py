"""Source-grounded ingredient selection: prompt, JSON schema and quote validation."""

from __future__ import annotations

import re
from typing import Any

from receitas.domain.parts import is_part, plain_heading
from receitas.domain.sanitize import clean_line


def clean_text(text: str) -> str:
    """The same text without invisible characters and with ordinary single spaces.

    Real descriptions are full of characters people can't see (word joiners, zero-width spaces,
    soft hyphens, unusual spaces) that models don't copy reliably. Lines and quotes are both
    cleaned this way, so a quote is compared with its line on equal terms.
    """
    return clean_line(text)


def source_lines(description: str) -> dict[Any, Any]:
    """Numbered, cleaned lines: what the models read and what their quotes are checked against."""
    lines = (clean_text(line) for line in description.splitlines())
    return {i: line for i, line in enumerate(lines, 1) if line}


_URL = re.compile(r'(?:https?://|www\.)\S+?(?=[).,;]*(?:\s|$))', re.I)
_HASHTAGS = re.compile(r'(?:#[^\s#]+\s*)+')
# What is left of a line without its link when it only says where the link goes ("Instagram:").
# Anything else may be an ingredient with a shop link ("2 xícaras de farinha https://…"): it stays.
_LINK_LABEL = re.compile(
    r'(?:(?:meu|minha|nosso|nossa|siga|me|segue|no|na|o|a|e|canal|p[áa]gina|perfil|grupo|loja)\W+)*'
    r'(?:instagram|insta|facebook|face|tik\s*tok|twitter|x|youtube|pinterest|kwai|threads|telegram|'
    r'whats\s*app|site|blog|website|link|links|canal|p[áa]gina|perfil|grupo|loja|inscreva-se|'
    r'se inscreva|contato)?',
    re.I,
)


def model_lines(description: str) -> dict[Any, Any]:
    """The numbered lines the AI reads: :func:`source_lines` without what is never an ingredient.

    Real descriptions are about one third links and hashtags ("Instagram: https://…", shop links,
    "#bolo #receita"). Each line costs tokens from Groq's small per-minute allowance, so lines
    that are only a link (with at most a short label) or only hashtags are left out, and a long
    link inside any other line becomes "(link)". Numbers stay those of the full description, and quotes
    are still checked against the full lines.
    """
    lines = {}
    for n, line in source_lines(description).items():
        if _HASHTAGS.fullmatch(line):
            continue
        if _URL.search(line):
            label = _URL.sub('', line)
            if _LINK_LABEL.fullmatch(re.sub(r'^[\W_]+|[\W_]+$', '', label)):
                continue
            line = _URL.sub('(link)', line)
        lines[n] = line
    return lines


SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'properties': {
        'status': {'type': 'string', 'enum': ['encontrada', 'revisar', 'ausente']},
        'items': {
            'type': 'array',
            'items': {
                'type': 'object',
                'additionalProperties': False,
                'properties': {'line': {'type': 'integer'}, 'quote': {'type': 'string'}},
                'required': ['line', 'quote'],
            },
        },
        'reason': {'type': 'string'},
    },
    'required': ['status', 'items', 'reason'],
}


def with_part_headings(items: list[str], evidence: list[dict[str, Any]], lines: dict[Any, Any]) -> list[str]:
    """Put each part's heading ("Massa:", "Frango:") back above its first ingredient, in source order.

    The readings cite only ingredients; a recipe in parts would otherwise come out as one flat list.
    A heading the reading already cited is not repeated.
    """
    used = {x['line'] for x in evidence}
    headings = sorted(n for n, text in lines.items() if is_part(text) and n not in used)
    if not headings:
        return items
    out: list[str] = []
    current = None
    for text, item in zip(items, evidence, strict=True):
        above = [n for n in headings if n < item['line']]
        part = above[-1] if above else None
        if part is not None and part != current:
            out.append(plain_heading(lines[part]))
        current = part if part is not None else current
        out.append(text)
    return out


def validate_selection(raw: dict[str, Any], description: str) -> dict[str, Any]:
    """Check the model's answer against the description: every item must quote a real line.

    Returns the list with its evidence and a status (grounded, review or error).
    """
    lines = source_lines(description)
    evidence: list[dict[str, Any]] = []
    seen = set()
    errors = []
    if (
        not isinstance(raw, dict)
        or raw.get('status') not in ('encontrada', 'revisar', 'ausente')
        or not isinstance(raw.get('items'), list)
    ):
        raise ValueError('Resposta fora do formato esperado.')
    for item in raw['items']:
        if not isinstance(item, dict):
            errors.append('Item inválido.')
            continue
        n = item.get('line')
        q = item.get('quote')
        if type(n) is not int or not isinstance(q, str) or not q.strip() or n not in lines:
            errors.append('Um item não apontou para nenhuma linha da descrição.')
            continue
        q = clean_text(q)
        line = lines[n]
        pos = line.find(q)
        if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]', q):
            errors.append(f'A linha {n} tem caracteres estranhos. Confira no vídeo.')
            continue
        if (
            pos < 0
            or (pos > 0 and line[pos - 1].isalnum() and q[0].isalnum())
            or (pos + len(q) < len(line) and line[pos + len(q)].isalnum() and q[-1].isalnum())
        ):
            errors.append(f'Um item não aparece igualzinho na linha {n} da descrição.')
            continue
        if (n, pos, q) in seen:
            continue
        if any(
            x['line'] == n and pos < x['pos'] + len(x['quote']) and x['pos'] < pos + len(q) for x in evidence
        ):
            errors.append(f'A linha {n} foi usada duas vezes.')
            continue
        seen.add((n, pos, q))
        evidence.append({'line': n, 'quote': q, 'pos': pos})
    evidence.sort(key=lambda x: (x['line'], x['pos']))
    clean = [re.sub(r'^\s*[-•▪◦*]+\s+', '', x['quote']).strip() for x in evidence]
    clean = with_part_headings(clean, evidence, lines)
    # Partial-line selections are never treated as fully verified automatically.
    partial = any(x['quote'] != lines[x['line']] for x in evidence)
    status = (
        'grounded' if raw['status'] == 'encontrada' and evidence and not errors and not partial else 'review'
    )
    note = '; '.join(
        errors
        + (['Alguns itens ficaram pela metade: confira as quantidades.'] if partial else [])
        + ([str(raw.get('reason', ''))[:500]] if raw.get('reason') else [])
    )
    if not evidence:
        note = 'Não achei uma lista de ingredientes na descrição. ' + note
    return {
        'ingredients': '\n'.join(clean),
        'evidence': evidence,
        'status': status,
        'note': note,
        'issues': (['partial'] if partial or errors else []) + (['no_list'] if not evidence else []),
    }


def combine(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Merge two readings of the same description; any disagreement asks for a review."""
    if a['status'] != 'grounded' or b['status'] != 'grounded' or a['evidence'] != b['evidence']:
        a = dict(a)
        a['status'] = 'review'
        a['note'] += (
            ' | As duas leituras não chegaram à mesma lista. A segunda encontrou: ' + b['ingredients'][:1000]
        )
    return a
