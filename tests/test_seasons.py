"""Greetings and special weeks: real date only, warm words, tidy when there is no name."""

import unittest
from datetime import date, datetime, timedelta

from receitas.domain import seasons
from receitas.ui.theme import SEASON_PALETTES, palette_for, seasonal_palette


class Calendar(unittest.TestCase):
    def test_easter(self):
        for year, day in ((2025, date(2025, 4, 20)), (2026, date(2026, 4, 5)), (2027, date(2027, 3, 28))):
            self.assertEqual(seasons.easter(year), day)

    def test_mothers_day_is_the_second_sunday_of_may(self):
        self.assertEqual(seasons.mothers_day(2026), date(2026, 5, 10))
        self.assertEqual(seasons.mothers_day(2027), date(2027, 5, 9))

    def test_special_weeks(self):
        cases = {
            date(2026, 12, 17): None,
            date(2026, 12, 18): 'natal',
            date(2026, 12, 25): 'natal',
            date(2026, 12, 27): 'ano_novo',
            date(2027, 1, 1): 'ano_novo',
            date(2027, 1, 3): 'ano_novo',
            date(2027, 1, 4): None,
            date(2026, 3, 29): 'pascoa',  # Palm Sunday
            date(2026, 4, 6): 'pascoa',  # Easter Monday
            date(2026, 4, 7): None,
            date(2026, 5, 4): 'maes',
            date(2026, 5, 10): 'maes',
            date(2026, 5, 11): None,
            date(2026, 6, 18): 'junina',
            date(2026, 6, 24): 'junina',
            date(2026, 6, 25): None,
            date(2026, 9, 15): None,
        }
        for day, expected in cases.items():
            with self.subTest(day=day):
                self.assertEqual(seasons.season(day), expected)


