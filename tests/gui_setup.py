"""Exercise the actual wizard, asynchronous checks, persistence, cancellation and replay."""

import json
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.config.store import KEY_NAMES
from receitas.ui.app import App


def main():
    with (
        tempfile.TemporaryDirectory() as d,
        patch('receitas.ui.feedback.show_error'),
        patch('receitas.ui.feedback.show_error'),
        patch('receitas.ui.feedback.ask', return_value=True),
    ):
        home = Path(d) / 'state'
        root = tk.Tk()
        a = App(root, home)
        root.update()
        a.offer_onboarding(True)
        time.sleep(0.3)
        root.update()
        w = a.setup_wizard
        assert w.w.winfo_exists()
        assert not w.author.get()
        assert root.grab_current() == w.w
        w.move(1)
        w.social['social_handle'].set('@com espaço')
        w.move(1)
        assert w.index == 1
        w.social['social_handle'].set('@perfil_teste')
        w.author.set('Maria José')
        w.move(1)
        assert w.index == 2
        w.keys[KEY_NAMES[0]].set('mock-youtube')
        w.keys[KEY_NAMES[1]].set('mock-groq')

        def wait():
            deadline = time.monotonic() + 5
            while w.pending and time.monotonic() < deadline:
                root.update()
                time.sleep(0.01)
            assert not w.pending

        with patch('receitas.ui.wizard.probe_key', return_value=(True, 'Conectado')):
            w.test(KEY_NAMES[0])
            wait()
            assert w.tested[KEY_NAMES[0]] == 'mock-youtube'
            w.move(1)
            w.test(KEY_NAMES[1])
            wait()
            assert w.tested[KEY_NAMES[1]] == 'mock-groq'
        w.keys[KEY_NAMES[1]].set('changed')
        assert KEY_NAMES[1] not in w.tested
        w.keys[KEY_NAMES[1]].set('mock-groq')
        w.move(1)
        w.output.set(str(Path(d) / 'documents'))
        w.auto.set(True)
        w.move(1)
        w.move(1)
        root.update()
        assert w.index == 6
        w.shortcut.set(False)  # never touch the real desktop in tests
        with patch('receitas.ui.wizard.save_configuration', side_effect=PermissionError):
            w.finish()
            assert w.w.winfo_exists()
            assert a.settings['author'] != 'Maria José'
        w.finish()
        root.update()
        assert not w.w.winfo_exists()
        assert (
            a.settings['author'] == 'Maria José'
            and a.settings['social_handle'] == '@perfil_teste'
            and a.settings['auto_generate']
        )
        assert a.keys[KEY_NAMES[0]] == 'mock-youtube'
        assert json.loads((home / 'onboarding.json').read_text())['completed']
        assert (Path(d) / 'documents').is_dir()
        a.close()
        root = tk.Tk()
        a = App(root, home)
        root.update()
        a.offer_onboarding(False)
        assert not hasattr(a, 'intro_dialog')
        assert a.settings['author'] == 'Maria José'
        a.onboarding()
        root.update()
        w = a.setup_wizard
        assert w.author.get() == 'Maria José'
        w.author.set('Unsaved')
        w.cancel()
        root.update()
        assert a.settings['author'] == 'Maria José'
        a.onboarding()
        w = a.setup_wizard
        w.index = 2
        w.show()
        root.update()
        w.w.geometry('510x380')
        root.update()
        assert w.next.winfo_viewable() and w.canvas.winfo_height() > 30
        assert w.canvas.bbox('all')[3] > w.canvas.winfo_height()
        w.cancel()
        root.update()
        a.close()
        print(
            'Setup GUI: first launch, validation, async key probes, edit invalidation, failed save, persistence, replay, cancellation and compact layout OK'
        )


if __name__ == '__main__':
    main()
