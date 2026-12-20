"""What a template is: wildcards, style choices, limits, and how a saved one is checked."""

from __future__ import annotations

import re
from typing import Any

from receitas.documents.casing import CASE_MODES, spans, strip_tags
from receitas.documents.casing import problems as case_problems
from receitas.documents.variables import clean_variables

FORMAT_VERSION = 1
VARIABLES_KEY = 'variaveis'  # the definitions of the custom variables a template uses (3.16)
MAX_SECTION_TITLE = 40  # her own name for a part, shown in the editor's list (never in Word)


BUILTIN_NAME = 'Modelo Padrão'


MIGRATED_NAME = 'Meu modelo'


FOLDER = 'templates'


# (wildcard, chip label, explanation)
WILDCARDS = (
    ('{titulo}', 'Nome da receita', 'O nome da receita, com a primeira letra maiúscula.'),
    (
        '{receita}',
        'Nome em minúsculas',
        'O nome da receita em letras minúsculas, para usar no meio de frases.',
    ),
    ('{canal}', 'Canal', 'O nome do canal do YouTube.'),
    ('{link}', 'Link do vídeo', 'O endereço do vídeo no YouTube.'),
    ('{data}', 'Data', 'A data do dia em que o documento foi criado.'),
    ('{dia_semana}', 'Dia da semana', 'O dia da semana em que o documento foi criado, por exemplo: domingo.'),
    ('{mes}', 'Mês', 'O mês em que o documento foi criado, por exemplo: dezembro.'),
    ('{ano}', 'Ano', 'O ano em que o documento foi criado, por exemplo: 2026.'),
    (
        '{total_ingredientes}',
        'Quantos ingredientes',
        'Quantos ingredientes a receita tem, por exemplo: 6 (os títulos como "Massa:" não contam).',
    ),
    ('{ingredientes}', 'Ingredientes', 'A lista de ingredientes. Fica sozinha em uma linha.'),
    (
        '{ingredientes_linha}',
        'Ingredientes numa linha',
        'Os ingredientes numa linha só, separados por vírgula, para usar no meio de uma frase '
        '(sem o aviso CONFERIR LISTA).',
    ),
    ('{preparo}', 'Espaço do preparo', 'Uma linha vazia para você escrever o modo de preparo no Word.'),
    ('{autor}', 'Seu nome', 'O seu nome, como está em Configurações → Aparência.'),
    ('{perfil}', 'Perfil', 'O seu perfil nas redes sociais.'),
    ('{divulgacao}', 'Frase de divulgação', 'A frase de divulgação com o seu perfil.'),
)


WILDCARD_NAMES = tuple(w for w, _, _ in WILDCARDS)


#: The words added in 3.23. A variable of hers made earlier with one of these names keeps working
#: exactly as before (hers wins); new variables can't take these names any more.
NEW_WORDS = ('{dia_semana}', '{mes}', '{ano}', '{total_ingredientes}')


# Lines with these are dropped while the value is empty.
OPTIONAL_WILDCARDS = ('{autor}', '{perfil}', '{divulgacao}')


# kind: (label, text of a new section, style changes of a new section)
KINDS: dict[str, tuple[str, str, dict[str, Any]]] = {
    'title': ('Título', '{titulo}', {'size': 16, 'bold': True}),
    'video': ('Informações do vídeo', '{link}\n{canal}', {}),
    'ingredients': ('Ingredientes', 'Ingredientes\n\n{ingredientes}', {'list': 'bullet'}),
    'preparation': ('Modo de preparo', 'Modo de preparo\n{preparo}', {}),
    'text': ('Texto livre', '', {}),
    'footer': ('Rodapé', 'Receita escrita por {autor} em {data}.', {'size': 9, 'color': '595959'}),
}


FONTS = ('Arial', 'Calibri', 'Cambria', 'Georgia', 'Verdana', 'Times New Roman', 'Garamond')


SIZES = (8, 9, 10, 11, 12, 13, 14, 16, 18, 20, 24, 28)


ALIGNMENTS = (
    ('left', 'À esquerda'),
    ('center', 'Centralizado'),
    ('right', 'À direita'),
    ('justify', 'Justificado'),
)


SPACING = ((0, 'Nenhum'), (6, 'Pequeno'), (12, 'Médio'), (24, 'Grande'))


LISTS = (
    ('none', 'Sem marcadores'),
    ('bullet', 'Com marcadores (•)'),
    ('number', 'Numerada (1, 2, 3)'),
)