class Greetings(unittest.TestCase):
    def test_time_of_day_with_and_without_a_name(self):
        night = datetime(2026, 9, 15, 21, 0)
        self.assertEqual(seasons.greeting('Ana', night), 'Boa noite, Ana!')
        self.assertEqual(seasons.greeting('', night), 'Boa noite!')
        self.assertEqual(seasons.greeting('  ', datetime(2026, 9, 15, 8)), 'Bom dia!')
        self.assertEqual(seasons.greeting('Ana', datetime(2026, 9, 15, 14)), 'Boa tarde, Ana!')

    def hello(self, month, day, year=2026, name='Ana', hour=9):
        return seasons.greeting(name, datetime(year, month, day, hour))

    def test_natal_only_on_the_24th_and_25th(self):
        for day in range(18, 24):  # the decorated week before it, the 22nd included
            with self.subTest(day=day):
                self.assertEqual(seasons.season(date(2026, 12, day)), 'natal')
                self.assertNotIn('Feliz Natal', self.hello(12, day))
                self.assertEqual(self.hello(12, day), 'Bom dia, Ana! Já em clima de Natal.')
        self.assertEqual(self.hello(12, 22, name='', hour=20), 'Boa noite! Já em clima de Natal.')
        for day in (24, 25):
            self.assertEqual(self.hello(12, day), 'Feliz Natal, Ana!')
        self.assertEqual(self.hello(12, 24, name=''), 'Feliz Natal!')
        self.assertEqual(self.hello(12, 26), 'Bom dia, Ana!')  # decorated still, but Natal is over
        self.assertEqual(self.hello(12, 17), 'Bom dia, Ana!')

    def test_ano_novo_only_on_the_31st_and_the_1st(self):
        for day in range(27, 31):
            self.assertEqual(self.hello(12, day), 'Bom dia, Ana! O ano novo já vem aí.')
        self.assertEqual(self.hello(12, 31), 'Feliz Ano Novo, Ana!')
        self.assertEqual(self.hello(1, 1, 2027), 'Feliz Ano Novo, Ana!')
        for day in (2, 3, 4):
            self.assertEqual(self.hello(1, day, 2027), 'Bom dia, Ana!')

    def around(self, sunday, before, words, wish):
        for ahead in range(1, before + 1):
            day = sunday - timedelta(days=ahead)
            self.assertEqual(self.hello(day.month, day.day, day.year), f'Bom dia, Ana! {words}', day)
        self.assertEqual(self.hello(sunday.month, sunday.day, sunday.year), wish)
        monday = sunday + timedelta(days=1)
        self.assertEqual(self.hello(monday.month, monday.day, monday.year), 'Bom dia, Ana!')

    def test_pascoa_only_on_the_sunday(self):
        for year in range(2025, 2041):
            self.around(seasons.easter(year), 7, 'A Páscoa está chegando.', 'Feliz Páscoa, Ana!')

    def test_dia_das_maes_only_on_the_sunday(self):
        for year in range(2025, 2041):
            self.around(
                seasons.mothers_day(year), 6, 'O Dia das Mães está chegando.', 'Feliz Dia das Mães, Ana!'
            )

    def test_festa_junina_fits_any_of_its_days(self):
        for day in range(18, 23):
            self.assertEqual(self.hello(6, day), 'Boa Festa Junina, Ana!')
        for day in (23, 24):
            self.assertEqual(self.hello(6, day), 'Viva São João, Ana!')
        for day in (17, 25):
            self.assertEqual(self.hello(6, day), 'Bom dia, Ana!')

    def test_a_wish_is_said_only_inside_its_own_week_all_year_round(self):
        for year in range(2025, 2036):
            day, wishes = date(year, 1, 1), 0
            while day.year == year:
                words, soon = seasons.holiday_words(day), seasons.lead_up(day)
                wishes += words.startswith('Feliz')
                self.assertFalse(words and soon, day)
                if words or soon:
                    self.assertIsNotNone(seasons.season(day), day)
                day += timedelta(days=1)
            self.assertEqual(wishes, 6, year)  # 1 jan, Páscoa, Mães, 24, 25 and 31 dec

    def test_name_comes_only_from_her_settings(self):
        # One name: the first name of "Seu nome" (an old separate greeting name is ignored).
        self.assertEqual(seasons.display_name({'nickname': 'Outra', 'author': 'Maria Silva'}), 'Maria')
        self.assertEqual(seasons.display_name({'author': 'maria silva'}), 'Maria')
        self.assertEqual(seasons.display_name({'author': ''}), '')
        self.assertEqual(seasons.display_name({}), '')


class Palettes(unittest.TestCase):
    def test_only_accents_change_and_status_colours_stay(self):
        for dark in (False, True):
            base = palette_for(dark)
            for key in SEASON_PALETTES:
                c = seasonal_palette(base, key, dark)
                self.assertNotEqual(c['accent'], base['accent'])
                for status in ('ready_ink', 'look_ink', 'attention_ink', 'ink', 'bg', 'surface'):
                    self.assertEqual(c[status], base[status])
        self.assertEqual(seasonal_palette(palette_for(False), None, False), palette_for(False))

    def test_text_stays_readable(self):
        def lum(h):
            rgb = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
            rgb = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in rgb]
            return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]

        def ratio(a, b):
            hi, lo = sorted((lum(a), lum(b)), reverse=True)
            return (hi + 0.05) / (lo + 0.05)

        for key in SEASON_PALETTES:
            light = seasonal_palette(palette_for(False), key, False)
            dark = seasonal_palette(palette_for(True), key, True)
            self.assertGreaterEqual(ratio(light['accent'], light['surface']), 4.5, key)
            self.assertGreaterEqual(ratio(light['accent'], light['accent_ink']), 4.5, key)
            self.assertGreaterEqual(ratio(dark['accent'], dark['surface']), 4.5, key)
            self.assertGreaterEqual(ratio(dark['accent'], dark['accent_ink']), 4.5, key)


if __name__ == '__main__':
    unittest.main()
