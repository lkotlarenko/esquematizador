"""Run slow work off the screen's thread and come back to it with the result.

Tk is single-threaded: only the main thread may touch widgets. ``run_in_background`` runs ``job``
in a daemon thread and calls ``done(result, error)`` back on the Tk thread (by polling with
``after``), so callers never need their own thread + queue + timer plumbing.
"""

import threading


def run_in_background(app, job, done, poll_ms=60):
    """Start ``job()`` in a thread; later call ``done(result, None)`` or ``done(None, error)`` on the Tk thread.

    Returns the thread. If the app closes first, ``done`` is simply never called.
    """
    box = []

    def work():
        try:
            box.append((job(), None))
        except Exception as exc:  # handed to ``done``, which decides how to explain it
            box.append((None, exc))

    def check():
        if getattr(app, 'closed', False):
            return
        if box:
            done(*box[0])
        else:
            app.root.after(poll_ms, check)

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    app.root.after(poll_ms, check)
    return thread
