"""Hidden characters never reach the review or a document; real text is never changed (3.18.1).

Google Docs showed glitchy ingredients until the text was pasted through the address bar: the lists
carried characters nobody can see. These checks cover each kind, and prove that Portuguese, fractions,
punctuation, sub-list headings, line breaks and emoji come through untouched.
"""

import unicodedata
import unittest

from receitas.domain.sanitize import clean, clean_line, clean_recipe, scrub

PORTUGUESE = 'áàâãéêíóôõúç ÁÀÂÃÉÊÍÓÔÕÚÇ'
KEEP = [
    PORTUGUESE,
    '½ xícara de açúcar, ¼ de colher, ¾ de copo, 1/2 litro',
    'Massa: 2 ovos (grandes); 1,5 kg de farinha — 10% a mais? Sim! 180°C, 1º passo, 2ª vez \'ok\' "já" – fim',
    'Recheio:',
    'Criado com 💜 pela Elly',
    'Chef 👩\u200d🍳 e café ☕\ufe0f com amor ❤\ufe0f 1\ufe0f⃣ 👍🏽',
]


def invisible(text: str) -> list[str]:
    """Characters that never show (format, control, surrogate, variation selectors) in ``text``."""
    return [
        f'U+{ord(c):04X}'
        for c in text
        if c not in '\n' and (unicodedata.category(c) in ('Cf', 'Cc', 'Cs') or 0xFE00 <= ord(c) <= 0xFE0F)
    ]


class Spaces(unittest.TestCase):
    def test_unusual_spaces_become_ordinary_ones(self):
        for space in [
            '\u00a0',
            '\u202f',
            '\u2000',
            '\u2005',
            '\u2009',
            '\u200a',
            '\u205f',
            '\u3000',
            '\u1680',
        ]:
            with self.subTest(space=f'U+{ord(space):04X}'):
                self.assertEqual(clean_line(f'200{space}g de queijo'), '200 g de queijo')
                self.assertEqual(scrub(f'200{space}g'), '200 g')

    def test_tabs_in_one_line_fields_become_spaces(self):
        self.assertEqual(clean_line('2\tovos'), '2 ovos')

    def test_runs_of_spaces_collapse_and_lines_are_trimmed(self):
        self.assertEqual(clean('  2   ovos  \n\t1  xícara de leite '), '2 ovos\n1 xícara de leite')


class LineBreaks(unittest.TestCase):
    def test_every_kind_of_break_becomes_a_newline(self):
        for brk in ['\r\n', '\r', '\x0b', '\x0c', '\x85', '\u2028', '\u2029']:
            with self.subTest(brk=repr(brk)):
                self.assertEqual(clean(f'Massa:{brk}2 ovos'), 'Massa:\n2 ovos')

    def test_one_line_fields_get_a_space_instead(self):
        self.assertEqual(clean_line('Bolo de\u2028cenoura\r\nfofinho'), 'Bolo de cenoura fofinho')

    def test_intended_line_breaks_and_blank_lines_stay(self):
        text = 'Massa:\n2 ovos\n\nRecheio:\n1 lata de milho'
        self.assertEqual(clean(text), text)
        self.assertEqual(scrub(text), text)


class Invisible(unittest.TestCase):
    def test_zero_width_and_joiners_are_removed(self):
        for char in ['\u200b', '\u200c', '\u200d', '\u2060', '\ufeff', '\u00ad', '\u180e']:
            with self.subTest(char=f'U+{ord(char):04X}'):
                self.assertEqual(clean_line(f'fa{char}rinha'), 'farinha')

    def test_blank_letters_used_as_spacing_become_spaces(self):
        for char in ['\u2800', '\u3164', '\uffa0']:
            with self.subTest(char=f'U+{ord(char):04X}'):
                self.assertEqual(clean(f'2{char}ovos\n{char}{char}\nsal'), '2 ovos\n\nsal')

    def test_other_marks_nobody_can_see_are_removed(self):
        for char in ['\u034f', '\u115f', '\u1160', '\u17b4', '\ufffc']:
            with self.subTest(char=f'U+{ord(char):04X}'):
                self.assertEqual(scrub(f'fa{char}rinha'), 'farinha')

    def test_a_selector_at_the_very_start_is_removed(self):
        self.assertEqual(scrub('\ufe0f\u20e3'), '\u20e3')

    def test_direction_marks_are_removed(self):
        for char in [
            '\u200e',
            '\u200f',
            '\u061c',
            *map(chr, range(0x202A, 0x202F)),
            *map(chr, range(0x2066, 0x206A)),
        ]:
            with self.subTest(char=f'U+{ord(char):04X}'):
                self.assertEqual(clean_line(f'{char}2 ovos{char}'), '2 ovos')

    def test_tag_watermarks_are_removed(self):
        watermark = ''.join(chr(0xE0000 + ord(c)) for c in 'hidden') + '\U000e007f'
        self.assertEqual(clean_line(f'2 ovos{watermark}'), '2 ovos')
        self.assertEqual(clean_line('\U000e0001açúcar'), 'açúcar')

    def test_stray_variation_selectors_are_removed(self):
        self.assertEqual(clean_line('ovos\ufe0f e leite\ufe0e'), 'ovos e leite')

    def test_control_bytes_and_characters_word_cannot_hold_are_removed(self):
        for char in ['\x00', '\x01', '\x08', '\x1b', '\x1f', '\x7f', '\ufffe', '\uffff', '\ud800', '\ufdd0']:
            with self.subTest(char=repr(char)):
                self.assertEqual(clean_line(f'2{char} ovos'), '2 ovos')
                self.assertEqual(scrub(f'2{char} ovos'), '2 ovos')

    def test_tab_and_newline_survive_scrub(self):
        self.assertEqual(scrub('a\tb\nc'), 'a\tb\nc')


