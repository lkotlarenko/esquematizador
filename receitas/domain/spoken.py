"""Ingredients from speech (video captions and our own transcription), without inventing anything.

Spoken quotes are messy ("aí você coloca duas xícaras de farinha, tá?"). The models may offer a
clean line ("2 xícaras de farinha"), but it is only accepted when every number and every word in
it was really said in the quoted piece. Otherwise the quote is shown, minus filler words.
"""

from __future__ import annotations

import re
from typing import Any

from receitas.domain.extraction import clean_text
from receitas.domain.text import plain

SOURCES = ('fala', 'legenda')


UNITS = {
    'xicara',
    'xicaras',
    'xic',
    'colher',
    'colheres',
    'sopa',
    'cha',
    'cafe',
    'sobremesa',
    'g',
    'gr',
    'grama',
    'gramas',
    'kg',
    'quilo',
    'quilos',
    'ml',
    'l',
    'litro',
    'litros',
    'pitada',
    'pitadas',
    'gosto',
    'copo',
    'copos',
    'lata',
    'latas',
    'pacote',
    'pacotes',
    'unidade',
    'unidades',
    'dente',
    'dentes',
    'fatia',
    'fatias',
    'maco',
    'macos',
    'ramo',
    'ramos',
    'cubo',
    'cubos',
    'caixinha',
    'caixinhas',
    'tablete',
}


CONNECTORS = {
    'de',
    'do',
    'da',
    'dos',
    'das',
    'e',
    'ou',
    'a',
    'o',
    'as',
    'os',
    'em',
    'com',
    'para',
    'meia',
    'meio',
}


NUMBER_WORDS = {
    'um': 1,
    'uma': 1,
    'dois': 2,
    'duas': 2,
    'tres': 3,
    'quatro': 4,
    'cinco': 5,
    'seis': 6,
    'sete': 7,
    'oito': 8,
    'nove': 9,
    'dez': 10,
    'onze': 11,
    'doze': 12,
    'treze': 13,
    'quatorze': 14,
    'catorze': 14,
    'quinze': 15,
    'dezesseis': 16,
    'dezessete': 17,
    'dezoito': 18,
    'dezenove': 19,
    'vinte': 20,
    'trinta': 30,
    'quarenta': 40,
    'cinquenta': 50,
    'cem': 100,
    'cento': 100,
    'duzentos': 200,
    'duzentas': 200,
    'trezentos': 300,
    'trezentas': 300,
    'quatrocentos': 400,
    'quinhentos': 500,
    'quinhentas': 500,
    'mil': 1000,
}


FRACTION_WORDS = {'meia': 0.5, 'meio': 0.5, 'quarto': 0.25, 'terco': 1 / 3}


FILLERS = re.compile(
    r'^(?:(?:e\s+)?(?:a[ií]|ent[aã]o|agora|depois|tamb[eé]m|olha|gente|pessoal|bom|beleza|ok|vamos|vou|'
    r'voc[eê]|vai|coloca(?:r)?|colocar|coloque|acrescenta(?:r)?|adiciona(?:r)?|joga(?:r)?|p[oõ]e|'
    r'bota(?:r)?|usar|usei|precisa(?:r)?|pegar?|pega|aqui|n[eé]|t[aá]|tipo|mais)\b[\s,]*)+',
    re.I,
)


_FRACTIONS = {'½': ' 1/2 ', '¼': ' 1/4 ', '¾': ' 3/4 ', '⅓': ' 1/3 ', '⁄': '/'}


def words(text: str) -> list[str]:
    """The words and numbers of a spoken line, without accents (fractions written out)."""
    for char, written in _FRACTIONS.items():
        text = text.replace(char, written)
    return re.findall(r'[a-z]+|\d+(?:[.,]\d+)?|/', plain(text))


