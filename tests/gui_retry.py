"""Recovering from errors: retry only the failed recipes, one document at a time, daily limit."""

import json
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.domain.extraction import validate_selection
from receitas.services.http import ServiceError
from receitas.ui.app import App


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        home = Path(d) / 'state'
        a = App(root, home)
        a.settings.update(transcript_fallback=False, auto_generate=False, output=str(Path(d) / 'out'))
        a.keys = {'YOUTUBE_API_KEY': 'mock', 'GROQ_API_KEY': 'mock'}
        ids = ['Abc123xyz_0', 'Def456uvw-1', 'Ghi789rst_2']
        a.input.insert('1.0', '\n'.join(f'https://youtu.be/{v} (Receita {i})' for i, v in enumerate(ids)))
        broken = {'Def456uvw-1': 'service_down', 'Ghi789rst_2': 'quota'}
        asked = []

        def fetch(ids, key, **_):
            asked.append(list(ids))
            return {
                v: {'title': 'Receita', 'channelTitle': 'Canal', 'description': '2 ovos\n1 xícara'}
                for v in ids
            }

        def ex(r, s, k):
            if r['id'] in broken:
                raise ServiceError(broken[r['id']])
            return validate_selection(
                {'status': 'encontrada', 'items': [{'line': 1, 'quote': '2 ovos'}]}, r['description']
            )

        def wait():
            deadline = time.time() + 20
            while a.busy and time.time() < deadline:
                root.update()
                time.sleep(0.02)
            root.update()
            assert not a.busy

        with (
            patch('receitas.ui.workers.search.youtube', side_effect=fetch),
            patch('receitas.services.pipeline.extract', side_effect=ex),
        ):
            a.process()
            wait()
            assert sorted(r['id'] for r in a.failed_rows()) == ['Def456uvw-1', 'Ghi789rst_2']
            # The summary offers to retry only those two.
            assert a.summary['retry'] == 2
            assert a.summary_retry_btn.winfo_manager()
            assert '(2)' in a.summary_retry_btn.cget('text')
            # The daily limit is remembered for tomorrow.
            state = json.loads((home / 'limite-diario.json').read_text(encoding='utf-8'))
            assert state['ids'] == ['Ghi789rst_2'] and state['day'] == a.iso

            broken.pop('Def456uvw-1')
            asked.clear()
            a.summary_retry_btn.invoke()
            wait()
            assert asked == [['Def456uvw-1', 'Ghi789rst_2']], asked  # the good one is not searched again
            assert [r['id'] for r in a.failed_rows()] == ['Ghi789rst_2']

            # "Criar só o documento desta receita".
            a.select_row('Abc123xyz_0')
            root.update()
            a.approve()
            root.update()
            menu = a.menu_actions['single']
            a.select_row('Abc123xyz_0')
            root.update()
            r = a.get('Abc123xyz_0')
            assert r['approved'] and not r.get('file'), 'approving does not create the document by itself'
            assert str(a.menu.entrycget(menu, 'state')) == 'normal'
            a.export_one()
            wait()
            assert r['file'] and Path(r['file']).is_file()
            assert not a.get('Def456uvw-1').get('file')  # only that one
            a.update_controls()
            assert str(a.menu.entrycget(menu, 'state')) == 'disabled'

            # ⋯ → "Salvar esta receita em PDF" (the converter is replaced: CI has no Word).
            # It sits in ⋯ → Mais opções, not in the main list.
            assert 'pdf' not in a.menu_actions
            assert str(a.extra_menu.entrycget(a.extra_actions['pdf'], 'state')) == 'normal'
            made = Path(r['file']).with_suffix('.pdf')
            a.save_pdf(convert=lambda source: (made.write_bytes(b'%PDF'), made)[1])
            deadline = time.time() + 10
            while getattr(a, 'last_pdf', None) is None and time.time() < deadline:
                root.update()
                time.sleep(0.02)
            assert a.last_pdf == made

            # Next day: the limit renewed, and the app offers to retry the stopped recipe.
            broken.clear()
            shown = []
            a.toast = lambda text, kind='success', action=None, action_label='': shown.append((text, action))
            assert not a.offer_quota_retry(today=a.iso)  # same day: not yet
            assert a.offer_quota_retry(today='2999-01-01')
            assert 'limite de uso renovou' in shown[-1][0]
            asked.clear()
            shown[-1][1]()
            wait()
            assert asked == [['Ghi789rst_2']]
            assert a.failed_rows() == []
            assert not (home / 'limite-diario.json').exists()
        a.close()
    print('Retry: only failed recipes, single document, daily-limit retry offer OK')


if __name__ == '__main__':
    main()
