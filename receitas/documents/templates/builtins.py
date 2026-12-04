"""The built-in Modelo Padrão, the classic layout of earlier versions, and the starter looks."""

from __future__ import annotations

from typing import Any

from receitas.documents.templates.schema import (
    BUILTIN_NAME,
    FORMAT_VERSION,
    OPTION_DEFAULTS,
    STYLE_DEFAULTS,
    plain,
)

HEADING_BLUE = '1F3864'


def _calibri(kind: str, text: str, title: str = '', **style: Any) -> dict[str, Any]:
    """A section in the built-in model's look: Calibri 11 unless said otherwise (and its name)."""
    section = {
        'kind': kind,
        'text': text,
        'style': {**STYLE_DEFAULTS, 'font': 'Calibri', 'size': 11, **style},
    }
    if title:
        section['title'] = title
    return section


# The custom variable the built-in model uses (3.16), added to Minhas variáveis the first time the
# model is used; she can change its words there (her own version always wins).
DEFAULT_VARIABLES = [
    # The intro before the ingredient line, and the two small words it varies (each recipe
    # draws one of each, so documents of the same day don't all start the same way).
    {
        'name': 'intro_do_como_fazer',
        'options': [
            'Para a receita de {receita}, você vai seguir {adverbio} o passo a passo, '
            '{verbo_usar} os seguintes ingredientes:',
            'Na receita de {receita}, basta seguir {adverbio} as orientações '
            '{verbo_usar} os ingredientes a seguir:',
        ],
        'mode': 'bag',
    },
    {'name': 'adverbio', 'options': ['corretamente', 'direitinho'], 'mode': 'bag'},
    {'name': 'verbo_usar', 'options': ['utilizando', 'usando'], 'mode': 'bag'},
]


def default_template() -> dict[str, Any]:
    """The built-in "Modelo Padrão" (3.16).

    Video link and channel; the recipe title; "Como fazer…" with a short intro (her variable
    ``{intro_do_como_fazer}``) and the ingredients in one line; the ingredient list as bullets in
    lowercase under "Ingredientes da receita de…"; room for the method; the promotion line; a
    subtitle placeholder; the author line (always filled in, since "Seu nome" is required) and the
    reference link. Dark-blue Calibri 13 headings, Calibri 11 text; each part has a name in the
    editor's list.
    """
    heading = {'size': 13, 'bold': True, 'color': HEADING_BLUE, 'blank_after': False}
    return {
        'version': FORMAT_VERSION,
        'name': BUILTIN_NAME,
        'options': dict(OPTION_DEFAULTS),
        'sections': [
            _calibri('video', '{link}\n\nCanal {canal}', title='Informações do vídeo'),
            _calibri('title', '{titulo}', title='Título receita'),
            _calibri('text', 'Como fazer {receita}', title='Título como fazer', **heading),
            _calibri('text', '{intro_do_como_fazer}', title='Intro como fazer', blank_after=False),
            _calibri('text', '{ingredientes_linha}', title='Ingredientes como fazer', case='lower'),
            _calibri(
                'text', 'Ingredientes da receita de {receita}', title='Título lista ingredientes', **heading
            ),
            _calibri(
                'ingredients', '{ingredientes}', title='Lista ingredientes', list='bullet', case='lower'
            ),
            _calibri('preparation', 'Modo de preparo', title='Título modo de preparo', **heading),
            _calibri('text', '{preparo}', title='Modo preparo'),
            _calibri('text', '{divulgacao}', title='Divulgação'),
            _calibri('text', 'SUBTITULO', title='Subtítulo'),
            _calibri('footer', 'Receita escrita por {autor} em {data}.', title='Informações redatora'),
            _calibri('footer', 'Referência:\n{link}', title='Referência', blank_after=False),
        ],
        'variaveis': [dict(v, options=list(v['options'])) for v in DEFAULT_VARIABLES],
    }


