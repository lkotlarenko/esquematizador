"""The window stays responsive during a heavy batch (audio-style progress on many recipes).

Guards against the 3.6 lag: every progress line used to redraw every card. The main check counts
redraws (stable on any computer); the timing check uses generous limits so slow CI machines pass.
"""

import statistics
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from receitas.domain.parsing import parse_email
from receitas.ui import assets
from receitas.ui.app import App

RECIPES = 30
STEPS = 50  # progress lines per recipe, like yt-dlp's "[download]  37.2%"


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        root.geometry('1100x760')
        a.settings.update(workers=3, auto_generate=False, reduce_motion=False)
        a.keys = {'YOUTUBE_API_KEY': 'mock', 'GROQ_API_KEY': 'mock'}
        ids = [f'{i:011d}' for i in range(RECIPES)]

        # Thumbnails on disk: they must be decoded and rounded off the screen's thread.
        a.thumbs.folder.mkdir(parents=True, exist_ok=True)
        for vid in ids:
            Image.new('RGB', (320, 180), (200, 120, 90)).save(a.thumbs.path(vid), quality=80)
        decoded_on = []
        original_thumbnail = assets.thumbnail

        def watched(*args, **kwargs):
            decoded_on.append(threading.current_thread() is threading.main_thread())
            return original_thumbnail(*args, **kwargs)

        a.rows = parse_email('\n'.join(f'https://youtu.be/{v} (Receita {i})' for i, v in enumerate(ids)))[0]
        a.persist()

        def fetch(ids, key, **_):
            return {i: {'title': 'Receita', 'channelTitle': 'Canal', 'description': 'sem lista'} for i in ids}

        def ex(r, s, k):
            return {'ingredients': '', 'evidence': [], 'status': 'review', 'note': ''}

        steps_sent = [0]

        def fallback(recipe, result, s, key, step=None, **_):
            for n in range(STEPS):
                step(f'Baixando o áudio do vídeo… {n * 2}%')
                steps_sent[0] += 1
                time.sleep(0.008)
            return {
                'ingredients': '2 ovos',
                'evidence': [{'line': 1, 'quote': '2 ovos', 'pos': 0}],
                'status': 'review',
                'note': '',
                'source_kind': 'transcript',
                'transcript': '2 ovos',
            }

        gaps, last = [], [time.perf_counter()]

        def beat():
            now = time.perf_counter()
            gaps.append(now - last[0])
            last[0] = now
            if a.busy:
                root.after(10, beat)

        with (
            patch('receitas.ui.cards.assets.thumbnail', watched),
            patch('receitas.ui.workers.youtube', fetch),
            patch('receitas.ui.workers.extract', ex),
            patch('receitas.ui.workers.listen.fallback', fallback),
            patch('receitas.ui.workers.finish_list', lambda r, s, src: r),
        ):
            a.refresh()
            a.refresh_count = 0
            a.process()
            root.after(10, beat)
            started = time.perf_counter()
            while a.busy and time.perf_counter() - started < 90:
                root.update()
                time.sleep(0.001)
            took = time.perf_counter() - started
            # Let the last thumbnails land.
            deadline = time.monotonic() + 5
            while a.thumbs.preparing and time.monotonic() < deadline:
                root.update()
                time.sleep(0.01)
            root.update()
        assert not a.busy, 'batch did not finish'
        assert all(r['status'] == 'review' for r in a.rows)
        assert steps_sent[0] == RECIPES * STEPS

        # 1. Redraws are gathered: far fewer than the progress lines, and only a few per second.
        refreshes = a.refresh_count
        assert refreshes < steps_sent[0] / 8, (refreshes, steps_sent[0])
        assert refreshes <= took * 10 + RECIPES + 5, (refreshes, took)

        # 2. Thumbnails were prepared in the background only.
        assert decoded_on and not any(decoded_on), decoded_on
        assert all(str(a.recipes.cards[v].thumb.cget('image')) for v in ids)

        # 3. The window kept answering (generous limits for slow CI machines).
        late = sorted(1000 * (g - 0.010) for g in gaps)
        p95 = late[int(0.95 * len(late))]
        print(
            f'{refreshes} redraws for {steps_sent[0]} progress lines in {took:.1f}s; '
            f'delay median {statistics.median(late):.1f} ms, p95 {p95:.1f} ms, max {late[-1]:.1f} ms'
        )
        assert statistics.median(late) < 40, late
        assert p95 < 150, p95
        a.shutdown()
    print('ok')


if __name__ == '__main__':
    main()
