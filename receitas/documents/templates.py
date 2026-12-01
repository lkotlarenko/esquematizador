"""Document templates: a list of sections, each with its own text and look.

A template is plain JSON, kept one file per template in the user-data ``templates``
folder. The built-in "Modelo Padrão" lives only in code and is read-only; users duplicate it
to customize. Since 3.11 it is the layout made with the app by the person it was written for
(Calibri, dark-blue headings, ingredients in a bulleted list); the layout of earlier versions
is ``classic_template`` and is still used to bring 3.1 settings over unchanged.

Section text uses wildcards in braces, replaced for each recipe::

    {titulo} {receita} {canal} {link} {data} {ingredientes} {preparo}
    {autor} {perfil} {divulgacao}

``{ingredientes}`` must stand alone on its line and becomes the ingredient list.
``{preparo}`` alone on its line leaves an empty line to write the method in Word.
Lines with ``{perfil}`` or ``{divulgacao}`` are left out while those details are empty, so no
half sentence is printed. ``{autor}`` is "Seu nome", which is required, so its line always shows
(it is still left out if an old configuration ever had it empty).
"""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

from receitas.documents.casing import CASE_MODES, spans, strip_tags
from receitas.documents.casing import problems as case_problems
from receitas.storage.files import atomic_json, read_json, safe_filename

FORMAT_VERSION = 1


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
    ('{ingredientes}', 'Ingredientes', 'A lista de ingredientes. Fica sozinha em uma linha.'),
    ('{preparo}', 'Espaço do preparo', 'Uma linha vazia para você escrever o modo de preparo no Word.'),
    ('{autor}', 'Seu nome', 'O seu nome, como está em Configurações → Aparência.'),
    ('{perfil}', 'Perfil', 'O seu perfil nas redes sociais.'),
    ('{divulgacao}', 'Frase de divulgação', 'A frase de divulgação com o seu perfil.'),
)


WILDCARD_NAMES = tuple(w for w, _, _ in WILDCARDS)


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


# Soft, readable colors only. '' means automatic (black, or white on a dark page).
COLORS = (
    ('', 'Automática'),
    ('404040', 'Grafite'),
    ('595959', 'Cinza'),
    ('7B2D26', 'Vinho'),
    ('A0522D', 'Terracota'),
    ('4F6228', 'Verde-oliva'),
    ('1F3864', 'Azul-marinho'),
    ('5C4033', 'Chocolate'),
)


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


HEADING_BLUE = '1F3864'


def _calibri(kind: str, text: str, **style: Any) -> dict[str, Any]:
    """A section in the built-in model's look: Calibri 11 unless said otherwise."""
    return {'kind': kind, 'text': text, 'style': {**STYLE_DEFAULTS, 'font': 'Calibri', 'size': 11, **style}}


