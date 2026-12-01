"""Conservative, auditable PT-BR cleanup; never infer ingredients or quantities."""

from __future__ import annotations

import re
from typing import Any

# Only unambiguous literal terms. No conversion between measurements, no guesses.
TERMS = {
    'egg': 'ovo',
    'eggs': 'ovos',
    'salt': 'sal',
    'sugar': 'açúcar',
    'water': 'água',
    'milk': 'leite',
    'butter': 'manteiga',
    'flour': 'farinha',
    'wheat flour': 'farinha de trigo',
    'olive oil': 'azeite de oliva',
    'garlic': 'alho',
    'onion': 'cebola',
    'onions': 'cebolas',
    'lemon': 'limão',
    'lemons': 'limões',
    'black pepper': 'pimenta-do-reino',
    'baking powder': 'fermento químico em pó',
    'cornstarch': 'amido de milho',
    'vanilla extract': 'extrato de baunilha',
    'chicken breast': 'peito de frango',
    'honey': 'mel',
    'cinnamon': 'canela',
    'cocoa powder': 'cacau em pó',
}


# Additional complete ingredient phrases; avoid ambiguous substitutions (cream, oil, pepper).
TERMS.update(
    {
        'rice': 'arroz',
        'white rice': 'arroz branco',
        'bread': 'pão',
        'breadcrumbs': 'farinha de rosca',
        'carrot': 'cenoura',
        'carrots': 'cenouras',
        'potato': 'batata',
        'potatoes': 'batatas',
        'sweet potato': 'batata-doce',
        'tomato': 'tomate',
        'tomatoes': 'tomates',
        'tomato sauce': 'molho de tomate',
        'tomato paste': 'extrato de tomate',
        'vinegar': 'vinagre',
        'white vinegar': 'vinagre branco',
        'apple cider vinegar': 'vinagre de maçã',
        'mozzarella cheese': 'queijo muçarela',
        'parmesan cheese': 'queijo parmesão',
        'condensed milk': 'leite condensado',
        'sweetened condensed milk': 'leite condensado',
        'whole milk': 'leite integral',
        'unsalted butter': 'manteiga sem sal',
        'salted butter': 'manteiga com sal',
        'melted butter': 'manteiga derretida',
        'brown sugar': 'açúcar mascavo',
        'powdered sugar': 'açúcar de confeiteiro',
        'all-purpose flour': 'farinha de trigo',
        'baking soda': 'bicarbonato de sódio',
        'dry yeast': 'fermento biológico seco',
        'instant yeast': 'fermento biológico instantâneo',
        'vegetable oil': 'óleo vegetal',
        'sunflower oil': 'óleo de girassol',
        'coconut oil': 'óleo de coco',
        'ground beef': 'carne bovina moída',
        'chopped onion': 'cebola picada',
        'minced garlic': 'alho picado',
        'grated cheese': 'queijo ralado',
        'grated carrot': 'cenoura ralada',
        'chopped parsley': 'salsinha picada',
        'lemon juice': 'suco de limão',
        'coconut milk': 'leite de coco',
        'rolled oats': 'aveia em flocos',
        'oat flour': 'farinha de aveia',
        'chocolate chips': 'gotas de chocolate',
        'dark chocolate': 'chocolate amargo',
        'white chocolate': 'chocolate branco',
        'vanilla essence': 'essência de baunilha',
        'soy sauce': 'molho de soja',
        'mustard': 'mostarda',
        'mayonnaise': 'maionese',
        'peanut butter': 'pasta de amendoim',
        'sesame seeds': 'sementes de gergelim',
        'paprika': 'páprica',
    }
)
UNITS = {
    'cup': 'xícara',
    'cups': 'xícaras',
    'tablespoon': 'colher de sopa',
    'tablespoons': 'colheres de sopa',
    'teaspoon': 'colher de chá',
    'teaspoons': 'colheres de chá',
    'tbsp': 'colher de sopa',
    'tsp': 'colher de chá',
    'g': 'g',
    'kg': 'kg',
    'ml': 'ml',
    'l': 'l',
}


ENGLISH = re.compile(
    r'\b(?:eggs?|salt|sugar|water|milk|butter|flour|olive oil|garlic|onions?|lemons?|pepper|baking|powder|cornstarch|vanilla|chicken|honey|cinnamon|cocoa|cups?|tablespoons?|teaspoons?|tbsp|tsp|chopped|sliced|diced|fresh|ground|grated|melted|unsalted|to taste|all-purpose|cream|cheese|oil|beef|pork|yeast|bread|rice|vinegar|tomatoes|tomato|potatoes|potato|carrots?|beans|seasoning|pinch|bread(?:crumbs)?|oats?|beef|chocolate chips|mustard|mayonnaise|sesame|soy sauce|coconut|paprika|potato(?:es)?|yeast|baking soda)\b',
    re.I,
)


NUMBER = r'(?:\d+(?:[.,]\d+)?(?:\s+\d+/\d+)?|\d+/\d+|[¼½¾⅓⅔⅛])'


LINE = re.compile(
    rf'^(?:(?P<num>{NUMBER})\s*(?:(?P<unit>{"|".join(UNITS)})\b\s*(?:of\s+)?)?)?(?P<term>{"|".join(sorted(TERMS, key=len, reverse=True))})(?P<taste>\s+to taste)?$',
    re.I,
)


def localize_line(line: str) -> tuple[str, bool]:
    """One ingredient line in Brazilian Portuguese terms; also says whether it changed."""
    m = LINE.fullmatch(line.strip())
    if not m:
        return line, False
    num, unit, term, taste = m.group('num', 'unit', 'term', 'taste')
    value = TERMS[term.lower()]
    if num:
        value = num + (' ' + UNITS[unit.lower()] + ' de ' if unit else ' ') + value
    if taste:
        value += ' a gosto'
    return value, True


def localize_result(result: dict[str, Any]) -> dict[str, Any]:
    """The whole reading with Portuguese terms; unclear lines ask for a review."""
    lines = result['ingredients'].splitlines()
    translated = []
    changed = False
    unclear = False
    for line in lines:
        value, converted = localize_line(line)
        translated.append(value)
        changed |= converted
        unclear |= bool(ENGLISH.search(value))
    if changed or unclear:
        result = dict(
            result,
            ingredients='\n'.join(translated),
            status='review',
            issues=result.get('issues', []) + ['language'],
        )
        messages = []
        if changed:
            messages.append(
                'Alguns ingredientes estavam em inglês e foram traduzidos. Confira com a descrição.'
            )
        if unclear:
            messages.append('Pode ter sobrado alguma palavra em inglês. Confira antes de publicar.')
        result['note'] = ' | '.join(filter(None, [result.get('note', ''), *messages]))
    return result
