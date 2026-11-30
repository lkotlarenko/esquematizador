"""Smart clipboard check through the real window: offer once, never nag, never auto-start."""

import json
import tempfile
import tkinter as tk
from pathlib import Path

from receitas.domain.parsing import parse_email
from receitas.ui.app import App


def copy(root, text):
    root.clipboard_clear()
    root.clipboard_append(text)
    root.update()


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        root = tk.Tk()
        a = App(root, home)
        root.update()
        a.rows = parse_email('https://youtu.be/Abc123xyz_0 (Bolo)')[0]
        a.refresh()
        root.update()

        # One link is already in the list, one is new: offer just the new one (singular text).
        copy(
            root,
            'Receitas de hoje:\nhttps://youtu.be/Abc123xyz_0 (Bolo)\nhttps://youtu.be/Abc123xyz_1 (Torta de frango)',
        )
        assert a.check_clipboard() == 1
        root.update()
        assert a.clip_card.winfo_manager()
        assert (
            a.clip_text.get()
            == 'Encontrei 1 receita na sua área de transferência. Deseja adicioná-la à lista?'
        )

        # Same clipboard again (switching windows back and forth): no new question, no parsing.
        assert a.check_clipboard() == 0

        # "Adicionar à lista": into the paste box, nothing starts by itself.
        a.clip_add.invoke()
        root.update()
        assert 'https://youtu.be/Abc123xyz_1 (Torta de frango)' in a.input.get('1.0', 'end')
        assert not a.busy and not a.clip_card.winfo_manager()
        assert len(a.rows) == 1

        # Something already in the paste box isn't offered again.
        copy(root, 'https://youtu.be/Abc123xyz_1')
        assert a.check_clipboard() == 0

        # Two new ones: plural; "Agora não" remembers them.
        copy(root, 'https://youtu.be/Def456uvw-1\nhttps://youtu.be/Ghi789rst_2')
        assert a.check_clipboard() == 2
        assert 'Encontrei 2 receitas' in a.clip_text.get() and 'adicioná-las' in a.clip_text.get()
        a.clip_later.invoke()
        root.update()
        assert not a.clip_card.winfo_manager()
        copy(root, 'De novo: https://youtu.be/Def456uvw-1 https://youtu.be/Ghi789rst_2')
        assert a.check_clipboard() == 0, 'turned-down links are not offered again'

        # Only a fingerprint is stored on disk, never the copied text.
        saved = (home / 'area-de-transferencia.json').read_text(encoding='utf-8')
        assert 'youtu' not in saved and len(json.loads(saved)['last']) == 32

        # Coming back to the window triggers a check only after the app really lost focus.
        copy(root, 'https://youtu.be/Jkl012mno_3')
        a._clip_away = False
        a._clip_focus_in()
        assert a._clip_job is None
        a._clip_away = True
        a._clip_focus_in()
        assert a._clip_job is not None
        root.after(500)
        for _ in range(10):
            root.update()
            root.after(60)
        assert a.clip_offer and a.clip_offer[0]['id'] == 'Jkl012mno_3'
        a.dismiss_clipboard()

        # Busy, or switched off in Configurações: never asks.
        copy(root, 'https://youtu.be/Mno345pqr_4')
        a.busy = True
        assert a.check_clipboard() == 0
        a.busy = False
        a.settings['clipboard_check'] = False
        assert a.check_clipboard() == 0
        a.settings['clipboard_check'] = True
        a.close()

        # After a restart, the same copied text isn't offered again.
        root = tk.Tk()
        b = App(root, home)
        root.update()
        copy(root, 'https://youtu.be/Mno345pqr_4')
        assert b.check_clipboard() == 1
        b.clip_later.invoke()
        b.close()
        root = tk.Tk()
        c = App(root, home)
        root.update()
        copy(root, 'https://youtu.be/Mno345pqr_4')
        assert c.check_clipboard() == 0
        c.close()
    print('Clipboard: new-only, singular/plural, no nagging (also after restart), no auto-start, switch OK')


if __name__ == '__main__':
    main()
