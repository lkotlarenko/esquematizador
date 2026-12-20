"""Minhas variáveis: her own words for the templates, like ``{intro}`` or ``{despedida}``.

A variable has a name and one or more options. In a document, ``{intro}`` becomes:

* the single option, when there is only one (a reusable snippet, e.g. a fixed signature); or
* one of the options, chosen for each recipe, in one of three ways (``mode``):

  - ``bag`` — *Evitar repetir em seguida (recomendado)*: every option is used once, in a random
    order, before any repeats, and the same one never comes twice in a row;
  - ``random`` — *Totalmente aleatório*: any option, every time;
  - ``order`` — *Em ordem*: the first, the second, … and back to the first.

The variables live in ``variables.json`` next to ``config.json`` (shared by all her templates);
which option comes next lives in ``variaveis-estado.json``. Previews never move that state
forward: only real documents do.

A variable that was deleted (or renamed), or that has no text, leaves its place empty, and a line
with it is left out (no half sentences), the same way ``{perfil}`` behaves. Other words in braces
that were never variables stay exactly as typed, as in earlier versions.
"""

from __future__ import annotations

import random
import re
import unicodedata
from pathlib import Path
from typing import Any

from receitas.documents.casing import tag_mode
from receitas.storage.files import atomic_json, read_json

FILE = 'variables.json'
STATE_FILE = 'variaveis-estado.json'
MODES = (
    ('bag', 'Evitar repetir em seguida (recomendado)'),
    ('random', 'Totalmente aleatório'),
    ('order', 'Em ordem'),
)
MODE_KEYS = tuple(k for k, _ in MODES)
MAX_VARIABLES = 50
MAX_OPTIONS = 40
MAX_TEXT = 2000
MAX_NAME = 30
# Her variables may use her other variables ("{intro}" = "Olá! {saudacao}"), up to this many levels.
# A variable that comes back to itself ({a} → {b} → {a}), or one nested deeper, is left blank there.
MAX_NESTING = 4
# The built-in words can't be reused as names.
RESERVED = (
    'titulo',
    'receita',
    'canal',
    'link',
    'data',
    'ingredientes',
    'ingredientes_linha',
    'preparo',
    'autor',
    'perfil',
    'divulgacao',
)
#: Built-in words added in 3.23 ({dia_semana}…): new variables can't use these names, but a
#: variable of hers made before keeps working (and wins over the built-in word).
NEWER_WORDS = ('dia_semana', 'mes', 'ano', 'total_ingredientes')
#: Where a variable's "Se ficar em branco" text travels inside a document's values.
FALLBACK = '|se_vazia'
TOKEN = re.compile(r'\{([a-z][a-z0-9_]{0,29})\}')  # 30 = MAX_NAME

Variable = dict[str, Any]


class VariableError(ValueError):
    """A name or text that can't be used. The message is plain Portuguese for her."""


def make_name(text: str) -> str:
    """'Introdução do vídeo' → 'introducao_do_video' (letters, numbers and _, starting with a letter)."""
    plain = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii').lower()
    name = re.sub(r'[^a-z0-9]+', '_', plain).strip('_')
    name = re.sub(r'^[0-9_]+', '', name)
    return name[:MAX_NAME].rstrip('_')


def check_name(text: str, taken: list[str] | tuple[str, ...] = ()) -> str:
    """The name to use, or ``VariableError`` with a friendly explanation."""
    name = make_name(text)
    if not name:
        raise VariableError('Escreva um nome com pelo menos uma letra, por exemplo: intro.')
    if name in RESERVED or name in NEWER_WORDS:
        raise VariableError(f'{{{name}}} já é uma das palavras mágicas do programa. Escolha outro nome.')
    if tag_mode(name):
        raise VariableError(
            f'{{{name}}} já serve para mudar as letras de um pedaço do texto. Escolha outro nome.'
        )
    if name in taken:
        raise VariableError(f'Você já tem uma variável chamada {{{name}}}. Escolha outro nome.')
    return name


def clean_variable(data: Any) -> Variable | None:
    """A saved variable made safe to use, or None when it can't be read."""
    if not isinstance(data, dict):
        return None
    name = make_name(str(data.get('name', '')))
    if not name or name in RESERVED:
        return None
    options = data.get('options', [])
    if not isinstance(options, list):
        options = []
    options = [str(o)[:MAX_TEXT] for o in options if isinstance(o, str)][:MAX_OPTIONS]
    mode = data.get('mode') if data.get('mode') in MODE_KEYS else 'bag'
    var: Variable = {'name': name, 'options': options, 'mode': mode}
    fallback = data.get('fallback')
    if isinstance(fallback, str) and fallback.strip():
        var['fallback'] = fallback.strip()[:MAX_TEXT]  # "Se ficar em branco" (3.23); absent: none
    return var