def default_template() -> dict[str, Any]:
    """The built-in "Modelo Padrão".

    Video link and channel; the recipe title; dark-blue headings in Calibri 13 ("Como fazer…",
    "Ingredientes da receita de…", "Modo de preparo"); the ingredients as a bulleted list in
    lowercase; room for the method; the promotion line; the author line (always filled in, since
    "Seu nome" is required) and the reference link.
    """
    heading = {'size': 13, 'bold': True, 'color': HEADING_BLUE, 'blank_after': False}
    return {
        'version': FORMAT_VERSION,
        'name': BUILTIN_NAME,
        'options': dict(OPTION_DEFAULTS),
        'sections': [
            _calibri('video', '{link}\n\nCanal {canal}'),
            _calibri('title', '{titulo}'),
            _calibri('text', 'Como fazer {receita}', **heading),
            _calibri('text', 'Para a receita de {receita},', size=13),
            _calibri('text', 'Ingredientes da receita de {receita}', **heading),
            _calibri('ingredients', '{ingredientes}', list='bullet', case='lower'),
            _calibri('preparation', 'Modo de preparo', **heading),
            _calibri('text', '{preparo}'),
            _calibri('text', '{divulgacao}'),
            _calibri('text', 'SUBTITULO'),
            _calibri('footer', 'Receita escrita por {autor} em {data}.'),
            _calibri('footer', 'Referência:\n{link}', blank_after=False),
        ],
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
        choices = _STYLE_CHOICES.get(key)
        if choices is not None and value not in choices:
            if key == 'size' and 6 <= value <= 72:
                style[key] = value  # sizes set by hand in the file stay as they are
            continue
        style[key] = value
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
        cleaned.append({'kind': kind, 'text': text, 'style': clean_style(item.get('style'))})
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


# --- migration from the 3.1 text template ------------------------------------------

LEGACY_TEMPLATE = """
$Link$
$ChannelName$

$RecipeNameCapitalized$

Como fazer $RecipeName$

Para a receita de $RecipeName$,

Ingredientes da receita de $RecipeName$

$IngredientsList$

Modo de preparo


$SocialText$

SUBTITULO

Receita escrita por $Author$ em {date}.

Referência:
$Link$
"""


LEGACY_FLAGS = {
    'ingredient_bullets': True,
    'video_hyperlinks': True,
    'channel_on_next_line': True,
    'social_hyperlink': True,
}


_LEGACY_WILDCARDS = (
    ('$RecipeNameCapitalized$', '{titulo}'),
    ('$RecipeName$', '{receita}'),
    ('$ChannelName$', '{canal}'),
    ('$Link$', '{link}'),
    ('{date}', '{data}'),
    ('$IngredientsList$', '{ingredientes}'),
    ('$Author$', '{autor}'),
    ('$SocialHandle$', '{perfil}'),
    ('$SocialText$', '{divulgacao}'),
)


def legacy_text(template: str, flags: dict[str, Any] | None = None) -> str:
    """Turn a 3.1 text template and its switches into wildcard text (same paragraphs)."""
    from receitas.documents.formatting import migrate_template

    flags = dict(LEGACY_FLAGS, **(flags or {}))
    text = migrate_template(template).replace('\r\n', '\n')
    if not flags['channel_on_next_line']:
        text = text.replace('$Link$\n$ChannelName$', '$Link$ - $ChannelName$')
    for old, new in _LEGACY_WILDCARDS:
        text = text.replace(old, new)
    return text.strip('\n')


def from_legacy(template: str | None, flags: dict[Any, Any] | None = None) -> dict[str, Any] | None:
    """The template a 3.1 installation used, or None when it was the untouched default.

    The untouched default becomes "Modelo Padrão". If only the switches changed, the
    built-in sections are copied with those switches. A text template edited by hand
    turns into a single "Texto livre" section with the very same lines, so every
    document keeps looking exactly as before.
    """
    from receitas.documents.formatting import migrate_template

    flags = dict(LEGACY_FLAGS, **{k: v for k, v in (flags or {}).items() if k in LEGACY_FLAGS})
    options = {
        'video_links': bool(flags['video_hyperlinks']),
        'profile_links': bool(flags['social_hyperlink']),
    }
    bullets = 'bullet' if flags['ingredient_bullets'] else 'none'
    untouched = migrate_template(template or LEGACY_TEMPLATE).replace('\r\n', '\n').strip(
        '\n'
    ) == LEGACY_TEMPLATE.strip('\n')
    if untouched and flags == LEGACY_FLAGS:
        return None
    if untouched:
        result = classic_template()
        if not flags['channel_on_next_line']:
            result['sections'][0]['text'] = '{link} - {canal}'
        result['sections'][4]['style']['list'] = bullets
    else:
        result = {
            'version': FORMAT_VERSION,
            'sections': [
                plain(
                    'text', legacy_text(template or LEGACY_TEMPLATE, flags), list=bullets, blank_after=False
                )
            ],
        }
    result.update(name=MIGRATED_NAME, options=options)
    return result


# --- storage --------------------------------------------------------------------------


class TemplateLibrary:
    """User templates as JSON files. The built-in model is always listed first."""

    def __init__(self, home: Path | str) -> None:
        self.folder = Path(home) / FOLDER

    def _files(self) -> dict[str, tuple[Path, dict[str, Any]]]:
        if not self.folder.is_dir():
            return {}
        found: dict[str, tuple[Path, dict[str, Any]]] = {}
        for path in sorted(self.folder.glob('*.json')):
            try:
                data = clean_template(read_json(path, None))
            except (OSError, ValueError, TypeError, UnicodeError):
                continue  # a damaged file is skipped; the folder is never cleaned up behind the user's back
            if is_builtin(data['name']) or data['name'].casefold() in {n.casefold() for n in found}:
                continue
            found[data['name']] = (path, data)
        return found

    def names(self) -> list[str]:
        """Every template name: the built-in model first, then the user's in alphabetical order."""
        user = sorted(self._files(), key=str.casefold)
        return [BUILTIN_NAME, *user]

    def exists(self, name: str) -> bool:
        """True when a template with this name exists (letter case ignored)."""
        return is_builtin(name) or any(
            n.casefold() == clean_name(name, False).casefold() for n in self._files()
        )

    def get(self, name: str) -> dict[str, Any]:
        """A copy of the named template; raises TemplateError when there is none."""
        if is_builtin(name):
            return default_template()
        for n, (_, data) in self._files().items():
            if n.casefold() == clean_name(name, False).casefold():
                return copy.deepcopy(data)
        raise TemplateError(f'Não encontrei o modelo "{name}".')

    def resolve(self, name: str) -> dict[str, Any]:
        """The template to use for documents. Falls back to the built-in one."""
        try:
            return self.get(name)
        except TemplateError:
            return default_template()

    def unique_name(self, base: str) -> str:
        """A free name based on ``base``: "Nome", then "Nome (2)", "Nome (3)"…"""
        base = clean_name(base, False)[:54] or MIGRATED_NAME
        name, i = base, 2
        while self.exists(name):
            name = f'{base} ({i})'
            i += 1
        return name

    def _path_for(self, name: str) -> Path:
        stem = safe_filename(name)
        path, i = self.folder / f'{stem}.json', 2
        while path.exists():
            path = self.folder / f'{stem} ({i}).json'
            i += 1
        return path

    def save(self, template: dict[str, Any], old_name: str | None = None) -> dict[str, Any]:
        """Create or update a user template. Returns the cleaned template."""
        template = clean_template(template)
        name = template['name']
        if is_builtin(name):
            raise TemplateError(f'O nome "{BUILTIN_NAME}" é do modelo que vem com o programa. Escolha outro.')
        if old_name is not None and is_builtin(old_name):
            raise TemplateError('O Modelo Padrão não pode ser mudado. Use Duplicar para criar o seu.')
        files = self._files()
        current = next(
            (p for n, (p, _) in files.items() if old_name and n.casefold() == old_name.casefold()), None
        )
        clash = next((p for n, (p, _) in files.items() if n.casefold() == name.casefold()), None)
        if clash is not None and clash != current:
            raise TemplateError(f'Já existe um modelo chamado "{name}". Escolha outro nome.')
        if current is not None and (old_name or '').casefold() == name.casefold():
            path = current
        else:
            path = self._path_for(name)
        atomic_json(path, template)
        if current is not None and current != path:
            current.unlink(missing_ok=True)
        return template

    def duplicate(self, name: str, new_name: str | None = None) -> dict[str, Any]:
        """Save a copy of a template under a new (or free) name and return it."""
        data = self.get(name)
        data['name'] = new_name or self.unique_name(
            f'Cópia de {data["name"]}' if not is_builtin(name) else 'Meu modelo'
        )
        return self.save(data)

    def create_from_starter(self, key: str) -> dict[str, Any]:
        """Save a new template made from a starter and return it."""
        data = starter(key)
        data['name'] = self.unique_name(data['name'])
        return self.save(data)

    def export_to(self, name: str, path: Path) -> Path:
        """Write a template to a file she can send to someone (any template, the built-in too)."""
        data = clean_template(self.get(name))
        atomic_json(Path(path), dict(data, app=SHARE_MARK))
        return Path(path)

    def import_from(self, path: Path) -> dict[str, Any]:
        """Add a template from a shared file. Its name gets a number if it's already taken."""
        path = Path(path)
        if path.stat().st_size > MAX_SHARED_FILE:
            raise TemplateError('Este arquivo é grande demais para ser um modelo.')
        try:
            data = read_json(path, None)
        except (ValueError, UnicodeError):
            raise TemplateError('Este arquivo não é um modelo do Esquematizador.') from None
        if not isinstance(data, dict) or 'sections' not in data:
            raise TemplateError('Este arquivo não é um modelo do Esquematizador.')
        data.pop('app', None)
        name = clean_name(data.get('name'), check=False) or 'Modelo importado'
        if is_builtin(name):
            name = 'Modelo importado'
        name = re.sub(r' \(\d+\)$', '', name)  # "Elegante (2)" comes back as "Elegante (3)", not "(2) (2)"
        data['name'] = self.unique_name(name[:54])
        return self.save(data)

    def rename(self, name: str, new_name: str) -> dict[str, Any]:
        """Give a template a new name (the file follows) and return it."""
        data = self.get(name)
        data['name'] = clean_name(new_name)
        return self.save(data, old_name=name)

    def delete(self, name: str) -> None:
        """Remove a user template; the built-in model can't be deleted."""
        if is_builtin(name):
            raise TemplateError('O Modelo Padrão vem com o programa e não pode ser excluído.')
        for n, (path, _) in self._files().items():
            if n.casefold() == clean_name(name, False).casefold():
                path.unlink()
                return
        raise TemplateError(f'Não encontrei o modelo "{name}".')

    def migrate(self, template: str | None, flags: dict[Any, Any] | None = None) -> str:
        """Store a 3.1 template if it was customized. Returns the name to use."""
        data = from_legacy(template, flags)
        if data is None:
            return BUILTIN_NAME
        data['name'] = self.unique_name(MIGRATED_NAME)
        return self.save(data)['name']
