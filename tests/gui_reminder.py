"""Gentle reminder of recipes waiting from earlier days, and Ctrl+/Ctrl− for text size."""

import json
import tempfile
import tkinter as tk
from datetime import date, timedelta
from pathlib import Path

from receitas.config.store import ConfigStore
from receitas.ui.app import App


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        days = home / 'days'
        days.mkdir()
        today = date.today()
        yesterday = (today - timedelta(days=1)).isoformat()
        old = (today - timedelta(days=30)).isoformat()
        base = {
            'status': 'review',
            'extraction_status': 'review',
            'description': '',
            'evidence': [],
            'note': '',
        }
        (days / f'{yesterday}.json').write_text(
            json.dumps(
                [
                    dict(base, id='abcdefghijk', name='Pudim', channel='C', ingredients='2 ovos'),
                    dict(
                        base, id='ABCDEFGHIJK', name='Bolo', channel='C', ingredients='1 ovo', file='x.docx'
                    ),
                ]
            ),
            encoding='utf-8',
        )
        (days / f'{old}.json').write_text(
            json.dumps([dict(base, id='Abc123xyz_0', name='Velha', channel='C', ingredients='sal')]),
            encoding='utf-8',
        )
        root = tk.Tk()
        a = App(root, home)
        root.update()
        shown = []
        a.toast = lambda text, kind='success', action=None, action_label='': shown.append((text, action))

        # Off by default, and never in automatic mode.
        assert a.settings['remind_waiting'] is False
        assert not a.remind_waiting()
        a.settings.update(remind_waiting=True, auto_generate=True)
        assert not a.remind_waiting()
        a.settings['auto_generate'] = False
        assert not shown

        # Only last week's recipe without a document counts.
        assert [r['id'] for _, r in a.waiting_from_earlier_days()] == ['abcdefghijk']
        assert a.remind_waiting()
        assert shown[-1][0] == '1 receita de dias anteriores ainda espera sua conferência.', shown[-1][0]
        assert not a.remind_waiting()  # once a day
        shown[-1][1]()
        root.update()
        assert a.iso == yesterday

        # Ctrl+ / Ctrl−: 12 → 14 → 16, then back to 14; saved in the settings.
        assert a.settings['font_size'] == 12
        a.change_text_size(1)
        a.change_text_size(1)
        a.change_text_size(-1)
        assert a.settings['font_size'] == 14
        assert ConfigStore(home).load([])[0]['font_size'] == 14
        for _ in range(6):
            a.change_text_size(-1)
        assert a.settings['font_size'] == 11
        assert shown[-1][0] == 'Letras pequenas'
        a.close()
    print('Reminder of waiting recipes and quick text size OK')


if __name__ == '__main__':
    main()
