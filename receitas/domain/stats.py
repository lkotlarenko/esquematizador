"""Local, private statistics: how many recipes, from where, and a conservative time-saved estimate.

Nothing leaves the computer. Each processed recipe keeps a tiny ``metrics`` record in its day's
history (source, ingredient count, how long the app took). Older recipes without it still count,
with the same estimate and no app time.
"""

import re
import unicodedata
from collections import Counter
from datetime import date, timedelta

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


def is_speech(row):
    return row.get('source_kind') == 'transcript'


def ingredient_count(row):
    return sum(1 for line in str(row.get('ingredients', '')).splitlines() if line.strip())


def manual_minutes(source, ingredients):
    """How long doing one recipe by hand would take, in minutes (conservative)."""
    if source == 'speech':
        reading = LISTEN + TYPE_SPOKEN_LINE * ingredients
    else:
        reading = READ_LIST + TYPE_LINE * ingredients
    return OPEN_VIDEO + WORD_DOCUMENT + reading


def saved_minutes(row):
    """Minutes saved on one recipe: manual time minus her review and the app's own time."""
    if not str(row.get('ingredients', '')).strip():
        return 0.0
    metrics = clean_metrics(row.get('metrics')) or {}
    source = metrics.get('source') or ('speech' if is_speech(row) else 'description')
    count = metrics.get('ingredients') or ingredient_count(row)
    app = float(metrics.get('seconds') or 0) / 60
    return max(0.0, manual_minutes(source, count) - REVIEW - app)


def metrics_for(row, seconds):
    return {
        'source': 'speech' if is_speech(row) else 'description',
        'ingredients': ingredient_count(row),
        'seconds': round(float(seconds), 1),
    }


def clean_metrics(value):
    """A saved ``metrics`` record, or None when it is missing or damaged (the recipe still loads)."""
    if not isinstance(value, dict):
        return None
    source, count, seconds = value.get('source'), value.get('ingredients'), value.get('seconds')
    if source not in ('description', 'speech') or type(count) is not int or count < 0:
        return None
    if type(seconds) not in (int, float) or not 0 <= seconds < 86400:
        return None
    return {'source': source, 'ingredients': count, 'seconds': float(seconds)}


def format_minutes(minutes):
    """Plain Portuguese: "cerca de 18 minutos", "cerca de 2 horas e 10 minutos"."""
    minutes = int(round(minutes))
    if minutes < 1:
        return 'menos de 1 minuto'
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f'cerca de {rest} minuto{"s" if rest != 1 else ""}'
    text = f'cerca de {hours} hora{"s" if hours != 1 else ""}'
    if rest:
        text += f' e {rest} minuto{"s" if rest != 1 else ""}'
    return text


def short_minutes(minutes):
    """Compact form for a big number: "18 min", "2 h 10 min"."""
    minutes = max(0, int(round(minutes)))
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f'{rest} min'
    return f'{hours} h {rest} min' if rest else f'{hours} h'


def period_start(period, today):
    if period == 'week':
        return today - timedelta(days=today.weekday())  # Monday
    if period == 'month':
        return today.replace(day=1)
    if period == 'year':
        return today.replace(month=1, day=1)
    return date.min


def plain(word):
    text = unicodedata.normalize('NFKD', word.casefold())
    return ''.join(c for c in text if not unicodedata.combining(c))


_STOP_PLAIN = {plain(w) for w in STOPWORDS}


def dish_words(title):
    """Meaningful words of a recipe name ("bolo", "frango", "chocolate"), without filler."""
    words = re.findall(r'[^\W\d_]{3,}', str(title or '').casefold())
    return [w for w in words if plain(w) not in _STOP_PLAIN]


def counted(row):
    """Recipes that went through the app's reading (pending or failed ones don't count)."""
    return bool(str(row.get('ingredients', '')).strip()) and row.get('status') not in (
        'pending',
        'processing',
    )


def summarize(days, period='all', today=None):
    """``days``: {iso: [rows]}. Totals for the period, ready for the Estatísticas screen."""
    today = today or date.today()
    start = period_start(period, today)
    totals = {'description': 0, 'speech': 0}
    saved = 0.0
    channels, words, active = Counter(), Counter(), set()
    for iso, rows in days.items():
        try:
            day = date.fromisoformat(iso)
        except ValueError:
            continue
        if day < start or day > today:
            continue
        for row in rows:
            if not isinstance(row, dict) or not counted(row):
                continue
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
    }
