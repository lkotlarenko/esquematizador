"""The window stays responsive during a heavy batch (audio-style progress on many recipes).

Guards against the 3.6 lag: every progress line used to redraw every card. The main check counts
redraws (stable on any computer); the timing check uses generous limits so slow CI machines pass.
"""

import cProfile
import faulthandler
import io
import pstats
import statistics
import tempfile
import threading
import time
import tkinter as tk
from datetime import date
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from receitas.domain import seasons
from receitas.domain.parsing import parse_email
from receitas.ui import assets
from receitas.ui.app import App

RECIPES = 30
STEPS = 50  # progress lines per recipe, like yt-dlp's "[download]  37.2%"


def main():
    # If anything ever hangs on a CI machine, print where instead of a silent timeout.
    faulthandler.dump_traceback_later(100, exit=True)
    # Christmas week: the seasonal band is on, so this also proves it adds no lag.
    with patch.object(seasons, 'today', lambda: date(2026, 12, 24)), tempfile.TemporaryDirectory() as d:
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

        def idle_baseline(seconds=1.5):
            """The same heartbeat under Tk's own main loop with nothing running."""
            samples, prev = [], [time.perf_counter()]

            def tick():
                now = time.perf_counter()
                samples.append(now - prev[0])
                prev[0] = now
                root.after(10, tick)

            root.after(10, tick)
            root.after(int(seconds * 1000), root.quit)
            root.mainloop()  # like the real app: Tk waits for events with Python's lock released
            return sorted(1000 * (g - 0.010) for g in samples[1:])

        def run_until_idle(limit=90):
            """Tk's main loop (as in the real app) until the batch is over."""
            started = time.perf_counter()

            def watch():
                if not a.busy or time.perf_counter() - started > limit:
                    root.quit()
                else:
                    root.after(50, watch)

            root.after(50, watch)
            root.mainloop()

        with (
            patch('receitas.ui.cards.assets.thumbnail', watched),
            patch('receitas.ui.workers.search.youtube', fetch),
            patch('receitas.services.pipeline.extract', ex),
            patch('receitas.services.listen.fallback', fallback),
            patch('receitas.services.pipeline.finish_list', lambda r, s, src: r),
        ):
            a.refresh()
            root.after(1000, root.quit)
            root.mainloop()
            idle = idle_baseline()
            a.refresh_count = 0
            last[0] = time.perf_counter()
            profile = cProfile.Profile()  # the window's own thread only: shown if the test fails
            a.process()
            root.after(10, beat)
            started = time.perf_counter()
            profile.enable()
            run_until_idle()
            profile.disable()
            took = time.perf_counter() - started
            # Let the last thumbnails land.
            deadline = time.monotonic() + 5
            while a.thumbs.preparing and time.monotonic() < deadline:
                root.update()
                time.sleep(0.01)
            root.update()
        assert not a.busy, 'batch did not finish'
        assert all(r['status'] == 'review' for r in a.rows)
        assert a.active_season == 'natal' and a.season_band.items
        assert steps_sent[0] == RECIPES * STEPS

        # 1. Redraws are gathered: far fewer than the progress lines, and only a few per second.
        refreshes = a.refresh_count
        assert refreshes < steps_sent[0] / 8, (refreshes, steps_sent[0])
        assert refreshes <= took * 10 + RECIPES + 5, (refreshes, took)

        # 2. Thumbnails were prepared in the background only.
        assert decoded_on and not any(decoded_on), decoded_on
        assert all(str(a.recipes.cards[v].thumb.cget('image')) for v in ids)

        # 3. The window kept answering, compared with this same machine at rest (CI timers differ a lot).
        late = sorted(1000 * (g - 0.010) for g in gaps[1:])
        p95 = late[int(0.95 * len(late))]
        idle_median = statistics.median(idle) if idle else 0.0
        idle_p95 = idle[int(0.95 * len(idle))] if idle else 0.0
        print(
            f'{refreshes} redraws for {steps_sent[0]} progress lines in {took:.1f}s; '
            f'delay median {statistics.median(late):.1f} ms (idle {idle_median:.1f}), '
            f'p95 {p95:.1f} ms (idle {idle_p95:.1f}), max {late[-1]:.1f} ms'
        )
        report = io.StringIO()
        pstats.Stats(profile, stream=report).sort_stats('tottime').print_stats(18)
        pstats.Stats(profile, stream=report).sort_stats('cumtime').print_stats(25)
        print(report.getvalue()[:12000])
        assert statistics.median(late) < idle_median + 60, (statistics.median(late), idle_median)
        assert p95 < idle_p95 + 200, (p95, idle_p95)
        a.shutdown()
    print('ok')


if __name__ == '__main__':
    main()