class Accents(unittest.TestCase):
    def test_accents_in_two_pieces_become_one_character(self):
        decomposed = unicodedata.normalize('NFD', 'Pão de açúcar com maçã e limão')
        self.assertNotEqual(decomposed, 'Pão de açúcar com maçã e limão')
        self.assertEqual(clean_line(decomposed), 'Pão de açúcar com maçã e limão')
        self.assertEqual(scrub(decomposed), 'Pão de açúcar com maçã e limão')

    def test_an_accent_kept_apart_by_a_hidden_character_is_joined_too(self):
        for hidden in ['\u200b', '\u034f', '\u00ad']:
            with self.subTest(hidden=f'U+{ord(hidden):04X}'):
                self.assertEqual(clean_line(f'ac{hidden}\u0327u\u0301car'), 'açúcar')

    def test_fractions_are_not_folded(self):
        self.assertEqual(clean_line('½ xícara'), '½ xícara')  # NFC, never NFKC


class NothingRealChanges(unittest.TestCase):
    def test_real_text_is_untouched(self):
        for text in KEEP:
            with self.subTest(text=text):
                self.assertEqual(clean(text), text)
                self.assertEqual(clean_line(text), text)
                self.assertEqual(scrub(text), text)

    def test_emoji_sequences_keep_their_joiners_and_selectors(self):
        cook = '👩\u200d🍳'
        self.assertEqual(scrub(cook), cook)
        self.assertEqual(scrub('❤\ufe0f'), '❤\ufe0f')
        self.assertEqual(scrub('1\ufe0f⃣'), '1\ufe0f⃣')
        flag = '\U0001f3f4\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f'
        self.assertEqual(scrub(flag), flag)

    def test_none_and_empty(self):
        self.assertEqual(clean(None), '')
        self.assertEqual(scrub(''), '')

    def test_cleaning_twice_changes_nothing(self):
        messy = '\ufeff Massa:\u2028 2\u202fovos\u200b\r\n\u00a0½ xícara\u00ad de leite  '
        once = clean(messy)
        self.assertEqual(clean(once), once)
        self.assertEqual(invisible(once), [])
        self.assertEqual(once, 'Massa:\n2 ovos\n½ xícara de leite')


class Recipes(unittest.TestCase):
    def test_every_text_field_and_the_names_are_cleaned(self):
        names = {'for': 'x', 'names': ['ovo\u200b', 'leite\u202f']}
        recipe = {
            'name': 'Bolo\u2028de\u00a0cenoura',
            'channel': '\u202eCanal\u202c',
            'ingredients': '2\u202fovos\r\n1 xícara de leite\u2060',
            'inline_names': names,
            'id': 'abc',
        }
        clean_recipe(recipe)
        self.assertEqual(recipe['name'], 'Bolo de cenoura')
        self.assertEqual(recipe['channel'], 'Canal')
        self.assertEqual(recipe['ingredients'], '2 ovos\n1 xícara de leite')
        self.assertEqual(recipe['inline_names']['names'], ['ovo', 'leite'])
        self.assertEqual(
            names['names'], ['ovo\u200b', 'leite\u202f'], 'the original names are not edited in place'
        )

    def test_description_keeps_its_line_numbers(self):
        # Quotes point at line numbers: cleaning must never merge or split lines.
        description = 'Ingredientes:\x1c2 ovos\u2028\n1 xícara\x1d de leite'
        before = len(clean(description).splitlines())
        self.assertEqual(len(clean(clean(description)).splitlines()), before)


if __name__ == '__main__':
    unittest.main()
