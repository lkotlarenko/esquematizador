"""Dates as she says them ("hoje, quarta-feira, 3 de dezembro")."""

from datetime import date
from typing import Any

WEEKDAYS = ('segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo')
MONTHS_LOWER = (
    'janeiro',
    'fevereiro',
    'março',
    'abril',
    'maio',
    'junho',
    'julho',
    'agosto',
    'setembro',
    'outubro',
    'novembro',
    'dezembro',
)


def friendly_date(iso: Any) -> Any:
    """A date as the header shows it: "terça, 1 de dezembro"."""
    d = date.fromisoformat(iso)
    return f'{WEEKDAYS[d.weekday()]}, {d.day} de {MONTHS_LOWER[d.month - 1]}'
