"""Gentle feedback: toasts, friendly questions and the three-part error window.

* ``toast``: a short confirmation in the corner ("3 documentos criados ✓"),
  optionally with a "Desfazer" button.
* ``choose`` / ``ask``: themed questions instead of the system message boxes.
* ``show_error``: "O que aconteceu · Por que isso costuma acontecer · O que
  tentar agora", with action buttons and hidden technical details.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Collection
from functools import partial
from tkinter import ttk
from typing import TYPE_CHECKING, Any

from receitas.errors import (
    CHOOSE_DRIVE_FOLDER,
    CHOOSE_FOLDER,
    FIX_GROQ,
    FIX_YOUTUBE,
    FIXES,
    OPEN_AI,
    OPEN_DATA,
    OPEN_DRIVE,
    OPEN_KEYS,
    OPEN_SETTINGS,
    OPEN_VIDEO,
    RECONNECT_DRIVE,
    RETRY,
    AppError,
    Friendly,
    describe,
    private_free,
    support_report,
    technical_details,
)
from receitas.ui import present, window_size
from receitas.ui.modal import belong_to, owner, run_modal
from receitas.ui.motion import ease_in_cubic

if TYPE_CHECKING:
    from receitas.ui.app import App

ACTION_LABELS = {
    RECONNECT_DRIVE: 'Reconectar Google Drive agora',
    FIX_YOUTUBE: 'Corrigir código agora',
    FIX_GROQ: 'Corrigir código agora',
    CHOOSE_FOLDER: 'Escolher pasta agora',
    CHOOSE_DRIVE_FOLDER: 'Escolher pasta agora',
    RETRY: 'Tentar novamente',
    OPEN_SETTINGS: 'Abrir Configurações',
    OPEN_KEYS: 'Abrir Configurações',
    OPEN_AI: 'Abrir Configurações',
    OPEN_DRIVE: 'Abrir Configurações',
    OPEN_VIDEO: 'Abrir vídeo',
    OPEN_DATA: 'Abrir pasta de dados',
}


def _dialog(app: App, title: str) -> tuple[tk.Toplevel, ttk.Frame, ttk.Frame]:
    """A themed, centred dialog window with a body and a button row."""
    w = tk.Toplevel(app.root)
    present.prepare(app, w)  # out of sight until ``_show_centered``
    w.title(title)
    belong_to(w, owner(app))
    w.resizable(False, False)
    w.configure(bg=app.colors['bg'])
    outer = ttk.Frame(w, padding=app.space('xl'))
    outer.pack(fill='both', expand=True)
    buttons = ttk.Frame(outer)
    buttons.pack(side='bottom', fill='x', pady=(app.px(22), 0))
    return w, outer, buttons


def _show_centered(app: App, w: tk.Toplevel) -> None:
    """Centre ``w`` over the window it belongs to (the open dialog, if any) and show it, finished."""
    window_size.centre(w, owner(app))
    present.present(app, w)
    w.lift()


def choose(
    app: App,
    title: str,
    message: str,
    options: list[tuple[str, Any, str]],
    icon: str = 'help',
    default: int = 0,
    escape: Any = None,
) -> Any:
    """Ask a question; ``options`` is a list of (label, value, kind). Returns the chosen value.

    ``kind`` is 'primary', 'ghost' or 'danger'. Closing the window returns ``escape``.
    """
    w, outer, buttons = _dialog(app, title)
    head = ttk.Frame(outer)
    head.pack(fill='x')
    tone = app.colors['attention_ink'] if icon == 'alert' else app.colors['accent']
    ttk.Label(head, image=app.icon(icon, 30, tone)).pack(side='left', anchor='n', padx=(0, app.px(14)))
    text = ttk.Frame(head)
    text.pack(side='left', fill='x', expand=True)
    ttk.Label(text, text=title, style='Section.TLabel', wraplength=app.px(420)).pack(anchor='w')
    ttk.Label(text, text=message, wraplength=app.px(420), justify='left').pack(
        anchor='w', pady=(app.px(8), 0)
    )
    result: dict[str, Any] = {'value': escape}

    def pick(value: Any) -> None:
        result['value'] = value
        w.destroy()

    widgets: list[ttk.Button] = []
    for label, value, kind in reversed(options):
        style = {'primary': 'Primary.TButton', 'danger': 'Danger.TButton'}.get(kind, 'Ghost.TButton')
        b = ttk.Button(buttons, text=label, style=style, command=partial(pick, value))
        b.pack(side='right', padx=(app.px(8), 0))
        widgets.append(b)
    widgets.reverse()
    w.protocol('WM_DELETE_WINDOW', lambda: pick(escape))
    w.bind('<Escape>', lambda e: pick(escape))
    w.bind('<Return>', lambda e: pick(options[default][1]))
    _show_centered(app, w)
    run_modal(app, w, focus=widgets[default])
    return result['value']


def ask(
    app: App,
    title: str,
    message: str,
    confirm: str = 'Sim',
    cancel: str = 'Agora não',
    danger: bool = False,
    icon: str = 'help',
) -> bool:
    """Yes/no question. Returns True only when the person confirms."""
    return bool(
        choose(
            app,
            title,
            message,
            [(confirm, True, 'danger' if danger else 'primary'), (cancel, False, 'ghost')],
            icon='alert' if danger else icon,
            escape=False,
        )
    )


class CompareDialog:
    """Two lists side by side with a question, e.g. "Agora no Word" vs "Lista nova".

    ``changed`` lines of the left list are highlighted (the ones she wrote or changed).
    The answer is the value of the chosen option; closing the window answers ``escape``.
    """

    def __init__(
        self,
        app: App,
        title: str,
        message: str,
        left: tuple[str, list[str]],
        right: tuple[str, list[str]],
        options: list[tuple[str, bool, str]],
        changed: Collection[int] = (),
        escape: bool | None = None,
    ) -> None:
        self.app, self.result, self.escape = app, escape, escape
        w, outer, buttons = _dialog(app, title)
        self.window = w
        w.resizable(True, True)
        px = app.px
        ttk.Label(outer, text=title, style='Section.TLabel', wraplength=px(620)).pack(anchor='w')
        ttk.Label(outer, text=message, wraplength=px(620), justify='left').pack(
            anchor='w', pady=(px(8), px(12))
        )
        columns = ttk.Frame(outer)
        columns.pack(fill='both', expand=True)
        self.boxes: list[tk.Text] = []
        for col, (heading, lines) in enumerate((left, right)):
            frame = ttk.Frame(columns)
            frame.grid(row=0, column=col, sticky='nsew', padx=(0, px(10)) if col == 0 else 0)
            columns.columnconfigure(col, weight=1, uniform='side')
            ttk.Label(frame, text=heading, style='Small.TLabel').pack(anchor='w', pady=(0, px(4)))
            box = app.textbox(frame, height=min(14, max(5, len(lines) + 1)), readonly=True)
            box.configure(width=34, state='normal')
            box.tag_configure('changed', background=app.colors['look_bg'], foreground=app.colors['look_ink'])
            for i, line in enumerate(lines):
                box.insert(
                    'end',
                    line + ('\n' if i < len(lines) - 1 else ''),
                    ('changed',) if col == 0 and i in changed else (),
                )
            box.configure(state='disabled')
            self.boxes.append(box)
        columns.rowconfigure(0, weight=1)
        self.buttons: list[ttk.Button] = []
        for label, value, kind in reversed(options):
            style = {'primary': 'Primary.TButton', 'danger': 'Danger.TButton'}.get(kind, 'Ghost.TButton')
            b = ttk.Button(buttons, text=label, style=style, command=partial(self.answer, value))
            b.pack(side='right', padx=(px(8), 0))
            self.buttons.append(b)
        self.buttons.reverse()
        w.protocol('WM_DELETE_WINDOW', lambda: self.answer(escape))
        w.bind('<Escape>', lambda e: self.answer(escape))
        _show_centered(app, w)
        self.buttons[0].focus_set()

    def answer(self, value: bool | None) -> None:
        """Close the dialog with this answer."""
        self.result = value
        if self.window.winfo_exists():
            self.window.destroy()


def compare(
    app: App,
    title: str,
    message: str,
    left: tuple[str, list[str]],
    right: tuple[str, list[str]],
    options: list[tuple[str, bool, str]],
    changed: Collection[int] = (),
    escape: bool | None = None,
) -> bool | None:
    """Show a CompareDialog and wait for the answer."""
    dialog = CompareDialog(app, title, message, left, right, options, changed, escape)
    run_modal(app, dialog.window, focus=dialog.buttons[0])
    return dialog.result


def show_error(
    app: App,
    error: AppError | str,
    actions: dict[str, Callable[..., object]] | None = None,
    title: str | None = None,
) -> ErrorDialog:
    """The calm three-part error window. ``error`` is an AppError or a kind string.

    ``actions`` maps action ids (see receitas.errors) to callbacks; only the ones
    offered for this kind *and* provided here become buttons. A fix (``errors.FIXES``, such as
    "Reconectar Google Drive agora") is called with what to do once it worked: the RETRY callback
    given here, or None.
    """
    kind = getattr(error, 'kind', error if isinstance(error, str) else 'unexpected')
    friendly = describe(kind)
    details = technical_details(error) if isinstance(error, BaseException) else ''
    message = str(error) if isinstance(error, AppError) else ''
    app.last_error = {'kind': kind, 'details': details}
    dialog = ErrorDialog(app, friendly, details, actions or {}, title=title, message=message, kind=kind)
    return dialog


# Problems where "Copiar detalhes" is always offered (someone helping her needs the exact reason).
ALWAYS_COPY = {'youtube_blocked', 'audio_failed', 'audio_refused', 'audio_unavailable', 'unexpected'}


def report_for(app: Any, kind: str, details: str) -> str:
    """What "Copiar detalhes" puts on the clipboard: versions and the reason, nothing personal."""
    import platform

    from receitas import __version__

    extra = ''
    if kind.startswith(('youtube', 'audio', 'components')):
        try:
            from receitas.services.components import Components

            extra = 'Peça de ouvir: ' + str(Components(app.home).state().get('ytdlp') or 'não baixada')
        except Exception:  # only a courtesy line
            extra = ''
    system = f'{platform.system()} {platform.release()}'.strip()
    return support_report(kind, details, __version__, system, extra)


class ErrorDialog:
    """What happened, why it usually happens and what to try now, with the matching buttons."""

    def __init__(
        self,
        app: App,
        friendly: Friendly,
        details: str,
        actions: dict[str, Callable[..., object]],
        title: str | None = None,
        message: str = '',
        kind: str = '',
    ) -> None:
        self.app = app
        self.kind = kind
        self.details = details
        w, outer, buttons = _dialog(app, title or friendly.title)
        self.window = w
        c = app.colors
        head = ttk.Frame(outer)
        head.pack(fill='x')
        ttk.Label(head, image=app.icon('alert', 34, c['attention_ink'])).pack(
            side='left', padx=(0, app.px(14))
        )
        ttk.Label(head, text=title or friendly.title, style='Section.TLabel', wraplength=app.px(440)).pack(
            side='left', anchor='w'
        )
        wrap = app.px(480)
        what = message if message and message != friendly.short else friendly.what
        for heading, body in (
            ('O que aconteceu', what),
            ('Por que isso costuma acontecer', friendly.why),
        ):
            ttk.Label(outer, text=heading, style='Small.TLabel').pack(anchor='w', pady=(app.px(16), 0))
            ttk.Label(outer, text=body, wraplength=wrap, justify='left').pack(anchor='w', pady=(app.px(2), 0))
        ttk.Label(outer, text='O que tentar agora', style='Small.TLabel').pack(
            anchor='w', pady=(app.px(16), 0)
        )
        for i, step in enumerate(friendly.steps, 1):
            row = ttk.Frame(outer)
            row.pack(fill='x', pady=(app.px(3), 0))
            ttk.Label(row, text=f'{i}.', style='Sub.TLabel').pack(
                side='left', anchor='n', padx=(0, app.px(6))
            )
            ttk.Label(row, text=step, wraplength=wrap - app.px(24), justify='left').pack(
                side='left', anchor='w'
            )
        self.details_frame: ttk.Frame | None = None
        self.copy_button: ttk.Button | None = None
        if details or kind in ALWAYS_COPY:
            links = ttk.Frame(outer)
            links.pack(fill='x', pady=(app.px(14), 0))
            self.copy_button = ttk.Button(
                links, text='Copiar detalhes', style='Link.TButton', command=self.copy_details
            )
            self.copy_button.pack(side='left')
        if details:
            self.toggle = ttk.Button(
                links, text='Mostrar detalhes técnicos', style='Link.TButton', command=self.toggle_details
            )
            self.toggle.pack(side='left', padx=(app.px(16), 0))
            self.details_frame = ttk.Frame(outer)
            text = tk.Text(self.details_frame, height=3, width=1, wrap='word', relief='flat', borderwidth=0)
            text.insert('1.0', private_free(details))
            text.configure(
                state='disabled', bg=c['surface_alt'], fg=c['muted'], font=app.smallfont, padx=8, pady=6
            )
            text.pack(fill='x')
        self.buttons: dict[str, ttk.Button] = {}
        ttk.Button(buttons, text='Fechar', style='Ghost.TButton', command=self.close).pack(side='right')
        shown: set[str] = set()
        for action in friendly.actions:
            callback = actions.get(action)
            label = ACTION_LABELS[action]
            if callback is None or label in shown:
                continue
            shown.add(label)
            b = ttk.Button(
                buttons,
                text=label,
                style='Primary.TButton' if not self.buttons else 'TButton',
                command=partial(self.fix, callback, actions.get(RETRY))
                if action in FIXES
                else partial(self.run, callback),
            )
            b.pack(side='right', padx=(0, app.px(8)))
            self.buttons[action] = b
        w.protocol('WM_DELETE_WINDOW', self.close)
        w.bind('<Escape>', lambda e: self.close())
        _show_centered(app, w)
        (next(iter(self.buttons.values())) if self.buttons else w).focus_set()

    def copy_details(self) -> str:
        """Put the versions and the exact reason on the clipboard (for whoever helps her)."""
        text = report_for(self.app, self.kind or 'unexpected', self.details)
        try:
            self.window.clipboard_clear()
            self.window.clipboard_append(text)
            if self.copy_button is not None:
                self.copy_button.configure(text='Detalhes copiados ✓')
        except tk.TclError:
            pass
        return text

    def toggle_details(self) -> None:
        """Show or hide the technical details (for someone helping her)."""
        if self.details_frame is None:
            return
        if self.details_frame.winfo_manager():
            self.details_frame.pack_forget()
            self.toggle.configure(text='Mostrar detalhes técnicos')
        else:
            self.details_frame.pack(fill='x', pady=(self.app.px(6), 0), after=self.toggle.master)
            self.toggle.configure(text='Ocultar detalhes técnicos')

    def run(self, callback: Callable[[], object]) -> None:
        """Close the window, then run the chosen action (e.g. open Configurações)."""
        self.close()
        callback()

    def fix(self, callback: Callable[..., object], then: Callable[[], object] | None) -> None:
        """Close the window, then fix the problem right here; ``then`` runs once it worked."""
        self.close()
        callback(then)

    def close(self) -> None:
        """Close the window if it is still open."""
        if self.window.winfo_exists():
            self.window.destroy()


class Toaster:
    """Short confirmations stacked in the lower-right corner of the main window."""

    def __init__(self, app: App) -> None:
        self.app = app
        self.holder = ttk.Frame(app.root)
        self.history: list[str] = []
        self.active: list[dict[str, Any]] = []
        self.leaving: ttk.Frame | None = None
        self.lift_y = 0

    def show(
        self,
        text: str,
        kind: str = 'success',
        action: Callable[..., Any] | None = None,
        action_label: str = 'Desfazer',
        duration: int | None = None,
    ) -> dict[str, Any]:
        """Show a short message at the bottom of the window; returns its record.

        ``action`` adds a button (e.g. Desfazer); the toast leaves by itself after ``duration`` ms.
        """
        app = self.app
        c = app.colors
        icon = {'success': 'check', 'info': 'sparkle', 'warning': 'alert', 'undo': 'trash'}.get(kind, 'check')
        original = text
        if icon == 'check':
            text = text.rstrip(' ✓')  # the icon already shows the check mark
        frame = self.app.card(self.holder, 'Toast.TFrame')
        ttk.Label(frame, image=app.icon(icon, 18, c['toast_ink']), style='Toast.TLabel').pack(
            side='left', padx=(0, app.px(10))
        )
        ttk.Label(frame, text=text, style='Toast.TLabel', wraplength=app.px(360)).pack(side='left')
        record = {'text': text, 'frame': frame, 'action': action}
        if action:
            ttk.Button(
                frame, text=action_label, style='Toast.TButton', command=lambda: self._act(record)
            ).pack(side='left', padx=(app.px(14), 0))
        frame.pack(side='bottom', anchor='e')
        self.history.append(original)
        self.active.append(record)
        self._space_out()
        footer = getattr(app, 'footer', None)
        lift = app.px(12) if footer is not None and footer.winfo_ismapped() else app.px(24)
        leaving = self.leaving
        motion = getattr(app, 'motion', None)
        if leaving is not None:
            # A toast was sliding away when this one arrived: finish that at once.
            self.leaving = None
            if motion is not None:
                motion.cancel('toast')
            if leaving.winfo_exists():
                leaving.destroy()
        first = not self.holder.winfo_manager()
        slides = first and motion is not None and not motion.reduced()
        rise = app.px(28)
        # Bottom centre, over the status line: never on top of the buttons in the corners. It is
        # placed where its slide begins, not where it ends (it flashed there for one frame).
        self.holder.place(relx=0.5, rely=1.0, x=0, y=rise - lift if slides else -lift, anchor='s')
        self.holder.lift()
        self.lift_y = -lift
        if slides and motion is not None:
            # Slide up into place (one container moves; nothing is redrawn).
            motion.tween(rise, 0, 200, lambda v: self.holder.place_configure(y=self.lift_y + v), key='toast')
        delay = duration or (10000 if action else 3500)
        record['timer'] = app.root.after(delay, lambda: self._dismiss(record))
        return record

    def _act(self, record: dict[str, Any]) -> None:
        action = record.get('action')
        self._dismiss(record)
        if action:
            action()

    def _dismiss(self, record: dict[str, Any]) -> None:
        if record in self.active:
            self.active.remove(record)
            try:
                self.app.root.after_cancel(record['timer'])
            except (tk.TclError, KeyError, ValueError):
                pass
            motion = getattr(self.app, 'motion', None)
            if not self.active and motion is not None and self.holder.winfo_manager():
                # The last toast slides down and out, then goes away.
                frame = record['frame']
                y = self.lift_y

                self.leaving = frame

                def gone() -> None:
                    self.leaving = None
                    if frame.winfo_exists():
                        frame.destroy()
                    if not self.active and self.holder.winfo_exists():
                        self.holder.place_forget()

                motion.tween(
                    0,
                    self.app.px(28),
                    140,
                    lambda v: self.holder.place_configure(y=y + v),
                    gone,
                    ease=ease_in_cubic,
                    key='toast',
                )
                return
            if record['frame'].winfo_exists():
                record['frame'].destroy()
            self._space_out()
        if not self.active and self.holder.winfo_exists():
            self.holder.place_forget()

    def _space_out(self) -> None:
        """A gap only *between* stacked toasts: a gap above or below one would show as a strip of
        the window's colour over whatever is behind it (Tk can't make it see-through)."""
        for i, record in enumerate(self.active):
            frame = record['frame']
            if frame.winfo_exists():
                frame.pack_configure(pady=(0, self.app.px(8)) if i else 0)

    def dismiss_all(self) -> None:
        """Close every toast now."""
        for record in list(self.active):
            self._dismiss(record)
