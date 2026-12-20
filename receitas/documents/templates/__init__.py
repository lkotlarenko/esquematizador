"""Document templates: a list of sections, each with its own text and look.

A template is plain JSON, kept one file per template in the user-data ``templates``
folder. The built-in "Modelo Padrão" lives only in code and is read-only; users duplicate it
to customize. Since 3.11 it is the layout made with the app by the person it was written for
(Calibri, dark-blue headings, ingredients in a bulleted list); the layout of earlier versions
is ``classic_template`` and is still used to bring 3.1 settings over unchanged.

Section text uses wildcards in braces, replaced for each recipe::

    {titulo} {receita} {canal} {link} {data} {ingredientes} {preparo}
    {autor} {perfil} {divulgacao}
    {dia_semana} {mes} {ano} {total_ingredientes}   (3.23)

``{ingredientes}`` must stand alone on its line and becomes the ingredient list.
``{preparo}`` alone on its line leaves an empty line to write the method in Word.
Lines with ``{perfil}`` or ``{divulgacao}`` are left out while those details are empty, so no
half sentence is printed. ``{autor}`` is "Seu nome", which is required, so its line always shows
(it is still left out if an old configuration ever had it empty).

The package is split by job: ``schema`` (wildcards, choices, checking a saved template),
``builtins`` (Modelo Padrão, the classic layout, starters), ``legacy`` (3.1 migration) and
``library`` (the user's files). Everything is importable from here, as before.
"""

from receitas.documents.templates.builtins import (
    HEADING_BLUE as HEADING_BLUE,
)
from receitas.documents.templates.builtins import (
    STARTERS as STARTERS,
)
from receitas.documents.templates.builtins import (
    classic_template as classic_template,
)
from receitas.documents.templates.builtins import (
    default_template as default_template,
)
from receitas.documents.templates.builtins import (
    starter as starter,
)
from receitas.documents.templates.builtins import (
    starter_elegant as starter_elegant,
)
from receitas.documents.templates.builtins import (
    starter_print as starter_print,
)
from receitas.documents.templates.builtins import (
    starter_simple as starter_simple,
)
from receitas.documents.templates.legacy import (
    LEGACY_FLAGS as LEGACY_FLAGS,
)
from receitas.documents.templates.legacy import (
    LEGACY_TEMPLATE as LEGACY_TEMPLATE,
)
from receitas.documents.templates.legacy import (
    from_legacy as from_legacy,
)
from receitas.documents.templates.legacy import (
    legacy_text as legacy_text,
)
from receitas.documents.templates.library import (
    TemplateLibrary as TemplateLibrary,
)
from receitas.documents.templates.schema import (
    ALIGNMENTS as ALIGNMENTS,
)
from receitas.documents.templates.schema import (
    BUILTIN_NAME as BUILTIN_NAME,
)
from receitas.documents.templates.schema import (
    COLORS as COLORS,
)
from receitas.documents.templates.schema import (
    FOLDER as FOLDER,
)
from receitas.documents.templates.schema import (
    FONTS as FONTS,
)
from receitas.documents.templates.schema import (
    FORMAT_VERSION as FORMAT_VERSION,
)
from receitas.documents.templates.schema import (
    HEX_COLOR as HEX_COLOR,
)
from receitas.documents.templates.schema import (
    HIGHLIGHTS as HIGHLIGHTS,
)
from receitas.documents.templates.schema import (
    KINDS as KINDS,
)
from receitas.documents.templates.schema import (
    LISTS as LISTS,
)
from receitas.documents.templates.schema import (
    MAX_SECTION_TITLE as MAX_SECTION_TITLE,
)
from receitas.documents.templates.schema import (
    MAX_SECTIONS as MAX_SECTIONS,
)
from receitas.documents.templates.schema import (
    MAX_SHARED_FILE as MAX_SHARED_FILE,
)
from receitas.documents.templates.schema import (
    MAX_TEXT as MAX_TEXT,
)
from receitas.documents.templates.schema import (
    MIGRATED_NAME as MIGRATED_NAME,
)
from receitas.documents.templates.schema import (
    NEW_WORDS as NEW_WORDS,
)
from receitas.documents.templates.schema import (
    OPTION_DEFAULTS as OPTION_DEFAULTS,
)
from receitas.documents.templates.schema import (
    OPTIONAL_WILDCARDS as OPTIONAL_WILDCARDS,
)
from receitas.documents.templates.schema import (
    SHARE_MARK as SHARE_MARK,
)
from receitas.documents.templates.schema import (
    SIZES as SIZES,
)
from receitas.documents.templates.schema import (
    SPACING as SPACING,
)
from receitas.documents.templates.schema import (
    STYLE_DEFAULTS as STYLE_DEFAULTS,
)
from receitas.documents.templates.schema import (
    VARIABLES_KEY as VARIABLES_KEY,
)
from receitas.documents.templates.schema import (
    WILDCARD_NAMES as WILDCARD_NAMES,
)
from receitas.documents.templates.schema import (
    WILDCARDS as WILDCARDS,
)
from receitas.documents.templates.schema import (
    TemplateError as TemplateError,
)
from receitas.documents.templates.schema import (
    clean_name as clean_name,
)
from receitas.documents.templates.schema import (
    clean_style as clean_style,
)
from receitas.documents.templates.schema import (
    clean_template as clean_template,
)
from receitas.documents.templates.schema import (
    color_name as color_name,
)
from receitas.documents.templates.schema import (
    contrast_on_white as contrast_on_white,
)
from receitas.documents.templates.schema import (
    ingredient_case as ingredient_case,
)
from receitas.documents.templates.schema import (
    ingredient_lines as ingredient_lines,
)
from receitas.documents.templates.schema import (
    is_builtin as is_builtin,
)
from receitas.documents.templates.schema import (
    list_style as list_style,
)
from receitas.documents.templates.schema import (
    plain as plain,
)
from receitas.documents.templates.schema import (
    problems as problems,
)
from receitas.documents.templates.schema import (
    section as section,
)
