"""'Abrir a pasta das receitas quando os documentos ficarem prontos': the question asked once (all
three answers), the switch in Configurações → Rotina, Google Drive in the browser vs. the folder on
this computer, one opening per wave of documents, and nothing when every document failed."""

import json
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

from receitas.domain.parsing import parse_email
from receitas.storage.files import day_name
from receitas.ui.app import App
from tests.helpers import button, descendants, switch_text


def pump(root, until, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        if until():
            return True
        time.sleep(0.02)
    return False


def add_ready(a, letters):
    for ch in letters:
        row = parse_email(f'https://youtu.be/{ch * 11}')[0][0]
        row.update(
            name=f'Receita {ch}',
            channel='Canal Exemplo',
            ingredients='2 ovos\n1 xícara de farinha',
            approved=True,
            status='approved',
            extraction_status='grounded',
        )
        a.rows.append(row)
    a.persist()
    a.refresh()


def export_wave(a, root):
    a.start(a.exportable(), a.export_worker)
    assert pump(root, lambda: not a.busy), 'export did not finish'
    pump(root, lambda: False, 0.6)  # the question comes a moment after the wave ends


def prompt(a):
    w = getattr(a, 'ready_prompt', None)
    return w if w is not None and w.winfo_exists() else None


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        out = home / 'Receitas'
        root = tk.Tk()
        a = App(root, home)
        a.settings['output'] = str(out)
        root.update()
        opened, browsed = [], []
        with (
            patch('receitas.ui.app.open_path', side_effect=lambda p: opened.append(Path(p))),
            patch('receitas.ui.ready_folder.open_url', side_effect=lambda u: browsed.append(u) or True),
        ):
            # A batch whose documents all failed: no question, nothing opened.
            add_ready(a, 'f')
            with patch('receitas.documents.writer.save_document', side_effect=OSError('disco cheio')):
                export_wave(a, root)
            assert prompt(a) is None and not opened, 'nothing for a failed document'
            a.rows.clear()

            # First wave: the question, asked once. "Não, obrigado": off, never asked again.
            add_ready(a, 'ab')
            export_wave(a, root)
            w = prompt(a)
            assert w is not None, 'asked the first time documents are ready'
            assert root.grab_current() is None, 'the question never blocks the window'
            button(w, 'Não, obrigado').invoke()
            root.update()
            assert a.settings['open_folder_asked'] and not a.settings['open_folder_when_ready']
            saved = json.loads((home / 'config.json').read_text(encoding='utf-8'))['settings']
            assert saved['open_folder_asked'] is True and saved['open_folder_when_ready'] is False
            assert not opened and not browsed
            add_ready(a, 'c')
            export_wave(a, root)
            pump(root, lambda: False, 1)
            assert prompt(a) is None and not opened, 'never asked twice'

            # "Sim, só desta vez": opens now, stays off.
            a.settings.update(open_folder_asked=False)
            add_ready(a, 'd')
            export_wave(a, root)
            button(prompt(a), 'Sim, só desta vez').invoke()
            pump(root, lambda: opened, 5)
            assert opened == [out / day_name(a.iso)], opened
            assert not a.settings['open_folder_when_ready'] and a.settings['open_folder_asked']

            # "Sim, sempre": on for good, and opens now.
            opened.clear()
            a.last_ready_open = None
            a.settings.update(open_folder_asked=False)
            add_ready(a, 'e')
            export_wave(a, root)
            button(prompt(a), 'Sim, sempre').invoke()
            pump(root, lambda: opened, 5)
            assert a.settings['open_folder_when_ready'] and len(opened) == 1
            saved = json.loads((home / 'config.json').read_text(encoding='utf-8'))['settings']
            assert saved['open_folder_when_ready'] is True

            # A wave of several documents, then another right after (approving in a row): one opening.
            opened.clear()
            a.last_ready_open = None
            add_ready(a, 'ghi')
            export_wave(a, root)
            pump(root, lambda: opened, 5)
            assert len(opened) == 1, opened
            add_ready(a, 'j')
            export_wave(a, root)
            pump(root, lambda: False, 1)
            assert len(opened) == 1, 'the same folder is not opened again for the next recipe'

            # Google Drive: the browser when the internet answers; offline, the synced folder.
            drive = home / 'Drive'
            (drive / day_name(a.iso)).mkdir(parents=True)
            a.settings.update(drive_mode='sync', sync_path=str(drive), auto_upload=False)
            a.last_ready_open = None
            opened.clear()
            with patch('receitas.ui.ready_folder.drive_reachable', return_value=True):
                add_ready(a, 'k')
                export_wave(a, root)
                assert pump(root, lambda: browsed)
            assert browsed[0].startswith('https://drive.google.com/') and not opened, (browsed, opened)
            a.last_ready_open = None
            browsed.clear()
            with patch('receitas.ui.ready_folder.drive_reachable', return_value=False):
                add_ready(a, 'm')
                export_wave(a, root)
                assert pump(root, lambda: opened)
            assert not browsed and opened == [drive / day_name(a.iso)], opened

        # Configurações → Rotina: the switch, and changing it counts as her answer.
        a.settings.update(open_folder_when_ready=False, open_folder_asked=False, drive_mode='off')
        a.settings_window('routine')
        root.update()
        w = a.settings_dialog
        switch = next(
            x
            for x in descendants(w)
            if isinstance(x, ttk.Checkbutton) and 'Abrir a pasta das receitas' in switch_text(x)
        )
        switch.invoke()
        button(w, 'Salvar configurações').invoke()
        pump(root, lambda: not w.winfo_exists(), 5)
        assert a.settings['open_folder_when_ready'] and a.settings['open_folder_asked']
        a.close()
    print('gui_ready_folder ok')


if __name__ == '__main__':
    main()
