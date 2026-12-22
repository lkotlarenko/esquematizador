"""Greetings and the seasonal themes: Natal, Ano Novo, Páscoa, Dia das Mães and Festa Junina.

Everything here uses the computer's real date (``today()``), never the day shown in the app,
so looking at another day's recipes never changes the greeting or the colours.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any


def today() -> date:
    """The real calendar date (one place, so tests can set it)."""
    return date.today()


def now() -> datetime:
    """The real clock time (one place, so tests can set it)."""
    return datetime.now()


def easter(year: int) -> date:
    """Easter Sunday (Gregorian calendar, anonymous algorithm)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


def mothers_day(year: int) -> date:
    """Brazil: the second Sunday of May."""
    first = date(year, 5, 1)
    first_sunday = first + timedelta(days=(6 - first.weekday()) % 7)
    return first_sunday + timedelta(days=7)


# key: name. The week decorates the window; the words of the greeting follow the exact day
# (``holiday_words`` and ``lead_up``).
SEASONS = {
    'natal': 'Natal',
    'ano_novo': 'Ano Novo',
    'pascoa': 'Páscoa',
    'maes': 'Dia das Mães',
    'junina': 'Festa Junina',
}


def season(day: date | None = None) -> str | None:
    """The special week ``day`` falls in (key of ``SEASONS``), or None."""
    day = day or today()
    if day.month == 12 and 18 <= day.day <= 26:
        return 'natal'
    if (day.month == 12 and day.day >= 27) or (day.month == 1 and day.day <= 3):
        return 'ano_novo'
    sunday = easter(day.year)
    if sunday - timedelta(days=7) <= day <= sunday + timedelta(days=1):
        return 'pascoa'
    mothers = mothers_day(day.year)
    if mothers - timedelta(days=6) <= day <= mothers:
        return 'maes'
    if day.month == 6 and 18 <= day.day <= 24:
        return 'junina'
    return None


def holiday_words(day: date) -> str:
    """The wish that fits exactly this day ("Feliz Natal" only on the 24th and the 25th), or ""."""
    if day.month == 12 and day.day in (24, 25):
        return 'Feliz Natal'
    if (day.month, day.day) in ((12, 31), (1, 1)):
        return 'Feliz Ano Novo'
    if day == easter(day.year):
        return 'Feliz Páscoa'
    if day == mothers_day(day.year):
        return 'Feliz Dia das Mães'
    if day.month == 6 and day.day in (23, 24):  # the eve (the night of the bonfires) and the day
        return 'Viva São João'
    if season(day) == 'junina':
        return 'Boa Festa Junina'  # a season of parties: right on any of its days
    return ''


def lead_up(day: date) -> str:
    """A few words said after the usual greeting while the special day hasn't come yet, or ""."""
    if holiday_words(day):
        return ''
    special = season(day)
    if special == 'natal' and day.day < 24:
        return 'Já em clima de Natal.'
    if special == 'ano_novo' and day.month == 12:
        return 'O ano novo já vem aí.'
    if special == 'pascoa' and day < easter(day.year):
        return 'A Páscoa está chegando.'
    if special == 'maes':
        return 'O Dia das Mães está chegando.'
    return ''  # the days after it: just the usual greeting


def first_name(text: str, limit: int = 30) -> str:
    """The first word of a name, tidy ("  ana maria " → "Ana")."""
    words = str(text or '').strip().split()
    if not words:
        return ''
    word = words[0][:limit]
    return word[:1].upper() + word[1:]


def display_name(settings: dict[Any, Any]) -> str:
    """What the greeting calls her: the first name of "Seu nome" (the same name that signs the
    recipes). Only ever read from her own settings."""
    return first_name(settings.get('author', ''))


def time_of_day(hour: int) -> str:
    """The greeting for the hour: "Bom dia", "Boa tarde" or "Boa noite"."""
    if 5 <= hour < 12:
        return 'Bom dia'
    if 12 <= hour < 18:
        return 'Boa tarde'
    return 'Boa noite'


def greeting(name: str = '', moment: datetime | None = None, day: date | None = None) -> str:
    """ "Boa noite, Ana!", or just "Boa noite!" when there is no name; on a holiday "Feliz Natal, Ana!",
    and in the days before it "Boa noite, Ana! Já em clima de Natal."."""
    day = day or (moment.date() if moment else today())
    moment = moment or now()
    words = holiday_words(day) or time_of_day(moment.hour)
    name = str(name or '').strip()
    hello = f'{words}, {name}!' if name else f'{words}!'
    return f'{hello} {soon}' if (soon := lead_up(day)) else hello