# Colors that read well on a white page (every one at least 4.5:1, most far more; see
# tests/test_template_power.py), in families: grays, blues and greens, browns and reds, purples.
# '' means automatic (black, or white on a dark page). Any other exact color is allowed too
# ("Outra cor…"), written as six hex digits like the ones below.
COLORS = (
    ('', 'Automática'),
    ('000000', 'Preto clássico'),
    ('262626', 'Carvão'),
    ('404040', 'Grafite'),
    ('595959', 'Cinza'),
    ('1F3864', 'Azul-marinho'),
    ('2F5496', 'Azul-royal'),
    ('1B5E70', 'Azul-petróleo'),
    ('00695C', 'Verde-água'),
    ('2E6B3A', 'Verde-floresta'),
    ('4F6228', 'Verde-oliva'),
    ('5C4033', 'Chocolate'),
    ('7A4A1E', 'Caramelo'),
    ('A0522D', 'Terracota'),
    ('B03A2E', 'Vermelho-tijolo'),
    ('7B2D26', 'Vinho'),
    ('8E1F3D', 'Bordô'),
    ('AD1457', 'Framboesa'),
    ('5B2C6F', 'Roxo-ameixa'),
    ('6A3D9A', 'Violeta'),
)


#: An exact color chosen with "Outra cor…".
HEX_COLOR = re.compile(r'[0-9A-F]{6}')


def color_name(value: str) -> str:
    """The Portuguese name of a color of the list, or "Sua cor" for one she picked herself."""
    return dict(COLORS).get(str(value).upper(), 'Sua cor')


def contrast_on_white(value: str) -> float:
    """How readable a color is on a white page (WCAG ratio: 4.5 or more reads well)."""
    if not HEX_COLOR.fullmatch(str(value).upper()):
        return 21.0  # automatic: black

    def channel(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(value[i : i + 2], 16) / 255 for i in (0, 2, 4))
    lum = 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
    return 1.05 / (lum + 0.05)


# Background behind the text (Word "shading"), in light tones that keep text readable.
HIGHLIGHTS = (
    ('', 'Nenhum'),
    ('FFF2CC', 'Amarelo-claro'),
    ('E2EFDA', 'Verde-claro'),
    ('DDEBF7', 'Azul-claro'),
    ('FCE4EC', 'Rosa-claro'),
    ('FBE5D6', 'Pêssego'),
    ('EDEDED', 'Cinza-claro'),
)


STYLE_DEFAULTS: dict[str, Any] = {
    'font': 'Arial',
    'size': 11,
    'bold': False,
    'italic': False,
    'underline': False,
    'align': 'left',
    'space_after': 0,
    'list': 'none',
    'color': '',
    'highlight': '',
    'blank_after': True,
    'case': 'original',
}


OPTION_DEFAULTS = {'video_links': True, 'profile_links': True}


_STYLE_CHOICES: dict[str, tuple[Any, ...]] = {
    'font': FONTS,
    'size': SIZES,
    'align': tuple(k for k, _ in ALIGNMENTS),
    'space_after': tuple(k for k, _ in SPACING),
    'list': tuple(k for k, _ in LISTS),
    'color': tuple(k for k, _ in COLORS),
    'highlight': tuple(k for k, _ in HIGHLIGHTS),
    'case': CASE_MODES,
}


MAX_SECTIONS = 30


MAX_TEXT = 4000


SHARE_MARK = 'esquematizador-modelo'


MAX_SHARED_FILE = 512 * 1024


class TemplateError(ValueError):
    """A template that cannot be used. The message is plain Portuguese for the user."""


def section(kind: str, template: dict[str, Any] | None = None) -> dict[str, Any]:
    """A new section as offered by "+ Adicionar seção".

    With ``template``, it takes the letter most of that template uses (a new part in a Calibri
    model is Calibri too, not the general default).
    """
    label, text, extra = KINDS[kind]
    style = dict(STYLE_DEFAULTS, **extra)
    fonts = [s['style'].get('font') for s in (template or {}).get('sections', []) if isinstance(s, dict)]
    fonts = [f for f in fonts if f in FONTS]
    if fonts and 'font' not in extra:
        style['font'] = max(fonts, key=fonts.count)  # ties: the first one used
    return {'kind': kind, 'text': text, 'style': style}


def plain(kind: str, text: str, **style: Any) -> dict[str, Any]:
    """A section with the built-in look (Arial 11, as earlier versions)."""
    return {'kind': kind, 'text': text, 'style': dict(STYLE_DEFAULTS, **style)}


def is_builtin(name: str) -> bool:
    """True when ``name`` is the built-in "Modelo Padrão" (any letter case)."""
    return clean_name(name, check=False).casefold() == BUILTIN_NAME.casefold()


def clean_name(name: object, check: bool = True) -> str:
    """A template name with tidy spaces; with ``check``, a plain message when it can't be used."""
    text = ' '.join(str(name or '').split())
    if check:
        if not text:
            raise TemplateError('Dê um nome ao modelo.')
        if len(text) > 60:
            raise TemplateError('Use um nome mais curto para o modelo (até 60 letras).')
        if any(ord(c) < 32 for c in text):
            raise TemplateError('O nome do modelo tem caracteres que não podem ser usados.')
    return text


def ingredient_lines(template: dict[str, Any]) -> list[Any]:
    """Indexes (section, line) of every line that is exactly ``{ingredientes}``."""
    return [
        (i, j)
        for i, s in enumerate(template['sections'])
        for j, line in enumerate(s['text'].split('\n'))
        if strip_tags(line).strip() == '{ingredientes}'
    ]