def clean_variables(data: Any) -> list[Variable]:
    """Every readable variable, without repeated names, at most ``MAX_VARIABLES``."""
    items = data.get('variables', []) if isinstance(data, dict) else []
    found: list[Variable] = []
    for item in items if isinstance(items, list) else []:
        var = clean_variable(item)
        if var and var['name'] not in {v['name'] for v in found}:
            found.append(var)
    return found[:MAX_VARIABLES]


def usable(options: list[str]) -> list[str]:
    """The options that have some text."""
    return [o for o in options if o.strip()]


def pick(var: Variable, state: dict[str, Any] | None, rng: random.Random) -> tuple[str, dict[str, Any]]:
    """One value for one recipe, and the variable's state after it (see the module docstring)."""
    options = usable(var['options'])
    state = dict(state or {})
    if not options:
        return '', state
    count = len(options)
    if count == 1:
        return options[0], state
    if var['mode'] == 'random':
        index = rng.randrange(count)
    elif var['mode'] == 'order':
        index = int(state.get('next', 0)) % count
        state['next'] = (index + 1) % count
    else:
        bag = [i for i in state.get('bag', []) if isinstance(i, int) and 0 <= i < count]
        if not bag or state.get('size') != count:
            bag = list(range(count))
            rng.shuffle(bag)
            if bag[-1] == state.get('last') and count > 1:
                bag[0], bag[-1] = bag[-1], bag[0]  # never the same twice in a row
        index = bag.pop()
        state.update(bag=bag, size=count)
    state['last'] = index
    return options[index], state


class VariableLibrary:
    """Her variables (``variables.json``) and which option comes next (``variaveis-estado.json``)."""

    def __init__(self, home: str | Path) -> None:
        self.home = Path(home)
        self.path = self.home / FILE
        self.state_path = self.home / STATE_FILE
        # The file read last time and its size/change time: the template editor asks on every
        # keystroke, and the disk is read again only when the file really changed.
        self._cache: tuple[tuple[int, int] | None, Any] = (None, None)

    def _data(self) -> Any:
        try:
            stat = self.path.stat()
        except OSError:
            return {}
        stamp = (stat.st_size, stat.st_mtime_ns)
        if self._cache[0] != stamp:
            self._cache = (stamp, read_json(self.path, {}))
        return self._cache[1]

    def load(self) -> list[Variable]:
        """Her variables, oldest first (an unreadable file means none)."""
        try:
            return clean_variables(self._data())
        except (OSError, ValueError):
            return []

    def retired(self) -> list[str]:
        """Names she deleted or renamed: they print nothing (instead of the word in braces)."""
        try:
            data = self._data()
        except (OSError, ValueError):
            return []
        names = data.get('retired', []) if isinstance(data, dict) else []
        return [make_name(n) for n in names if isinstance(n, str) and make_name(n)][-200:]

    def save(self, variables: list[Variable]) -> None:
        """Write all variables at once (atomic); names that disappeared are remembered as retired."""
        cleaned = clean_variables({'variables': variables})
        names = {v['name'] for v in cleaned}
        gone = [v['name'] for v in self.load() if v['name'] not in names]
        retired = [n for n in dict.fromkeys(self.retired() + gone) if n not in names]
        atomic_json(self.path, {'version': 1, 'variables': cleaned, 'retired': retired})
        self._cache = (None, None)

    def names(self) -> list[str]:
        """The names, for the editor's chips."""
        return [v['name'] for v in self.load()]

    def _state(self) -> dict[str, Any]:
        try:
            data = read_json(self.state_path, {})
        except (OSError, ValueError):
            data = {}
        return data if isinstance(data, dict) else {}

    def draw(self, rng: random.Random | None = None) -> tuple[dict[str, str], dict[str, Any]]:
        """Values for one real document, and the state to ``commit`` once the document exists
        (a document that fails doesn't use up an option)."""
        rng = rng or random.Random()
        variables = self.load()
        state = self._state()
        values = {}
        for var in variables:
            value, state[var['name']] = pick(var, state.get(var['name']), rng)
            values['{' + var['name'] + '}'] = value
            values.update(fallbacks([var]))
        state = {k: v for k, v in state.items() if k in {var['name'] for var in variables}}
        return {**self._retired_values(), **values}, state

    def commit(self, state: dict[str, Any]) -> None:
        """Remember which options were used (after the document was made)."""
        try:
            atomic_json(self.state_path, state)
        except OSError:
            pass  # the next document may repeat an option; nothing else is affected

    def resolve(self, rng: random.Random | None = None) -> dict[str, str]:
        """Values for one real document: ``{'{intro}': 'Oi, gente!'}``; the choice moves forward."""
        values, state = self.draw(rng)
        self.commit(state)
        return values

    def _retired_values(self) -> dict[str, str]:
        # A retired name that is now a built-in word ({mes}…) shows the built-in word again.
        return {'{' + n + '}': '' for n in self.retired() if n not in NEWER_WORDS}

    def sample(self, rng: random.Random | None = None) -> dict[str, str]:
        """Values for a preview: any option of each variable; nothing is remembered."""
        rng = rng or random.Random()
        values = {}
        variables = self.load()
        for var in variables:
            options = usable(var['options'])
            values['{' + var['name'] + '}'] = rng.choice(options) if options else ''
        return {**self._retired_values(), **values, **fallbacks(variables)}

    def upcoming(self, var: Variable, count: int = 3, rng: random.Random | None = None) -> list[str]:
        """Testar: what the next ``count`` documents would get, following the way of choosing
        and where it stands now (nothing is remembered)."""
        rng = rng or random.Random()
        state = self._state().get(var['name'])
        shown = []
        for _ in range(count):
            value, state = pick(var, state, rng)
            shown.append(value or var.get('fallback', ''))
        return shown


