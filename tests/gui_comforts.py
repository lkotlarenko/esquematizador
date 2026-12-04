"""3.12 small comforts in the real window: the window opens as she left it, the time estimate on
the progress card, 'Imprimir', and the taskbar blink when the search ends in the background."""

import json
import tempfile
import time
import tkinter as tk
from datetime import date
from pathlib import Path
from unittest.mock import patch

from receitas.ui.app import App


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        doc = home / 'Bolo.docx'
        doc.write_bytes(b'x')
        (home / 'days').mkdir()
        rows = [
            {'id': 'aaaaaaaaaaa', 'name': 'Bolo', 'channel': 'Canal', 'status': 'saved', 'approved': True,
             'file': str(doc), 'ingredients': '2 ovos', 'evidence': [], 'description': ''},
            {'id': 'bbbbbbbbbbb', 'name': 'Pudim', 'channel': 'Canal', 'status': 'pending', 'approved': False,
             'file': '', 'ingredients': '', 'evidence': [], 'description': ''},
        ]  # fmt: skip
        (home / 'days' / f'{date.today().isoformat()}.json').write_text(json.dumps(rows), encoding='utf-8')

        root = tk.Tk()
        a = App(root, home)
        root.update()
        root.geometry('900x650+30+40')
        root.update()
        a.close()
        saved = json.loads((home / 'config.json').read_text(encoding='utf-8'))['settings']['window_geometry']
        assert saved.startswith('900x650'), saved

        root = tk.Tk()
        a = App(root, home)
        root.update()
        assert abs(root.winfo_width() - 900) <= 30 and abs(root.winfo_height() - 650) <= 30, (
            root.wm_geometry()
        )

        # Imprimir: only for a recipe with a document; elsewhere than Windows the document opens.
        a.recipes.selection_set('bbbbbbbbbbb')
        root.update()
        assert not a.printbtn.winfo_manager()
        a.recipes.selection_set('aaaaaaaaaaa')
        root.update()
        assert a.printbtn.winfo_manager()
        # Without system printing (or no printer): the document opens to print from there.
        with (
            patch('receitas.ui.review.printing.uses_word', return_value=False),
            patch('receitas.ui.review.printing.can_print_here', return_value=False),
            patch('receitas.ui.review.open_path') as opened,
        ):
            a.print_document()
        opened.assert_called_once_with(doc)
        # macOS and Linux: her printer and the copies, then the system prints a PDF.
        toasts = []
        a.toast = lambda text, *args, **kw: toasts.append(text)
        sent = []
        with (
            patch('receitas.ui.review.printing.uses_word', return_value=False),
            patch('receitas.ui.review.printing.can_print_here', return_value=True),
            patch('receitas.ui.review.printing.printers', return_value=(['Sala', 'Escritorio'], 'Sala')),
            patch('receitas.ui.review.ask_print', return_value=('Sala', 2)) as asked,
            patch('receitas.ui.review.printing.print_document', side_effect=lambda *x: sent.append(x)),
        ):
            a.print_document()
            end = time.monotonic() + 10
            while not any('Mandei' in t for t in toasts) and time.monotonic() < end:
                root.update()
                time.sleep(0.02)
        asked.assert_called_once()
        assert sent == [(doc, 'Sala', 2)], sent
        assert 'Mandei 2 cópias para a impressora Sala ✓' in toasts, toasts
        # Windows: Word's own print window; without Word, the default printer.
        with (
            patch('receitas.ui.review.printing.uses_word', return_value=True),
            patch('receitas.ui.review.printing.print_with_word', return_value=False),
            patch('receitas.ui.review.print_file', return_value=True) as printed,
        ):
            a.print_document()
            end = time.monotonic() + 10
            while not printed.called and time.monotonic() < end:
                root.update()
                time.sleep(0.02)
        printed.assert_called_once_with(str(doc))
        del a.toast

        # The time estimate appears on the progress card once two recipes are done.
        a.stage, a.stage_total, a.completed_count = 'process_worker', 6, 1
        a.batch_started = time.monotonic() - 60
        a.events.put(('row', {'id': 'bbbbbbbbbbb'}))
        a.poll()
        assert a.progress_title.get() == 'Buscando receitas · faltam uns 2 minutos', a.progress_title.get()

        # Finished while she is in another program: the taskbar blinks (Windows).
        with (
            patch.object(a.root, 'focus_displayof', return_value=None),
            patch('receitas.ui.summary.sys.platform', 'win32'),
            patch('receitas.ui.summary.flash_taskbar', return_value=True) as flash,
        ):
            assert a.call_attention()
        assert isinstance(flash.call_args.args[0], int)
        with patch.object(a.root, 'focus_displayof', return_value=a.root):
            assert not a.call_attention()  # she is looking: nothing blinks
        a.stage = ''
        a.close()
    print('gui_comforts ok')


if __name__ == '__main__':
    main()
