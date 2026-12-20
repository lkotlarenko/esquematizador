"""The weekly copy as she sees it (Configurações → Rotina says when the last copy was made, a
failure is noted once, never at every start), the restore message, and links that aren't of a
video staying in the box instead of disappearing."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.storage import backup
from receitas.ui.app import App


def pump(root, until, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        if until():
            return True
        time.sleep(0.02)
    return False


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        root = tk.Tk()
        a = App(root, home)
        root.update()
        toasts = []
        original = a.toast
        a.toast = lambda text, *args, **kw: (toasts.append(text), original(text, *args, **kw))

        # Links: the video is added; the playlist stays in the box with a calm note.
        a.input.insert(
            '1.0', 'Bolo https://youtu.be/abcdefghijk\nMais: https://youtube.com/playlist?list=PL123'
        )
        assert a.add()
        root.update()
        assert [r['id'] for r in a.rows] == ['abcdefghijk']
        assert a.input.get('1.0', 'end-1c') == 'https://youtube.com/playlist?list=PL123'
        assert 'playlist' in toasts[-1], toasts[-1]
        shown = []
        with patch('receitas.ui.app.feedback.show_error', lambda app, kind, **kw: shown.append(kind)):
            assert not a.add()  # only the playlist: explained, nothing added
        assert shown == ['links_not_videos'], shown
        # The playlist left in the box never stops "Buscar receitas" for the recipes on the list.
        a.keys = {'YOUTUBE_API_KEY': 'x', 'GROQ_API_KEY': 'y'}
        started = []
        with (
            patch.object(
                a, 'start', side_effect=lambda rows, worker: started.append([r['id'] for r in rows])
            ),
            patch('receitas.ui.app.feedback.show_error', lambda app, kind, **kw: shown.append(kind)),
        ):
            a.process()
        assert started == [['abcdefghijk']], started
        assert shown == ['links_not_videos'], 'no second explanation'
        assert 'playlist' in a.input.get('1.0', 'end-1c')  # still there for her to look at
        a.input.delete('1.0', 'end')

        # Rotina: no copy yet; "Fazer uma cópia agora"; then the date.
        assert 'Ainda não há' in a.backup_summary()
        done = []
        a.backup_now(then=done.append)
        assert pump(root, lambda: done), 'the copy did not finish'
        assert done[0] is not None and done[0].parent == home / backup.LOCAL_FOLDER
        assert a.backup_summary().startswith('Última cópia:'), a.backup_summary()

        # The weekly copy failing: one calm note, then quiet; Rotina tells what happened.
        (home / backup.STATE).unlink()
        count = len(toasts)
        with patch('receitas.ui.backup.make_backup', side_effect=OSError('sem espaço')):
            a.backup_if_due()
            assert pump(root, lambda: len(toasts) > count)
            assert 'cópia de segurança' in toasts[-1]
            seen = len(toasts)
            a.backup_if_due()  # the next start
            pump(root, lambda: False, 1)
            assert len(toasts) == seen, toasts[seen:]
        assert 'não deu certo' in a.backup_summary()

        # Restore: the keys sentence only when keys are missing on this computer.
        copy = backup.make_backup(home, dict(a.settings, backup_folder=str(home / 'copias')))
        new_home = home / 'outro'
        with patch.object(a, 'reload_after_restore', lambda: None):
            a.home = new_home
            a.keys = {'YOUTUBE_API_KEY': 'x', 'GROQ_API_KEY': 'y'}
            a.restore_from_file(path=str(copy))
            assert pump(root, lambda: 'Trouxe de volta' in toasts[-1])
            assert 'códigos de acesso' not in toasts[-1], toasts[-1]
            (new_home / 'templates').mkdir(exist_ok=True)
            for f in list(new_home.rglob('*.json')):
                f.unlink()
            a.keys = {'YOUTUBE_API_KEY': '', 'GROQ_API_KEY': ''}
            count = len(toasts)
            a.restore_from_file(path=str(copy))
            assert pump(root, lambda: len(toasts) > count)
            assert 'códigos de acesso' in toasts[-1], toasts[-1]
            a.home = home
        a.close()
    print('gui_backup_links ok')


if __name__ == '__main__':
    main()
