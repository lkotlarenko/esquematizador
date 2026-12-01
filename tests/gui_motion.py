"""Animations in the real window: toast slides in/out, cards collapse, all instant when reduced."""

import tempfile
import time
import tkinter as tk
from pathlib import Path

from receitas.domain.parsing import parse_email
from receitas.ui.app import App


def pump(root, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        root.geometry('1100x760')
        pump(root, 0.3)
        assert a.anim_id is None, 'no timer while idle'

        # Toast: slides up into place, then slides away and is gone.
        record = a.toast('Teste ✓', duration=400)
        assert a.motion.running
        pump(root, 0.35)
        assert not a.motion.running and record['frame'].winfo_exists()
        pump(root, 0.5)
        assert not record['frame'].winfo_exists() and not a.toaster.holder.winfo_manager()

        # Two toasts in a row while the first is leaving: no leftovers.
        first = a.toast('Primeiro', duration=200)
        pump(root, 0.25)
        second = a.toast('Segundo', duration=5000)
        pump(root, 0.3)
        assert not first['frame'].winfo_exists() and second['frame'].winfo_exists()
        a.toaster.dismiss_all()
        pump(root, 0.3)

        # Cards: a removed one goes at once and leaves nothing behind (no list-wide re-layout per frame).
        a.rows = parse_email('https://youtu.be/Abc123xyz_0 (Bolo)\nhttps://youtu.be/Def456uvw-1 (Torta)')[0]
        a.refresh()
        pump(root, 0.4)
        children = len(a.recipes.inner.winfo_children())
        a.rows = a.rows[:1]
        a.refresh()
        assert not a.motion.running
        assert len(a.recipes.inner.winfo_children()) == children - 1, 'the card went away'

        # "Menos animação": everything is immediate.
        a.settings['reduce_motion'] = True
        record = a.toast('Sem animação', duration=100)
        assert not a.motion.running
        pump(root, 0.3)
        assert not record['frame'].winfo_exists()
        a.close()
    print(
        'Motion: idle timer stops, toast slide in/out, overlapping toasts, instant card removal, reduced motion OK'
    )


if __name__ == '__main__':
    main()
