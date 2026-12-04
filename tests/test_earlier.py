"""'Você já fez esta receita': finding documents made on earlier days, and how they are opened."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from receitas.domain.earlier import active, notice, short_date
from receitas.domain.review import LOOK, READY, card_state
from receitas.storage.earlier import find_earlier, open_target


def write_day(home, iso, rows):
    folder = Path(home) / 'days'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f'{iso}.json').write_text(json.dumps(rows), encoding='utf-8')


class FindEarlierTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)

    def test_finds_the_newest_day_with_a_document(self):
        write_day(self.home, '2026-01-02', [{'id': 'abcdefghijk', 'name': 'Bolo', 'file': 'a.docx'}])
        write_day(
            self.home, '2026-02-02', [{'id': 'abcdefghijk', 'name': 'Bolo', 'uploaded': 'https://drive/x'}]
        )
        write_day(self.home, '2026-03-02', [{'id': 'abcdefghijk', 'name': 'Bolo'}])  # never made
        found = find_earlier(self.home, ['abcdefghijk', 'zzzzzzzzzzz'], skip_day='2026-04-01')
        self.assertEqual(list(found), ['abcdefghijk'])
        self.assertEqual(found['abcdefghijk']['day'], '2026-02-02')  # a document wins over waiting
        self.assertEqual(found['abcdefghijk']['kind'], 'made')
        self.assertEqual(found['abcdefghijk']['uploaded'], 'https://drive/x')

    def test_a_recipe_still_waiting_on_another_day(self):
        write_day(self.home, '2026-03-01', [{'id': 'abcdefghijk', 'name': 'Bolo'}])
        write_day(self.home, '2026-03-02', [{'id': 'abcdefghijk', 'name': 'Bolo de novo'}])
        found = find_earlier(self.home, ['abcdefghijk'], skip_day='2026-04-01')
        self.assertEqual(
            found['abcdefghijk'], {'day': '2026-03-02', 'name': 'Bolo de novo', 'kind': 'waiting'}
        )
        self.assertEqual(
            notice(found['abcdefghijk']), 'Esta receita também está na lista de 02/03, ainda sem documento.'
        )

    def test_made_on_an_older_day_wins_over_waiting(self):
        write_day(self.home, '2026-01-02', [{'id': 'abcdefghijk', 'name': 'Bolo', 'file': 'a.docx'}])
        write_day(self.home, '2026-03-02', [{'id': 'abcdefghijk', 'name': 'Bolo'}])
        found = find_earlier(self.home, ['abcdefghijk'], skip_day='2026-04-01')
        self.assertEqual(found['abcdefghijk']['kind'], 'made')
        self.assertEqual(found['abcdefghijk']['day'], '2026-01-02')

    def test_today_itself_is_not_earlier(self):
        write_day(self.home, '2026-04-01', [{'id': 'abcdefghijk', 'file': 'a.docx'}])
        self.assertEqual(find_earlier(self.home, ['abcdefghijk'], skip_day='2026-04-01'), {})

    def test_no_history_at_all(self):
        self.assertEqual(find_earlier(self.home, ['abcdefghijk'], skip_day='2026-04-01'), {})


class OpenTargetTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)

    def test_local_file_first(self):
        doc = self.dir / 'Bolo.docx'
        doc.write_bytes(b'x')
        self.assertEqual(open_target({'file': str(doc), 'uploaded': 'https://d/x'}), ('file', str(doc)))

    def test_then_the_drive_link(self):
        gone = self.dir / 'sumiu' / 'Bolo.docx'
        self.assertEqual(open_target({'file': str(gone), 'uploaded': 'https://d/x'}), ('link', 'https://d/x'))

    def test_then_the_copy_in_the_drive_folder(self):
        copy = self.dir / 'Drive' / 'Bolo.docx'
        copy.parent.mkdir()
        copy.write_bytes(b'x')
        self.assertEqual(open_target({'file': '', 'uploaded': str(copy)}), ('file', str(copy)))

    def test_then_the_folder_it_was_in(self):
        moved = self.dir / 'Bolo.docx'  # the file is gone, the folder is still there
        self.assertEqual(open_target({'file': str(moved), 'day': '2026-01-02'}), ('folder', str(self.dir)))

    def test_finally_that_days_list(self):
        self.assertEqual(
            open_target({'file': str(self.dir / 'x' / 'y' / 'Bolo.docx'), 'day': '2026-01-02'}),
            ('day', '2026-01-02'),
        )
        self.assertEqual(open_target({'file': 'Bolo.docx', 'day': '2026-01-02'}), ('day', '2026-01-02'))


class CardTests(unittest.TestCase):
    def row(self, **extra):
        base = {'id': 'abcdefghijk', 'status': 'grounded', 'ingredients': '2 ovos', 'channel': 'Canal'}
        return dict(base, **extra)

    def test_card_says_it_was_made_before(self):
        row = self.row(earlier={'day': f'{date.today().year}-03-12', 'file': 'a.docx'})
        state = card_state(row)
        self.assertEqual(state.kind, LOOK)
        self.assertIn('Você já fez esta receita em 12/03.', state.explanation)

    def test_after_choosing_the_card_is_as_usual(self):
        for row in (
            self.row(earlier={'day': '2026-03-12', 'ignored': True}),
            self.row(earlier={'day': '2026-03-12'}, approved=True),
            self.row(earlier={'day': '2026-03-12'}, approved=True, file='b.docx'),
        ):
            self.assertIsNone(active(row))
        self.assertEqual(card_state(self.row(earlier={'day': '2026-03-12'}, approved=True)).kind, READY)

    def test_while_reading_the_card_says_so(self):
        state = card_state(self.row(status='processing', earlier={'day': '2026-03-12'}))
        self.assertNotIn('já fez', state.explanation)

    def test_dates_and_sentence(self):
        self.assertEqual(short_date('2020-03-12'), '12/03/2020')
        self.assertEqual(short_date('não é data'), 'não é data')
        self.assertTrue(notice({'day': '2020-03-12'}).startswith('Você já fez esta receita'))


if __name__ == '__main__':
    unittest.main()
