"""Local, private statistics: how many recipes, from where, and a conservative time-saved estimate.

Nothing leaves the computer. Each processed recipe keeps a tiny ``metrics`` record in its day's
history (source, ingredient count, how long the app took). Older recipes without it still count,
with the same estimate and no app time.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta
from typing import Any

from receitas.domain.text import plain, plural

# Minutes it takes to do one recipe by hand (deliberately on the low side):
OPEN_VIDEO = 0.5  # open the link, find the recipe, check the channel
WORD_DOCUMENT = 1.5  # new document, title, link, channel, headings, formatting
READ_LIST = 0.25  # read a written list in the description
TYPE_LINE = 0.1  # type one ingredient line (~6 seconds)
LISTEN = 3.0  # scrub through a video to hear the ingredients
TYPE_SPOKEN_LINE = 0.15  # write down a spoken ingredient (pause, rewind, type)
REVIEW = 0.5  # she still checks each list in the app: not counted as saved

PERIODS = (
    ('week', 'Esta semana'),
    ('month', 'Este mês'),
    ('year', 'Este ano'),
    ('all', 'Todo o período'),
)

STOPWORDS = set(
    """
    a o as os um uma uns umas de da do das dos em na no nas nos com sem para pra por pelo pela e ou que se
    ao aos à às mais muito muita bem tão já ainda como faz fazer feito feita fácil facil rápido rapido simples
    receita receitas modo preparo jeito melhor perfeito perfeita delicioso deliciosa gostoso gostosa incrível
    incrivel top super mega vídeo video aprenda veja passo caseiro caseira casa hoje dia ingrediente
    ingredientes só so apenas sua seu suas seus meu minha você voce vocês voces tudo todo toda nunca sempre
    minutos min shorts ep parte novo nova vai vem fica ficou the and of with
    cremoso cremosa fofinho fofinha fofo fofa macio macia molhadinho molhadinha sequinho sequinha
    econômico econômica economico economica barato barata maravilhoso maravilhosa especial
    rápida rapida rápidos rapidos rápidas rapidas fáceis faceis práticos praticos prático pratico prática pratica
    """.split()
)


def is_speech(row: dict[str, Any]) -> bool:
    """True when the list came from the video's speech or captions."""
    return row.get('source_kind') == 'transcript'


def ingredient_count(row: dict[str, Any]) -> int:
    """How many ingredient lines a recipe has."""
    return sum(1 for line in str(row.get('ingredients', '')).splitlines() if line.strip())


def manual_minutes(source: str, ingredients: int) -> float:
    """How long doing one recipe by hand would take, in minutes (conservative)."""
    if source == 'speech':
        reading = LISTEN + TYPE_SPOKEN_LINE * ingredients
    else:
        reading = READ_LIST + TYPE_LINE * ingredients
    return OPEN_VIDEO + WORD_DOCUMENT + reading


def saved_minutes(row: dict[str, Any]) -> float:
    """Minutes saved on one recipe: manual time minus her review and the app's own time."""
    if not str(row.get('ingredients', '')).strip():
        return 0.0
    metrics = clean_metrics(row.get('metrics')) or {}
    source = metrics.get('source') or ('speech' if is_speech(row) else 'description')
    count = metrics.get('ingredients') or ingredient_count(row)
    app = float(metrics.get('seconds') or 0) / 60
    return max(0.0, manual_minutes(source, count) - REVIEW - app)


def metrics_for(row: dict[str, Any], seconds: float) -> dict[str, Any]:
    """The record kept with a finished recipe for the statistics (source, size, app time)."""
    return {
        'source': 'speech' if is_speech(row) else 'description',
        'ingredients': ingredient_count(row),
        'seconds': round(float(seconds), 1),
    }


def clean_metrics(value: object) -> dict[str, Any] | None:
    """A saved ``metrics`` record, or None when it is missing or damaged (the recipe still loads)."""
    if not isinstance(value, dict):
        return None
    source, count, seconds = value.get('source'), value.get('ingredients'), value.get('seconds')
    # bool is an int to Python; a true/false here is damage, not a number.
    if source not in ('description', 'speech') or not isinstance(count, int) or isinstance(count, bool):
        return None
    if count < 0:
        return None
    if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) or not 0 <= seconds < 86400:
        return None
    return {'source': source, 'ingredients': count, 'seconds': float(seconds)}


