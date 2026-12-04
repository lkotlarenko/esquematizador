"""The small Portuguese helpers: '1 receita', '3 receitas'."""

import unittest

from receitas.domain.text import plain, plural, word


class TextTests(unittest.TestCase):
    def test_plural(self):
        self.assertEqual(plural(1, 'receita'), '1 receita')
        self.assertEqual(plural(0, 'receita'), '0 receitas')
        self.assertEqual(plural(3, 'variável', 'variáveis'), '3 variáveis')
        self.assertEqual(word(2, 'precisa', 'precisam'), 'precisam')
        self.assertEqual(word(1, 'precisa', 'precisam'), 'precisa')

    def test_plain(self):
        self.assertEqual(plain('Açúcar'), 'acucar')


if __name__ == '__main__':
    unittest.main()
