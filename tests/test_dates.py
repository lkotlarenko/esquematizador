"""{data} is the day chosen in the app (recipes prepared for tomorrow say tomorrow), and Estatísticas
can count each recipe on its own day or on the day its document was really made."""

import unittest
from datetime import date

from receitas.documents.template import SAMPLE_RECIPE, render_text
from receitas.documents.templates import default_template, plain
from receitas.domain import stats


def template(*lines):
    data = default_template()
    data['sections'] = [plain('text', line) for line in lines]
    return data


def row(name, created=''):
    return {'name': name, 'channel': 'Canal', 'ingredients': '2 ovos', 'status': 'saved', 'created': created}


class DataWildcardTests(unittest.TestCase):
    def test_the_chosen_day_is_printed(self):
        text = render_text(SAMPLE_RECIPE, template('Para {data}', '{ingredientes}'), '2026-12-05')
        self.assertTrue(text.startswith('Para 05/12/2026'))


class StatsDateTests(unittest.TestCase):
    DAYS = {
        '2026-12-05': [row('Bolo para amanhã', '2026-12-04T21:10:00'), row('Torta', '2026-12-05T09:00:00')],
        '2026-11-20': [row('Antiga')],  # made before 3.16: no creation date
    }

    def test_recipe_day_versus_made_day(self):
        today = date(2026, 12, 4)
        by_recipe = stats.summarize(self.DAYS, 'all', today, by='recipe')
        self.assertEqual(by_recipe['recipes'], 3)
        self.assertEqual(by_recipe['ahead'], 1)  # the cake was prepared the evening before
        week = stats.summarize(self.DAYS, 'week', date(2026, 12, 4), by='made')
        self.assertEqual(week['recipes'], 1)  # only the cake was really made by today
        week_recipe = stats.summarize(self.DAYS, 'week', date(2026, 12, 4), by='recipe')
        self.assertEqual(week_recipe['recipes'], 0)  # its day (tomorrow) hasn't come yet
        self.assertEqual(stats.made_day(row('x'), '2026-11-20'), '2026-11-20')
        self.assertEqual(stats.made_day(row('x', 'lixo'), '2026-11-20'), '2026-11-20')

    def test_index_keeps_the_creation_date(self):
        from receitas.storage.index import summary_row

        self.assertEqual(
            summary_row({'id': 'abcdefghijk', 'created': '2026-12-04T21:10:00'})['created'],
            '2026-12-04T21:10:00',
        )


if __name__ == '__main__':
    unittest.main()
