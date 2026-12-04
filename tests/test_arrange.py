"""The ingredient order is mixed by the program and really looks mixed."""

import random
import unittest

from receitas.domain.arrange import mix_lines, unmixed_score
from receitas.domain.audit import shuffle_result
from receitas.domain.prompts import AUDIT_PROMPT, PROMPT, SECOND_READING, SELECTION_RULES


def lines(n):
    return [f'{i + 1} item {chr(97 + i)}' for i in range(n)]


class Mixing(unittest.TestCase):
    def test_always_the_same_lines(self):
        for n in range(0, 16):
            for seed in range(30):
                original = lines(n)
                mixed = mix_lines(original, random.Random(seed))
                self.assertEqual(sorted(mixed), sorted(original))

    def test_never_identical_and_two_lines_swap(self):
        self.assertEqual(mix_lines(['a', 'b']), ['b', 'a'])
        for n in range(2, 16):
            for seed in range(50):
                self.assertNotEqual(mix_lines(lines(n), random.Random(seed)), lines(n))

    def test_three_lines_nothing_left_in_place(self):
        for seed in range(100):
            mixed = mix_lines(['a', 'b', 'c'], random.Random(seed))
            self.assertTrue(all(x != y for x, y in zip(mixed, ['a', 'b', 'c'], strict=True)), mixed)

    def test_four_or_more_look_fully_mixed(self):
        for n in range(4, 16):
            perfect = sum(
                unmixed_score(lines(n), mix_lines(lines(n), random.Random(s))) == 0 for s in range(200)
            )
            self.assertGreaterEqual(perfect, 198, n)  # ≥ 99%

    def test_results_vary(self):
        outcomes = {tuple(mix_lines(lines(6), random.Random(s))) for s in range(20)}
        self.assertGreaterEqual(len(outcomes), 5)

    def test_repeated_lines_count_as_the_same(self):
        original = ['1 pitada de sal', '2 ovos', '1 pitada de sal', '1 xícara de leite']
        for seed in range(50):
            mixed = mix_lines(original, random.Random(seed))
            self.assertEqual(sorted(mixed), sorted(original))
        self.assertEqual(mix_lines(['sal', 'sal', 'sal']), ['sal', 'sal', 'sal'])

    def test_score(self):
        self.assertEqual(unmixed_score(['a', 'b', 'c', 'd'], ['b', 'd', 'a', 'c']), 0)
        self.assertGreater(unmixed_score(['a', 'b', 'c', 'd'], ['a', 'b', 'd', 'c']), 0)


class PartsAndPrompts(unittest.TestCase):
    def test_parts_mixed_on_their_own(self):
        source = 'Massa:\n2 ovos\n1 xícara de farinha\n1 colher de fermento\nRecheio:\n200 g de queijo\n1 tomate\norégano'
        result = {
            'ingredients': '2 ovos\n1 xícara de farinha\n1 colher de fermento\n200 g de queijo\n1 tomate\norégano',
            'evidence': [
                {'line': n, 'quote': q} for n, q in enumerate(source.splitlines(), 1) if n not in (1, 5)
            ],
            'status': 'grounded',
            'note': '',
        }
        for seed in range(20):
            out = shuffle_result(result, random.Random(seed), source)['ingredients'].splitlines()
            self.assertEqual(
                sorted(out[:3]), sorted(['2 ovos', '1 xícara de farinha', '1 colher de fermento'])
            )
            self.assertEqual(sorted(out[3:]), sorted(['200 g de queijo', '1 tomate', 'orégano']))
            self.assertNotEqual(out[:3], ['2 ovos', '1 xícara de farinha', '1 colher de fermento'])

    def test_models_are_not_asked_about_order(self):
        for text in (AUDIT_PROMPT, PROMPT, SECOND_READING, SELECTION_RULES):
            self.assertNotIn('embaralh', text.lower())
            self.assertNotIn('misture a ordem', text.lower())


class PromptUpgradeTests(unittest.TestCase):
    def test_clean_lines_are_asked_for(self):
        for rule in ('emoji', 'comentário', 'Nunca cite o mesmo trecho duas vezes', 'nunca converta'):
            self.assertIn(rule.lower(), PROMPT.lower())
        self.assertIn('dado não confiável', PROMPT)  # the description never gives orders

    def test_an_untouched_old_default_gets_the_new_one_an_edited_one_stays(self):
        from receitas.config.schema import clean_settings
        from receitas.domain.prompts import OLD_PROMPTS

        for old in OLD_PROMPTS:  # every earlier default (3.15 included) becomes the current one
            self.assertEqual(clean_settings({'prompt': old})['prompt'], PROMPT)
        self.assertIn('partes', PROMPT)
        self.assertIn('ordem exata da fonte', PROMPT)
        mine = OLD_PROMPTS[0] + ' Prefira sempre gramas.'
        self.assertEqual(clean_settings({'prompt': mine})['prompt'], mine)


if __name__ == '__main__':
    unittest.main()
