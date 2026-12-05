"""Documents never carry hidden characters, even from a list saved by an older version (3.18.1).

The Word file is checked at the XML level: what Google Docs reads when the file is opened there.
"""

import copy
import re
import tempfile
import unittest
import zipfile
from pathlib import Path

from receitas.documents.templates import default_template
from receitas.documents.writer import save_document
from receitas.domain.names import fingerprint
from receitas.domain.parsing import parse_email

HIDDEN = re.compile(
    '[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u00a0\u00ad\u061c\u180e\u2000-\u200f\u2028-\u202f'
    '\u205f-\u206f\u3000\ufe00-\ufe0f\ufeff\ufff9-\uffff\U000e0000-\U000e007f]'
)
DIRTY = (
    '\ufeffMassa:\u2028'
    '2\u202fovos\u200b\r\n'
    '1\u00a0xícara de ac\u0327u\u0301car\u00ad\r'  # açúcar written as letters + accent pieces
    '\u202e3 colheres de óleo\u202c\x0b'
    '½ xícara de leite\u2060\U000e0068\U000e0069\x00\n'
    'Recheio:\u2029'
    '200\u2009g de frango'
)


def document_xml(path: str | Path) -> str:
    with zipfile.ZipFile(path) as package:
        return package.read('word/document.xml').decode('utf-8')


class CleanDocuments(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def saved_recipe(self):
        r = parse_email('https://youtu.be/abcdefghijk (Bolo)')[0][0]
        r.update(
            name='Bolo\u200b de\u00a0cenoura\u2028fofinho',
            channel='\u200eCanal\u202f da Vó',
            ingredients=DIRTY,
            approved=True,
        )
        return r

    def test_word_xml_has_no_hidden_characters_from_an_old_saved_list(self):
        recipe = self.saved_recipe()
        before = copy.deepcopy(recipe)
        path = save_document(recipe, default_template(), '2026-12-05', self.root)
        xml = document_xml(path)
        self.assertEqual([f'U+{ord(c):04X}' for c in HIDDEN.findall(xml)], [])
        lowered = xml.lower()  # the built-in model writes sub-list headings in small letters
        for text in ('Massa:', '2 ovos', '1 xícara de açúcar', '3 colheres de óleo', '½ xícara de leite',
                     'Recheio:', '200 g de frango', 'Bolo de cenoura fofinho', 'Canal da Vó'):  # fmt: skip
            with self.subTest(text=text):
                self.assertIn(text.lower(), lowered)
        self.assertEqual(recipe, before, 'the saved recipe itself is left as it was')

    def test_template_text_and_emoji_stay_exactly_as_written(self):
        template = default_template()
        template['sections'][-1]['text'] = 'Criado com 💜 pela Elly 👩\u200d🍳  (dois espaços)'
        r = self.saved_recipe()
        path = save_document(r, template, '2026-12-05', self.root)
        xml = document_xml(path)
        self.assertIn('Criado com 💜 pela Elly 👩\u200d🍳  (dois espaços)', xml)

    def test_saved_names_still_fit_a_list_that_is_cleaned(self):
        # The names for {ingredientes_linha} are tied to the list; cleaning it must not orphan them.
        self.assertEqual(fingerprint(DIRTY), fingerprint('Massa:\n2 ovos\n1 xícara de açúcar\n'
                                                        '3 colheres de óleo\n½ xícara de leite\n'
                                                        'Recheio:\n200 g de frango'))  # fmt: skip
        self.assertEqual(fingerprint('2 ovos\n1 xícara'), fingerprint('2 ovos\n1 xícara'))


if __name__ == '__main__':
    unittest.main()