def _singular(word: str) -> str:
    for suffix in ('oes', 'aes', 'es', 's'):
        if len(word) > 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def quantities(text: str) -> set[Any] | set[float] | set[int]:
    """The amounts in a piece of text, spoken or written: "duas e meia" → {2.5}, "1/2" → {0.5}."""
    found = set()
    tokens = words(text)
    i = 0
    while i < len(tokens):
        token = tokens[i]
        value = None
        if re.fullmatch(r'\d+(?:[.,]\d+)?', token):
            value = float(token.replace(',', '.'))
            if (
                i + 2 < len(tokens)
                and tokens[i + 1] == '/'
                and tokens[i + 2].isdigit()
                and float(tokens[i + 2])
            ):
                value = value / float(tokens[i + 2])
                i += 2
        elif token in NUMBER_WORDS:
            value = NUMBER_WORDS[token]
            # "duzentos e cinquenta", "duas e meia"
            while (
                i + 2 < len(tokens)
                and tokens[i + 1] == 'e'
                and tokens[i + 2] in NUMBER_WORDS | FRACTION_WORDS
            ):
                word = tokens[i + 2]
                extra = NUMBER_WORDS[word] if word in NUMBER_WORDS else FRACTION_WORDS[word]
                value += extra
                i += 2
        elif token in ('meia', 'meio') and not (i and tokens[i - 1] in NUMBER_WORDS):
            value = 0.5
        elif token == 'quarto' and i and tokens[i - 1] in ('um', 'uma'):
            found.discard(1.0)
            value = 0.25
        if value is not None and value >= 1 and i + 2 < len(tokens) and tokens[i + 1] == 'e':
            # "1 e 1/2", "2 e meia": a whole plus a fraction is one amount
            nxt = tokens[i + 2]
            if nxt in FRACTION_WORDS:
                value += FRACTION_WORDS[nxt]
                i += 2
            elif (
                nxt.isdigit()
                and i + 4 < len(tokens) + 1
                and tokens[i + 3 : i + 4] == ['/']
                and len(tokens) > i + 4
            ):
                value += float(nxt) / float(tokens[i + 4] or 1)
                i += 4
        if value is not None:
            found.add(round(value, 3))
            # "uma e meia" also counts as the whole and the half, so "1 e 1/2" written back passes
        i += 1
    return found


def clean_line_ok(texto: str, quote: str) -> bool:
    """True when the clean line only uses amounts and words that were said in the quote."""
    if not texto.strip():
        return False
    said = quantities(quote)
    written = quantities(texto)
    if not written <= said:
        return False
    spoken = {_singular(w) for w in words(quote)}
    for word in words(texto):
        if (
            word == '/'
            or re.fullmatch(r'\d+(?:[.,]\d+)?', word)
            or word in NUMBER_WORDS
            or word in FRACTION_WORDS
        ):
            continue
        if word in UNITS or word in CONNECTORS:
            continue
        if _singular(word) not in spoken:
            return False
    return True


def trim_fillers(quote: str) -> str:
    """The quote without spoken filler at the start ("aí você coloca …") or the end ("…, tá?")."""
    text = FILLERS.sub('', quote.strip())
    text = re.sub(r'[\s,]*(?:t[aá]|n[eé]|ok|beleza|certo)\s*[?!.]*$', '', text, flags=re.I)
    text = text.strip(' ,.;:!?')
    return text[:1].upper() + text[1:] if text else quote.strip()


# Words that suggest a line talks about an ingredient or an amount.
_CUES = re.compile(
    r'\d|½|¼|\b(?:' + '|'.join(sorted(NUMBER_WORDS | FRACTION_WORDS, key=len, reverse=True)) + r')\b|'
    r'\b(?:x[ií]cara|colher|grama|quilo|litro|ml|pitada|gosto|copo|lata|pacote|dente|fatia|ingrediente|'
    r'vai precisar|vamos precisar|usar|ovos?|farinha|a[cç][uú]car|sal|leite|manteiga|[oó]leo|azeite|'
    r'fermento|queijo|cebola|alho|tomate|frango|carne|arroz|feij[aã]o|chocolate|creme)\b',
    re.I,
)


def relevant_lines(lines: dict[int, Any], context: int = 2) -> set[int]:
    """Line numbers worth sending to the model: those with amounts or ingredient words, plus context."""
    keep = set()
    numbers = sorted(lines)
    for index, n in enumerate(numbers):
        if _CUES.search(lines[n]):
            keep.update(numbers[max(0, index - context) : index + context + 1])
    return keep


def estimate_tokens(text: str) -> int:
    """Rough token count for Portuguese (about 3.2 characters per token)."""
    return int(len(text) / 3.2) + 1


