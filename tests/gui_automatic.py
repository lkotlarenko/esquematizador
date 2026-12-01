"""End-to-end automatic mode using mocked network responses, real DOCX and filesystem."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from docx import Document

from receitas.domain.extraction import validate_selection
from receitas.services.http import ServiceError
from receitas.ui.app import App


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        home = Path(d) / 'state'
        a = App(root, home)
        drive = Path(d) / 'drive'
        drive.mkdir()
        a.settings.update(
            transcript_fallback=False,
            auto_generate=True,
            output=str(Path(d) / 'output'),
            drive_mode='sync',
            sync_path=str(drive),
            auto_upload=True,
        )
        a.update_mode()
        a.keys = {'YOUTUBE_API_KEY': 'mock', 'GROQ_API_KEY': 'mock'}
        ids = ['Abc123xyz_0', 'Def456uvw-1', 'Ghi789rst_2', 'abcdefghijk', 'ABCDEFGHIJK']
        a.input.insert('1.0', '\n'.join(f'https://youtu.be/{v} (Receita {i})' for i, v in enumerate(ids)))

        def fetch(ids, key, **_):
            return {
                v: {
                    'title': 'Receita',
                    'channelTitle': 'Canal de exemplo',
                    'description': 'Ingredientes:\n2 ovos\n1 xícara de farinha',
                }
                for v in ids
                if v != 'ABCDEFGHIJK'
            }

        def ex(r, s, k):
            if r['id'] == 'abcdefghijk':
                raise ServiceError('service_down')
            if r['id'] == 'Ghi789rst_2':
                return validate_selection({'status': 'ausente', 'items': []}, r['description'])
            if r['id'] == 'Def456uvw-1':
                return validate_selection(
                    {
                        'status': 'encontrada',
                        'items': [
                            {'line': 2, 'quote': '2 ovos'},
                            {'line': 3, 'quote': '8 xícaras de farinha'},
                        ],
                    },
                    r['description'],
                )
            return validate_selection(
                {
                    'status': 'encontrada',
                    'items': [{'line': 2, 'quote': '2 ovos'}, {'line': 3, 'quote': '1 xícara de farinha'}],
                },
                r['description'],
            )

        def wait():
            end = time.monotonic() + 15
            while a.busy and time.monotonic() < end:
                root.update()
                time.sleep(0.02)
            assert not a.busy, 'timed out'

        with (
            patch('receitas.ui.workers.search.youtube', fetch),
            patch('receitas.services.pipeline.extract', ex),
        ):
            a.process()
            wait()
        assert len(a.rows) == 5
        assert all(Path(r['file']).is_file() and Path(r['uploaded']).is_file() for r in a.rows), a.rows
        assert sum(r['export_warning'] for r in a.rows) == 4
        assert not any(r['approved'] for r in a.rows)
        for i, r in enumerate(a.rows):
            txt = '\n'.join(p.text for p in Document(r['file']).paragraphs)
            assert ('CONFERIR LISTA:' in txt) == (i != 0)
            assert '8 xícaras' not in txt
            if i >= 2:
                assert '2 ovos' not in txt
        assert a.recipes.card(ids[1]).state_kind == 'look', 'sent to Drive but still worth a look'
        assert len(list(drive.rglob('*.docx'))) == 5
        a.close()
        root = tk.Tk()
        b = App(root, home)
        root.update()
        assert sum(r['export_warning'] for r in b.rows) == 4
        b.close()
        print(
            'Automatic GUI: 5 recipes, 4 flagged, absent/invalid/Groq/YouTube failures, DOCX, Drive sync and restart OK'
        )


if __name__ == '__main__':
    main()