def fallbacks(variables: list[Variable]) -> dict[str, str]:
    """The "Se ficar em branco" texts, as they travel in a document's values."""
    return {'{' + v['name'] + '}' + FALLBACK: v['fallback'] for v in variables if v.get('fallback')}


def copy_name(name: str, taken: list[str]) -> str:
    """A free name for a copy: ``intro`` → ``intro_copia``, ``intro_copia_2``…"""
    base = make_name(name)[: MAX_NAME - 9] or 'variavel'
    candidate, n = base + '_copia', 2
    while candidate in taken or candidate in RESERVED or candidate in NEWER_WORDS:
        candidate, n = f'{base}_copia_{n}', n + 1
    return candidate


def tokens_in(text: str) -> list[str]:
    """The ``{names}`` used in a text that aren't built-in words (custom variables, known or not)."""
    return [f'{{{m}}}' for m in TOKEN.findall(text) if m not in RESERVED]


def missing(template: dict[str, Any], retired: list[str]) -> list[str]:
    """Deleted or renamed variables a template still uses (their lines are left out)."""
    gone = {f'{{{n}}}' for n in retired}
    found: list[str] = []
    for section in template.get('sections', []):
        for token in tokens_in(str(section.get('text', ''))):
            if token in gone and token not in found:
                found.append(token)
    return found


def rename_in_text(text: str, old: str, new: str) -> str:
    """Replace ``{old}`` with ``{new}`` (a renamed variable keeps working in her templates)."""
    return text.replace('{' + old + '}', '{' + new + '}')


def nesting_notes(variables: list[Variable], retired: list[str] | tuple[str, ...] = ()) -> list[str]:
    """Friendly notes about her variables used inside other variables: a name that isn't a variable
    (it would be printed as typed) and variables that use each other in a circle (left blank there)."""
    names = {v['name'] for v in variables}
    uses = {v['name']: {t.strip('{}') for o in v['options'] for t in tokens_in(o)} for v in variables}
    notes: list[str] = []
    for var in variables:
        for used in sorted(uses[var['name']]):
            if used not in names and used not in retired and not tag_mode(used):
                notes.append(
                    f'{{{var["name"]}}} usa {{{used}}}, que não é uma das suas variáveis: '
                    'vai aparecer escrito assim no documento.'
                )
    seen: set[frozenset[str]] = set()

    def walk(start: str, here: str, path: list[str]) -> None:
        for used in sorted(uses.get(here, ())):
            if used == start:
                circle = frozenset(path)
                if circle not in seen:
                    seen.add(circle)
                    names_text = ' → '.join(f'{{{n}}}' for n in [*path, start])
                    notes.append(
                        f'{names_text}: elas usam uma à outra, então nesse ponto o texto fica em branco.'
                    )
            elif used in uses and used not in path and len(path) < 8:
                walk(start, used, [*path, used])

    for name in sorted(uses):
        walk(name, name, [name])
    return notes