def budget_sources(sources: dict[str, Any], limit: int = 5500) -> tuple[dict[str, Any], bool, bool]:
    """Shrink {'fala': {n: text}, 'legenda': {n: text}} to fit ``limit`` tokens, keeping line numbers.

    1. everything, if it fits; 2. only relevant lines (amounts, ingredients, ± context);
    3. relevant spoken lines plus caption lines near them. Returns (sources, trimmed, fits).
    """

    def size(src: dict[str, dict[int, str]]) -> int:
        return sum(estimate_tokens(t) + 3 for lines in src.values() for t in lines.values())

    if size(sources) <= limit:
        return sources, False, True
    trimmed = {}
    for name, lines in sources.items():
        keep = relevant_lines(lines)  # once per source: a long video has thousands of lines
        trimmed[name] = {n: t for n, t in lines.items() if n in keep}
    if size(trimmed) <= limit:
        return trimmed, True, True
    if trimmed.get('fala') and trimmed.get('legenda'):
        trimmed['legenda'] = {n: t for n, t in trimmed['legenda'].items() if _CUES.search(t)}
    return trimmed, True, size(trimmed) <= limit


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
                'properties': {
                    'fonte': {'type': 'string', 'enum': list(SOURCES)},
                    'line': {'type': 'integer'},
                    'quote': {'type': 'string'},
                    'texto': {'type': 'string'},
                },
                'required': ['fonte', 'line', 'quote', 'texto'],
            },
        },
        'reason': {'type': 'string'},
    },
    'required': ['status', 'items', 'reason'],
}


def _literal(line: str, quote: str) -> int:
    pos = line.find(quote)
    if pos < 0:
        return -1
    if pos > 0 and line[pos - 1].isalnum() and quote[0].isalnum():
        return -1
    end = pos + len(quote)
    if end < len(line) and line[end].isalnum() and quote[-1].isalnum():
        return -1
    return pos


def validate_spoken(raw: dict[str, Any], sources: dict[str, Any]) -> dict[str, Any]:
    """Accept items whose quote is literally in the named source line; pick the clean or trimmed text."""
    if (
        not isinstance(raw, dict)
        or raw.get('status') not in ('encontrada', 'revisar', 'ausente')
        or not isinstance(raw.get('items'), list)
    ):
        raise ValueError('Resposta fora do formato esperado.')
    evidence, texts, errors, seen = [], [], [], set()
    for item in raw['items']:
        if not isinstance(item, dict):
            errors.append('Item inválido.')
            continue
        source, n, quote, texto = (
            item.get('fonte'),
            item.get('line'),
            item.get('quote'),
            item.get('texto', ''),
        )
        lines = (sources.get(source) or {}) if isinstance(source, str) else {}
        if type(n) is not int or n not in lines or not isinstance(quote, str) or not quote.strip():
            errors.append('Um item não apontou para nenhuma linha da fala ou da legenda.')
            continue
        quote = clean_text(quote)
        pos = _literal(lines[n], quote)
        if pos < 0:
            errors.append('Um item não aparece igualzinho no que foi falado.')
            continue
        key = (source, n, pos)
        if key in seen:
            continue
        seen.add(key)
        text = (
            texto.strip() if isinstance(texto, str) and clean_line_ok(texto, quote) else trim_fillers(quote)
        )
        evidence.append({'source': source, 'line': n, 'quote': quote, 'pos': pos})
        texts.append(text)
    note = '; '.join(errors + ([str(raw.get('reason', ''))[:500]] if raw.get('reason') else []))
    if not evidence:
        note = 'Não encontrei ingredientes no que foi falado. ' + note
    return {
        'ingredients': '\n'.join(texts),
        'evidence': evidence,
        'status': 'review',
        'note': note,
        'issues': ['transcript'] + (['partial'] if errors else []) + ([] if evidence else ['no_list']),
        'errors': len(errors),
    }


def reconcile_spoken(primary: dict[str, Any], raw: dict[str, Any], sources: dict[str, Any]) -> dict[str, Any]:
    """Apply the checker's complete list only if every item it gave holds up; else keep the first."""
    candidate = validate_spoken(raw, sources)
    keep = None
    if candidate['errors']:
        keep = 'A segunda leitura sugeriu algo que não foi falado, então mantive a primeira lista.'
    elif not candidate['evidence'] and primary.get('evidence'):
        keep = 'A segunda leitura não confirmou os ingredientes. Confira no vídeo.'
    if keep:
        return dict(primary, note=' | '.join(filter(None, [primary.get('note', ''), keep])))
    changed = [e['quote'] for e in candidate['evidence']] != [e['quote'] for e in primary.get('evidence', [])]
    if changed:
        candidate['note'] = ' | '.join(
            filter(None, ['A segunda leitura ajustou a lista.', candidate['note']])
        )
    return candidate