def format_minutes(minutes: float) -> str:
    """Plain Portuguese: "cerca de 18 minutos", "cerca de 2 horas e 10 minutos"."""
    minutes = int(round(minutes))
    if minutes < 1:
        return 'menos de 1 minuto'
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f'cerca de {plural(rest, "minuto")}'
    text = f'cerca de {plural(hours, "hora")}'
    if rest:
        text += f' e {plural(rest, "minuto")}'
    return text


def short_minutes(minutes: float) -> str:
    """Compact form for a big number: "18 min", "2 h 10 min"."""
    minutes = max(0, int(round(minutes)))
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f'{rest} min'
    return f'{hours} h {rest} min' if rest else f'{hours} h'


def period_start(period: str, today: date) -> date:
    """First day of the period shown in Estatísticas (week, month, year or all time)."""
    if period == 'week':
        return today - timedelta(days=today.weekday())  # Monday
    if period == 'month':
        return today.replace(day=1)
    if period == 'year':
        return today.replace(month=1, day=1)
    return date.min


_STOP_PLAIN = {plain(w) for w in STOPWORDS}


def dish_words(title: str | None) -> list[str]:
    """Meaningful words of a recipe name ("bolo", "frango", "chocolate"), without filler."""
    words = re.findall(r'[^\W\d_]{3,}', str(title or '').casefold())
    return [w for w in words if plain(w) not in _STOP_PLAIN]


def counted(row: dict[str, Any]) -> bool:
    """Recipes that went through the app's reading (pending or failed ones don't count)."""
    return bool(str(row.get('ingredients', '')).strip()) and row.get('status') not in (
        'pending',
        'processing',
    )


BY_CHOICES = (('recipe', 'Data da receita'), ('made', 'Data em que criei'))


def made_day(row: dict[str, Any], iso: str) -> str:
    """The day the document was really created (3.16 on), else the recipe's own day."""
    created = str(row.get('created') or '')[:10]
    try:
        date.fromisoformat(created)
    except ValueError:
        return iso
    return created


def summarize(
    days: dict[Any, Any], period: str = 'all', today: date | None = None, by: str = 'recipe'
) -> dict[str, Any]:
    """``days``: {iso: [rows]}. Totals for the period, ready for the Estatísticas screen.

    ``by``: ``'recipe'`` counts each recipe on the day it was prepared for (the day chosen in the
    app); ``'made'`` on the day its document was actually created. ``ahead`` counts the recipes in
    the period that were made before their day (prepared in advance).
    """
    today = today or date.today()
    start = period_start(period, today)
    ahead = 0
    totals = {'description': 0, 'speech': 0}
    saved = 0.0
    channels: Counter[str] = Counter()
    words: Counter[str] = Counter()
    active: set[str] = set()
    for iso, rows in days.items():
        try:
            date.fromisoformat(iso)
        except ValueError:
            continue
        for row in rows:
            if not isinstance(row, dict) or not counted(row):
                continue
            made = made_day(row, iso)
            day = date.fromisoformat(made if by == 'made' else iso)
            if day < start or (period != 'all' and day > today):
                continue  # a week, month or year ends today; "todo o período" also shows days ahead
            if made < iso:
                ahead += 1
            totals['speech' if is_speech(row) else 'description'] += 1
            saved += saved_minutes(row)
            active.add(iso)
            if row.get('channel'):
                channels[row['channel'].strip()] += 1
            words.update(dish_words(row.get('name') or row.get('video_title')))
    return {
        'recipes': totals['description'] + totals['speech'],
        'description': totals['description'],
        'speech': totals['speech'],
        'saved_minutes': saved,
        'days': len(active),
        'channels': channels.most_common(8),
        'words': words.most_common(12),
        'ahead': ahead,
        'by': by,
    }
