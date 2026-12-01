"""3.9 hardening through the real window: document open in Word, focus after questions, steady
scrollbars, and timers that stop with their windows."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.documents.templates import default_template
from receitas.documents.updater import snapshot
from receitas.documents.writer import save_document
from receitas.domain.parsing import parse_email
from receitas.domain.review import needs_warning
from receitas.ui import modal
from receitas.ui.app import App


def settle(root, seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        root = tk.Tk()
        a = App(root, home)
        a.settings.update(auto_generate=False, output=str(home / 'docs'))
        settle(root)

        # S2 — "Atualizar documento" while the document is open in Word: the calm three-part window.
        row = parse_email('https://youtu.be/abcdefghijk (Bolo)')[0][0]
        row.update(channel='Canal', ingredients='2 ovos', status='review', extraction_status='review')
        row['file'] = save_document(row, default_template(), a.iso, home / 'docs', automatic=True)
        row['export_warning'] = needs_warning(row)
        row.update(snapshot(row))
        row.update(status='saved', approved=True, ingredients='3 ovos', document_dirty=True)
        a.rows = [row]
        a.refresh()
        doc = Path(row['file'])
        (doc.parent / ('~$' + doc.name)).write_bytes(b'lock')
        shown = []
        with patch(
            'receitas.ui.summary.feedback.show_error', side_effect=lambda app, kind, **k: shown.append(kind)
        ):
            a.start([row], a.update_worker)
            deadline = time.monotonic() + 10
            while (a.busy or not shown) and time.monotonic() < deadline:
                root.update()
                time.sleep(0.01)
        assert shown == ['document_open'], shown
        assert a.rows[0]['note'].startswith('O documento está aberto no Word'), a.rows[0]['note']
        assert 'disco' not in a.rows[0]['note']

        # S6 — after a question opened from a dialog, focus and the modal grab go back to that dialog.
        dialog = tk.Toplevel(root)
        entry = tk.ttk.Entry(dialog)
        entry.pack()
        settle(root)
        dialog.grab_set()
        entry.focus_force()
        settle(root)
        question = tk.Toplevel(root)
        tk.ttk.Button(question, text='Ok').pack()
        assert modal.owner(a) is dialog
        seen = []
        root.after(250, lambda: (seen.append(str(question.wm_transient())), question.destroy()))
        modal.run_modal(a, question)
        settle(root, 0.2)
        assert root.grab_current() is dialog, root.grab_current()
        assert seen == [str(dialog)], ('the question sits on top of its dialog', seen)
        dialog.grab_release()
        dialog.destroy()

        # S8 — the recipe list keeps its scrollbar in place (no show/hide flip-flop).
        assert a.recipes.scroll.winfo_manager() == 'pack'

        # S9 — closing the template editor cancels its pending save/preview timers and the tour.
        editor = a.template_editor()
        settle(root, 0.8)
        editor.duplicate()
        editor.section_text.insert('end', ' x')
        editor.text_changed()
        assert editor._save_job is not None or editor._preview_job is not None
        editor.close()
        assert editor._save_job is None and editor._preview_job is None and editor.tutorial is None
        settle(root, 1.0)  # nothing fires on the destroyed window

        # S9 — the seasonal band stops its timer when it goes away.
        a.season_band.set_season('natal')
        a.season_band.start()
        assert a.season_band.job is not None
        a.season_band.destroy()
        assert a.season_band.job is None
        a.shutdown()
    print('ok')


if __name__ == '__main__':
    main()