def classic_template() -> dict[str, Any]:
    """The built-in model of versions up to 3.10 (Arial 11), paragraph for paragraph the 3.1
    default. Used to bring 3.1 settings over without changing how their documents look."""
    return {
        'version': FORMAT_VERSION,
        'name': BUILTIN_NAME,
        'options': dict(OPTION_DEFAULTS),
        'sections': [
            plain('video', '{link}\n{canal}'),
            plain('title', '{titulo}'),
            plain('text', 'Como fazer {receita}'),
            plain('text', 'Para a receita de {receita},'),
            plain('ingredients', 'Ingredientes da receita de {receita}\n\n{ingredientes}', list='bullet'),
            plain('preparation', 'Modo de preparo\n{preparo}'),
            plain('text', '{divulgacao}'),
            plain('text', 'SUBTITULO'),
            plain('footer', 'Receita escrita por {autor} em {data}.'),
            plain('footer', 'Referência:\n{link}', blank_after=False),
        ],
    }


def _look(kind: str, text: str, **style: Any) -> dict[str, Any]:
    return {'kind': kind, 'text': text, 'style': dict(STYLE_DEFAULTS, **style)}


def starter_elegant() -> list[dict[str, Any]]:
    """Sections of the "Elegante" starter: serif type, centred title, soft colours."""
    serif = {'font': 'Georgia', 'size': 12}
    return [
        _look('title', '{titulo}', font='Georgia', size=22, bold=True, align='center', color='7B2D26'),
        _look('video', '{canal} · {link}', font='Georgia', size=9, align='center', color='595959'),
        _look('ingredients', 'Ingredientes\n{ingredientes}', list='bullet', space_after=4, **serif),
        _look('preparation', 'Modo de preparo\n{preparo}', **serif),
        _look('text', '{divulgacao}', font='Georgia', size=11, italic=True, align='center', color='7B2D26'),
        _look(
            'footer',
            'Receita escrita por {autor} em {data}.',
            font='Georgia',
            size=9,
            italic=True,
            align='center',
            color='595959',
            blank_after=False,
        ),
    ]


def starter_simple() -> list[dict[str, Any]]:
    """Sections of the "Simples" starter: title, ingredients and preparation only."""
    return [
        _look('title', '{titulo}', size=16, bold=True),
        _look('ingredients', 'Ingredientes\n{ingredientes}', list='bullet'),
        _look('preparation', 'Modo de preparo\n{preparo}'),
        _look('footer', 'Vídeo: {link}', size=9, color='595959', blank_after=False),
    ]


def starter_print() -> list[dict[str, Any]]:
    """Sections of the "Para imprimir" starter: larger print-friendly type."""
    body = {'font': 'Times New Roman', 'size': 13}
    return [
        _look('title', '{titulo}', font='Times New Roman', size=20, bold=True, align='center'),
        _look('video', 'Canal: {canal}\nVídeo: {link}', font='Times New Roman', size=11, color='404040'),
        _look('ingredients', 'Ingredientes\n{ingredientes}', list='bullet', space_after=6, **body),
        _look('preparation', 'Modo de preparo\n{preparo}\n{preparo}\n{preparo}', **body),
        _look(
            'footer',
            'Receita escrita por {autor} em {data}.',
            font='Times New Roman',
            size=10,
            blank_after=False,
        ),
    ]


# Ready-made looks offered by "Novo modelo": (name, explanation, sections, options)
STARTERS = {
    'elegante': ('Elegante', 'Letra clássica, título centralizado em vinho.', starter_elegant, {}),
    'simples': ('Simples', 'Só o essencial: título, ingredientes e preparo.', starter_simple, {}),
    'imprimir': (
        'Para imprimir',
        'Letras maiores e mais espaço para escrever à mão.',
        starter_print,
        {'video_links': False, 'profile_links': False},
    ),
}


def starter(key: str) -> dict[str, Any]:
    """A complete template made from one of the starters (``STARTERS`` key)."""
    name, _, sections, options = STARTERS[key]
    return {
        'version': FORMAT_VERSION,
        'name': name,
        'options': dict(OPTION_DEFAULTS, **options),
        'sections': sections(),
    }
