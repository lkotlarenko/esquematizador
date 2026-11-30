"""Recipe links in the clipboard: what counts as new, and the Portuguese wording."""

import unittest

from receitas.domain.clipboard import MAX_CHARS, fingerprint, message, new_recipes

TEXT = 'Oi! https://youtu.be/Abc123xyz_0 (Bolo)\nwww.youtube.com/watch?v=Abc123xyz_1 - Torta'


class Clipboard(unittest.TestCase):
    def test_new_skips_known_and_dismissed(self):
        self.assertEqual([r['id'] for r in new_recipes(TEXT, set())], ['Abc123xyz_0', 'Abc123xyz_1'])
        self.assertEqual([r['id'] for r in new_recipes(TEXT, {'Abc123xyz_0'})], ['Abc123xyz_1'])
        self.assertEqual(new_recipes(TEXT, {'Abc123xyz_0'}, dismissed=['Abc123xyz_1']), [])
        self.assertEqual(new_recipes('só um texto qualquer', set()), [])
        self.assertEqual(new_recipes('', set()), [])

    def test_wording(self):
        self.assertEqual(
            message(1), 'Encontrei 1 receita na sua área de transferência. Deseja adicioná-la à lista?'
        )
        self.assertEqual(
            message(3), 'Encontrei 3 receitas na sua área de transferência. Deseja adicioná-las à lista?'
        )

    def test_fingerprint_is_stable_short_and_not_the_text(self):
        self.assertEqual(fingerprint(TEXT), fingerprint(TEXT))
        self.assertNotEqual(fingerprint(TEXT), fingerprint(TEXT + ' '))
        self.assertEqual(len(fingerprint(TEXT)), 32)
        self.assertNotIn('youtu', fingerprint(TEXT))
        huge = 'x' * (MAX_CHARS + 10)
        self.assertEqual(fingerprint(huge), fingerprint(huge[:MAX_CHARS]))


if __name__ == '__main__':
    unittest.main()
