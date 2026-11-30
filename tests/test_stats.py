"""Statistics: conservative time saved, dish words without filler, periods and old history."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from receitas.domain import stats
from receitas.domain.parsing import parse_email
from receitas.storage.recovery import clean_row
from receitas.storage.search import all_days


def row(n=8, speech=False, metrics=None, **extra):
    r = parse_email('https://youtu.be/Abc123xyz_0')[0][0]
    r.update(
        status='grounded',
        ingredients='\n'.join(f'item {i}' for i in range(n)),
        source_kind='transcript' if speech else 'description',
    )
    r.update(extra)
    if metrics is not None:
        r['metrics'] = metrics
    return r


class TimeSaved(unittest.TestCase):
    def test_written_list_estimate_is_conservative(self):
        # 0.5 open + 1.5 Word + 0.25 read + 8 × 0.1 typing = 3.05 min by hand
        self.assertAlmostEqual(stats.manual_minutes('description', 8), 3.05)
        # minus 0.5 review and 6 s of the app
        saved = stats.saved_minutes(row(metrics={'source': 'description', 'ingredients': 8, 'seconds': 6}))
        self.assertAlmostEqual(saved, 3.05 - 0.5 - 0.1)

    def test_speech_takes_longer_by_hand(self):
        self.assertGreater(stats.manual_minutes('speech', 8), stats.manual_minutes('description', 8) + 2)

    def test_old_recipes_without_metrics_still_count(self):
        self.assertAlmostEqual(stats.saved_minutes(row(7, speech=True)), 0.5 + 1.5 + 3 + 7 * 0.15 - 0.5)

    def test_never_negative_and_empty_lists_save_nothing(self):
        slow = row(1, metrics={'source': 'description', 'ingredients': 1, 'seconds': 900})
        self.assertEqual(stats.saved_minutes(slow), 0.0)
        self.assertEqual(stats.saved_minutes(row(0)), 0.0)

    def test_metrics_from_a_finished_row(self):
        m = stats.metrics_for(row(5, speech=True), 12.345)
        self.assertEqual(m, {'source': 'speech', 'ingredients': 5, 'seconds': 12.3})

    def test_plain_portuguese_durations(self):
        self.assertEqual(stats.format_minutes(18.4), 'cerca de 18 minutos')
        self.assertEqual(stats.format_minutes(1), 'cerca de 1 minuto')
        self.assertEqual(stats.format_minutes(70), 'cerca de 1 hora e 10 minutos')
        self.assertEqual(stats.format_minutes(120), 'cerca de 2 horas')
        self.assertEqual(stats.format_minutes(0.2), 'menos de 1 minuto')
        self.assertEqual(stats.short_minutes(95), '1 h 35 min')
        self.assertEqual(stats.short_minutes(120), '2 h')
        self.assertEqual(stats.short_minutes(7.6), '8 min')

    def test_summary_card_line(self):
        from receitas.ui.summary import time_saved

        fresh = [
            row(10, metrics={'source': 'description', 'ingredients': 10, 'seconds': 5}) for _ in range(6)
        ]
        self.assertEqual(time_saved(fresh), 'Você economizou cerca de 16 minutos nesta lista.')
        failed = row(10, metrics={'source': 'description', 'ingredients': 10, 'seconds': 5}, status='error')
        self.assertEqual(time_saved([failed]), '')
        self.assertEqual(time_saved([row(10)]), '')  # nothing read in this batch


class Words(unittest.TestCase):
    def test_filler_words_are_left_out(self):
        words = stats.dish_words(
            'Bolo de Cenoura MAIS FOFINHO com Cobertura de Chocolate | Receita Fácil e Rápida'
        )
        self.assertEqual(words, ['bolo', 'cenoura', 'cobertura', 'chocolate'])

    def test_stopwords_without_accents_and_numbers(self):
        self.assertEqual(
            stats.dish_words('RECEITA facil pra fazer em 5 minutos: pão de queijo'), ['pão', 'queijo']
        )
        for word in ('de', 'da', 'do', 'com', 'e', 'para', 'receita', 'modo'):
            self.assertIn(word, stats.STOPWORDS)


class Periods(unittest.TestCase):
    TODAY = date(2026, 11, 30)  # a Monday

    def days(self):
        return {
            '2026-11-30': [row(channel='Canal A', name='Bolo de cenoura')],
            '2026-11-29': [row(channel='Canal B', name='Frango assado', speech=True)],
            '2026-11-02': [row(channel='Canal A', name='Bolo de fubá')],
            '2026-03-10': [row(channel='Canal A', name='Pudim')],
            '2025-12-25': [row(channel='Canal C', name='Bolo de Natal')],
            'not-a-day': [row()],
        }

    def test_period_starts(self):
        self.assertEqual(stats.period_start('week', self.TODAY), date(2026, 11, 30))
        self.assertEqual(stats.period_start('month', self.TODAY), date(2026, 11, 1))
        self.assertEqual(stats.period_start('year', self.TODAY), date(2026, 1, 1))
        self.assertEqual(stats.period_start('all', self.TODAY), date.min)

    def test_counts_per_period(self):
        counts = {p: stats.summarize(self.days(), p, self.TODAY)['recipes'] for p, _ in stats.PERIODS}
        self.assertEqual(counts, {'week': 1, 'month': 3, 'year': 4, 'all': 5})

    def test_totals_channels_and_words(self):
        s = stats.summarize(self.days(), 'all', self.TODAY)
        self.assertEqual((s['description'], s['speech'], s['days']), (4, 1, 5))
        self.assertEqual(s['channels'][0], ('Canal A', 3))
        self.assertEqual(s['words'][0], ('bolo', 3))
        self.assertGreater(s['saved_minutes'], 0)

    def test_pending_and_failed_recipes_do_not_count(self):
        days = {'2026-11-30': [row(status='pending'), row(0, status='error'), row()]}
        self.assertEqual(stats.summarize(days, 'all', self.TODAY)['recipes'], 1)

    def test_empty_history(self):
        s = stats.summarize({}, 'month', self.TODAY)
        self.assertEqual((s['recipes'], s['saved_minutes'], s['channels'], s['words']), (0, 0.0, [], []))


class Storage(unittest.TestCase):
    def test_valid_metrics_survive_loading(self):
        r = row(metrics={'source': 'speech', 'ingredients': 4, 'seconds': 9})
        self.assertEqual(
            clean_row(r, set())['metrics'], {'source': 'speech', 'ingredients': 4, 'seconds': 9.0}
        )

    def test_damaged_metrics_are_dropped_not_the_recipe(self):
        for bad in (
            'x',
            {'source': 'tv'},
            {'source': 'speech', 'ingredients': -1, 'seconds': 1},
            {'source': 'speech', 'ingredients': 2, 'seconds': 'slow'},
            {'source': 'speech', 'ingredients': True, 'seconds': 1},
        ):
            with self.subTest(bad=bad):
                loaded = clean_row(row(metrics=bad), set())
                self.assertNotIn('metrics', loaded)
                self.assertEqual(loaded['status'], 'grounded')

    def test_history_before_this_version_loads_unchanged(self):
        self.assertNotIn('metrics', clean_row(row(), set()))

    def test_all_days_reads_every_day_and_skips_damaged_files(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / 'days'
            folder.mkdir()
            (folder / '2026-11-30.json').write_text(json.dumps([row()]), encoding='utf-8')
            (folder / '2026-11-29.json').write_text('{broken', encoding='utf-8')
            (folder / 'notes.json').write_text('[]', encoding='utf-8')
            (folder / '2025-01-01.json').write_text(json.dumps([row(), 'junk']), encoding='utf-8')
            days = all_days(d)
            self.assertEqual(sorted(days), ['2025-01-01', '2026-11-30'])
            self.assertEqual(len(days['2025-01-01']), 1)
        self.assertEqual(all_days(Path(d) / 'missing'), {})


if __name__ == '__main__':
    unittest.main()
