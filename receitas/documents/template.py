"""The default document template and placeholder rendering."""

import re
from datetime import date

from receitas.documents.formatting import configured_template, omit_empty, options, recipe_title
from receitas.documents.updater import ingredient_block
from receitas.storage.files import xml_safe

TEMPLATE = """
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


def render_template(recipe, template, iso, warning=False, author='', formatting=None):

    author = author or ''
    opts = options(formatting)
    template = omit_empty(configured_template(template, opts), author, opts)
    name = recipe_title(recipe['name']) or f'Receita {recipe["id"]}'
    link = 'https://www.youtube.com/watch?v=' + recipe['id']
    handle = opts['social_handle'].strip()
    values = {
        '$Link$': link,
        '$ChannelName$': recipe['channel'] or '[Canal não identificado]',
        '$RecipeNameCapitalized$': name,
        '$RecipeName$': name.lower(),
        '$IngredientsList$': '\n'.join(
            ingredient_block(
                recipe['ingredients'],
                warning,
                recipe.get('source_kind', 'description'),
                bullets=opts['ingredient_bullets'],
            )
        ),
        '$Author$': author.strip(),
        '$SocialHandle$': handle,
        '$SocialText$': opts['social_text'].replace('$SocialHandle$', handle),
        '{date}': date.fromisoformat(iso).strftime('%d/%m/%Y'),
    }
    return xml_safe(re.sub('|'.join(re.escape(k) for k in values), lambda m: values[m.group()], template))
