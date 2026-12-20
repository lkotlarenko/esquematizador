"""YouTube's pause, through the real window: one calm line in the summary (no window popping up),
the three ways forward on the recipe, "Copiar detalhes" with nothing private, typing the list
and still getting the document. On Windows, the dark theme's title bar is really dark.
"""

import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.domain.extraction import validate_selection
from receitas.errors import AppError
from receitas.services.components import Components
from receitas.services.transcript import BLOCKED, TranscriptUnavailable
from receitas.system import compositor
from receitas.ui import feedback
from receitas.ui.app import App
from tests.helpers import descendants

IDS = ['abcdefghijk', 'bcdefghijkl']


def settle(root, app, seconds=20):
    deadline = time.time() + seconds
    while time.time() < deadline:
        root.update()
        time.sleep(0.02)
        if not app.busy and not app.events.qsize():
            for _ in range(10):
                root.update()
                time.sleep(0.01)
            if not app.busy:
                return
    raise AssertionError('the search never finished')


def buttons(widget):
    return {w.cget('text'): w for w in descendants(widget) if w.winfo_class() == 'TButton'}


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d) / 'dados'
        out = Path(d) / 'docs'
        root = tk.Tk()
        a = App(root, home)
        a.settings.update(
            auto_generate=False,
            output=str(out),
            drive_mode='off',
            audio_consent_asked=True,
            auto_transcribe_audio=True,
        )
        a.keys = {'YOUTUBE_API_KEY': 'mock', 'GROQ_API_KEY': 'mock'}
        a.input.insert('1.0', '\n'.join(f'https://youtu.be/{v} (Bolo {i})' for i, v in enumerate(IDS)))
        downloads = []

        def blocked_download(video_id, *args, **kwargs):
            downloads.append(video_id)
            raise AppError(
                'youtube_blocked', detail='yt-dlp exit 1: ERROR: Sign in to confirm you’re not a bot'
            )

        dialogs = []
        real_show_error = feedback.show_error

        def show_error(*args, **kwargs):
            dialogs.append(args[1])
            return real_show_error(*args, **kwargs)

        fakes = (
            patch(
                'receitas.ui.workers.search.youtube',
                return_value={
                    v: {
                        'title': 'Bolo',
                        'channelTitle': 'Canal',
                        'channelId': 'UCdono',
                        'description': 'Inscreva-se!',
                    }
                    for v in IDS
                },
            ),
            patch(
                'receitas.services.pipeline.extract',
                side_effect=lambda r, s, k: validate_selection(
                    {'status': 'ausente', 'items': [], 'reason': ''}, r['description']
                ),
            ),
            patch('receitas.services.pipeline.author_comments', return_value=''),
            patch.object(Components, 'ready', return_value=True),
            patch.object(Components, 'update', return_value=None),
            patch(
                'receitas.services.listen.caption_lines',
                side_effect=TranscriptUnavailable(BLOCKED, blocked=True, detail='captions: RequestBlocked'),
            ),
            patch('receitas.services.listen.download_audio', side_effect=blocked_download),
            patch('receitas.ui.feedback.show_error', side_effect=show_error),
        )
        for f in fakes:
            f.start()
        try:
            a.process()
            settle(root, a)
        finally:
            for f in reversed(fakes):
                f.stop()

        # 1. Two recipes hit the pause: no window popped up, one calm line in the summary, and yt-dlp
        #    was not started again for the second recipe once YouTube asked for a pause.
        assert dialogs == [], dialogs
        assert len(downloads) == 1, downloads
        assert a.summary and sorted(a.summary['blocked']) == sorted(IDS), a.summary
        assert a.summary_explain_btn.winfo_ismapped()
        for r in a.rows:
            assert 'youtube_blocked' in r['issues'] and not r['ingredients'], r
            assert 'RequestBlocked' in r['listen_detail'] and 'not a bot' in r['listen_detail'], r

        # 2. "O que aconteceu?": the three-part window, with "Copiar detalhes" and nothing private.
        with patch('receitas.ui.feedback.show_error', side_effect=show_error):
            a.summary_explain_btn.invoke()
        root.update()
        dialog = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_viewable())
        found = buttons(dialog)
        assert 'Copiar detalhes' in found, list(found)
        assert {'Tentar novamente', 'Abrir vídeo'} <= set(found), list(found)
        found['Copiar detalhes'].invoke()
        root.update()
        copied = root.clipboard_get()
        assert 'Problema: youtube_blocked' in copied and 'not a bot' in copied, copied
        assert 'mock' not in copied and str(home) not in copied and d not in copied, copied
        assert 'Detalhes copiados ✓' in buttons(dialog)
        dialog.destroy()
        root.update()

        # 3. On the recipe itself: the notice and the three ways forward.
        a.select_row(IDS[0])
        root.update()
        assert a.recovery.winfo_ismapped()
        ways = buttons(a.recovery)
        assert set(ways) == {
            'Tentar ouvir de novo',
            'Abrir vídeo no YouTube',
            'Digitar ou colar ingredientes',
        }, ways
        opened = []
        with patch.object(a, 'video', side_effect=lambda vid=None: opened.append(vid)):
            a.recovery.winfo_children()[1].invoke()
        assert opened == [None]  # the selected recipe's video
        retried = []
        with patch.object(
            a, 'retry', side_effect=lambda vid=None, confirm=True: retried.append((vid, confirm))
        ):
            ways['Tentar ouvir de novo'].invoke()
        assert retried == [(IDS[0], False)]

        # 4. "Digitar ou colar ingredientes": the cursor goes to the list; she types, approves and
        #    gets her document as usual.
        ways['Digitar ou colar ingredientes'].invoke()
        root.update()
        # Where the cursor goes when the window has the keyboard (a test display may not give it).
        last = str(root.tk.call('focus', '-lastfor', root))
        assert last == str(a.ingredients), (
            last,
            a.ingredients.winfo_ismapped(),
            [
                str(x)
                for x in (a.ingredients.master, a.ingredients.winfo_toplevel())
                if not x.winfo_ismapped()
            ],
            root.state(),
            root.geometry(),
            [str(b.cget('compound')) for b in (a.helpbtn, a.settings_btn, a.more)],
        )
        a.ingredients.insert('end', '3 ovos\n1 xícara de açúcar')
        a.on_edit()
        a.approve()
        root.update()
        r = a.get(IDS[0])
        assert r['approved'] and r['ingredients'].startswith('3 ovos'), r
        assert a.current == IDS[1] and a.recovery.winfo_ismapped()  # on to the next one still missing
        a.select_row(IDS[0])
        root.update()
        assert not a.recovery.winfo_ismapped()  # this one has its list now
        a.export_one(IDS[0])
        settle(root, a)
        documents = list(out.rglob('*.docx'))
        assert len(documents) == 1 and a.get(IDS[0])['file'], documents

        # 5. Windows: the dark theme's title bar is dark, and light again in the light theme.
        if sys.platform == 'win32':
            handle = int(root.wm_frame(), 16)
            a.settings['theme'] = 'dark'
            a.style()
            root.update()
            assert compositor.dark_frame_on(handle), 'dark title bar'
            a.settings['theme'] = 'light'
            a.style()
            root.update()
            assert not compositor.dark_frame_on(handle), 'light title bar'
        root.destroy()
    print(
        'YouTube pause: one summary line, no popup, Copiar detalhes, three ways forward, typed list to document OK'
    )


if __name__ == '__main__':
    main()
