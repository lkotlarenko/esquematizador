"""Procurar receitas: across days, without accents, this week by default."""

import json
import tempfile
import unittest
from pathlib import Path

from receitas.storage.search import plain, search_days


def day(home, iso, *rows):
    folder = Path(home) / 'days'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f'{iso}.json').write_text(json.dumps(list(rows), ensure_ascii=False), encoding='utf-8')


def row(vid, name, channel='Canal', ingredients=''):
    return {'id': vid, 'name': name, 'channel': channel, 'ingredients': ingredients}


class Search(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = t.name
        day(self.home, '2026-11-30', row('a1', 'Bolo de Fubá', ingredients='2 ovos\naçúcar'))
        day(self.home, '2026-11-25', row('b1', 'Pão de queijo', 'Cozinha Mineira'))
        day(self.home, '2026-10-01', row('c1', 'Bolo de cenoura'), row('c2', 'Torta'))

    def test_accents_and_case_do_not_matter(self):
        self.assertEqual(plain('Fubá AÇÚCAR'), 'fuba acucar')
        found = search_days(self.home, 'acucar', today='2026-11-30')
        self.assertEqual([r['id'] for _, r in found], ['a1'])

    def test_every_word_must_match_and_newest_first(self):
        found = search_days(self.home, 'bolo', today='2026-11-30')
        self.assertEqual([(iso, r['id']) for iso, r in found], [('2026-11-30', 'a1'), ('2026-10-01', 'c1')])
        self.assertEqual(search_days(self.home, 'bolo cenoura', today='2026-11-30')[0][1]['id'], 'c1')
        self.assertEqual([r['id'] for _, r in search_days(self.home, 'mineira')], ['b1'])

    def test_empty_query_is_this_week(self):
        found = search_days(self.home, '', today='2026-11-30')
        self.assertEqual([r['id'] for _, r in found], ['a1', 'b1'])

    def test_damaged_and_odd_files_are_skipped(self):
        folder = Path(self.home) / 'days'
        (folder / '2026-11-29.json').write_text('{quebrado', encoding='utf-8')
        (folder / 'anotacao.json').write_text('[]', encoding='utf-8')
        (folder / '2026-11-28.json').write_text('[1, {"name": "sem id"}]', encoding='utf-8')
        self.assertEqual(len(search_days(self.home, 'bolo', today='2026-11-30')), 2)
        self.assertEqual(search_days(Path(self.home) / 'nada', 'bolo'), [])

    def test_limit(self):
        day(self.home, '2026-11-20', *[row(f'x{i}', 'Bolo') for i in range(30)])
        self.assertEqual(len(search_days(self.home, 'bolo', limit=10)), 10)


if __name__ == '__main__':
    unittest.main()