def ingredient_case(template: dict[str, Any]) -> str:
    """Case of the ingredient list: a tag wrapped around {ingredientes} wins over the section's."""
    found = ingredient_lines(template)
    if not found:
        return 'original'
    section = template['sections'][found[0][0]]
    line = section['text'].split('\n')[found[0][1]]
    tagged = next((m for m, t in spans(line) if m and '{ingredientes}' in t), None)
    return tagged or section['style'].get('case', 'original')


def list_style(template: dict[str, Any]) -> str:
    """List style of the ingredient section: 'none', 'bullet' or 'number'."""
    found = ingredient_lines(template)
    return template['sections'][found[0][0]]['style']['list'] if found else 'none'


def clean_style(data: object) -> dict[str, Any]:
    """A section style with every value checked; anything invalid falls back to the default."""
    style = dict(STYLE_DEFAULTS)
    if not isinstance(data, dict):
        return style
    for key, default in STYLE_DEFAULTS.items():
        value = data.get(key, default)
        if type(value) is not type(default):
            continue
        if key in ('color', 'highlight'):
            value = value.upper()
        if key == 'color' and HEX_COLOR.fullmatch(value):
            style[key] = value  # an exact color she picked ("Outra cor…")
            continue
        choices = _STYLE_CHOICES.get(key)
        if choices is not None and value not in choices:
            if key == 'size' and 6 <= value <= 72:
                style[key] = value  # sizes set by hand in the file stay as they are
            continue
        style[key] = value
    if data.get('divider') is True:
        style['divider'] = True  # a thin line after the part (3.23); absent means no line
    return style


def clean_template(data: Any, name: str | None = None) -> dict[str, Any]:
    """Validate a template read from disk or built in the editor. Raises TemplateError."""
    if not isinstance(data, dict):
        raise TemplateError('O arquivo do modelo está danificado.')
    version = data.get('version', FORMAT_VERSION)
    if type(version) is not int or version > FORMAT_VERSION:
        raise TemplateError('Este modelo foi feito por uma versão mais nova do programa.')
    sections = data.get('sections')
    if not isinstance(sections, list) or not sections:
        raise TemplateError('O modelo precisa ter pelo menos uma seção.')
    if len(sections) > MAX_SECTIONS:
        raise TemplateError(f'Use no máximo {MAX_SECTIONS} seções em um modelo.')
    cleaned = []
    for item in sections:
        if not isinstance(item, dict) or not isinstance(item.get('text', ''), str):
            raise TemplateError('Uma das seções do modelo está danificada.')
        kind = item.get('kind') if item.get('kind') in KINDS else 'text'
        text = item.get('text', '').replace('\r\n', '\n').replace('\r', '\n')
        if len(text) > MAX_TEXT:
            raise TemplateError('O texto de uma seção ficou longo demais.')
        if any(ord(c) < 32 and c not in '\n\t' for c in text):
            raise TemplateError('Uma seção tem caracteres que não podem ir para o Word.')
        entry = {'kind': kind, 'text': text, 'style': clean_style(item.get('style'))}
        title = item.get('title')
        if isinstance(title, str) and title.strip():
            entry['title'] = ' '.join(title.split())[:MAX_SECTION_TITLE]  # her name for the part (list only)
        cleaned.append(entry)
    options = dict(OPTION_DEFAULTS)
    if isinstance(data.get('options'), dict):
        for key in OPTION_DEFAULTS:
            if type(data['options'].get(key)) is bool:
                options[key] = data['options'][key]
    result = {
        'version': FORMAT_VERSION,
        'name': clean_name(data.get('name') if name is None else name),
        'options': options,
        'sections': cleaned,
    }
    bundled = clean_variables({'variables': data.get(VARIABLES_KEY, [])})
    if bundled:
        result[VARIABLES_KEY] = bundled  # her variables this template uses, so it works anywhere
    if not ingredient_lines(result):
        raise TemplateError(
            'O modelo precisa mostrar a lista de ingredientes. '
            'Coloque {ingredientes} sozinho em uma linha de alguma seção.'
        )
    return result


def problems(template: dict[str, Any]) -> list[str]:
    """Friendly warnings for the editor: things that work but probably aren't wanted."""
    found = ingredient_lines(template)
    notes = []
    if not found:
        notes.append(
            'Falta a lista de ingredientes. Clique em "Ingredientes" nas palavras mágicas, '
            'em uma linha só para ela.'
        )
    elif len(found) > 1:
        notes.append('A lista de ingredientes aparece mais de uma vez no modelo.')
    for i, s in enumerate(template['sections'], 1):
        for line in s['text'].split('\n'):
            if '{ingredientes}' in line and strip_tags(line).strip() != '{ingredientes}':
                notes.append('Deixe {ingredientes} sozinho na linha, sem outras palavras junto.')
                break
        for line in s['text'].split('\n'):
            notes.extend(f'Seção {i}: {note}' for note in case_problems(line))
    return list(dict.fromkeys(notes))
