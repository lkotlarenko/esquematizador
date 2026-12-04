"""'faltam uns 2 minutos': a calm estimate of the time left in a batch."""

from __future__ import annotations


def estimate(elapsed: float, done: int, total: int) -> str:
    """The time left as she would say it, or '' while it's too early to tell.

    Waits for two finished recipes (or one after 20 seconds), so the first slow one doesn't scare
    her with "faltam uns 40 minutos".
    """
    left = total - done
    if left <= 0 or done <= 0 or elapsed <= 0 or (done < 2 and elapsed < 20):
        return ''
    seconds = elapsed / done * left
    if seconds < 45:
        return 'falta menos de um minuto'
    if seconds < 90:
        return 'falta mais ou menos um minuto'
    minutes = round(seconds / 60)
    if minutes > 60:
        return 'falta mais de uma hora'
    return f'faltam uns {minutes} minutos'
