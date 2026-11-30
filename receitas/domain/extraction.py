"""Source-grounded ingredient selection: prompt, JSON schema and quote validation."""

import re


def source_lines(description):
    return {i: line.strip() for i, line in enumerate(description.splitlines(), 1) if line.strip()}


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


def validate_selection(raw, description):
    lines = source_lines(description)
    evidence = []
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
        q = q.strip()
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


def combine(a, b):
    if a['status'] != 'grounded' or b['status'] != 'grounded' or a['evidence'] != b['evidence']:
        a = dict(a)
        a['status'] = 'review'
        a['note'] += (
            ' | As duas leituras não chegaram à mesma lista. A segunda encontrou: ' + b['ingredients'][:1000]
        )
    return a
