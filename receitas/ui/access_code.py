"""The access code box: paste, check and fix the free YouTube and Groq access codes in one place.

Used by the welcome guide (each code has its own step) and by "Corrigir código agora", the button
in the explanation shown when a code is missing or was refused. She never has to know Ctrl+V:
"Colar" pastes, and the code is checked by itself right after it arrives (a calm green "Tudo
certo!" or a gentle hint: a piece of extra text, or the other service's code by mistake).
The check runs in the background; Tk's thread never waits for the internet.
"""

from __future__ import annotations

import os
import re
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import TYPE_CHECKING

from receitas.config.store import KEY_NAMES
from receitas.config.validation import SetupError, effective_keys, normalized_key
from receitas.domain.models import SECOND_FALLBACK
from receitas.services.keys import probe_key
from receitas.ui import feedback, present, window_size
from receitas.ui.background import run_in_background
from receitas.ui.modal import belong_to, owner, run_modal
from receitas.ui.textfit import wrap_with

if TYPE_CHECKING:
    from receitas.ui.app import App

YOUTUBE, GROQ = KEY_NAMES
SERVICE = {YOUTUBE: 'do YouTube', GROQ: 'da Groq'}
# What each code looks like, to find it inside a bigger piece of copied text and to notice when
# the other service's code was pasted by mistake. Only the beginning is fixed by each service.
SHAPES = {YOUTUBE: re.compile(r'AIza[0-9A-Za-z_-]{30,60}'), GROQ: re.compile(r'gsk_[0-9A-Za-z]{20,90}')}
STARTS = {YOUTUBE: 'AIza', GROQ: 'gsk' + '_'}
WAITING = 'Cole o código aqui em cima: ele é conferido sozinho.'
CHANGED = 'Código novo colado. Conferindo num instante…'
SAVED = 'Código guardado. Quer conferir se continua funcionando? Clique em "Testar".'
OK = 'Tudo certo! Código funcionando ✓'
AUTO_CHECK_MS = 700


def found_code(kind: str, text: str) -> str:
    """The code inside a piece of copied text (extra words, quotes or spaces around it are left out)."""
    text = (text or '').strip()
    match = SHAPES[kind].search(text)
    return match.group(0) if match else text


def gentle_hint(kind: str, value: str) -> str:
    """A friendly hint about a pasted code that can't work, or '' when it looks fine."""
    value = value.strip()
    if not value:
        return ''
    other = GROQ if kind == YOUTUBE else YOUTUBE
    if value.startswith(STARTS[other]) and not value.startswith(STARTS[kind]):
        return (
            f'Este parece ser o código {SERVICE[other]}. O código {SERVICE[kind]} começa com '
            f'"{STARTS[kind]}". Copie o outro e cole aqui.'
        )
    try:
        normalized_key(value)
    except SetupError:
        return (
            'Parece que veio um pedacinho a mais junto (um espaço, aspas ou uma palavra). '
            'Copie só o código e cole de novo.'
        )
    return ''


def looks_short(value: str) -> bool:
    """Shorter than any real code: probably copied only in part (still checked if she asks)."""
    return 0 < len(value.strip()) < 20


HALF = 'O código parece estar pela metade. Volte ao site, copie o código inteiro e cole de novo.'


class AccessCodeBox:
    """Entry + "Colar" + "Mostrar" + "Testar", with a coloured answer right below.

    ``on_result(kind, code, ok)`` is called on Tk's thread when a check comes back. ``framed``
    draws its own card (on the window background); without it, it sits on a card already.
    """

    def __init__(
        self,
        app: App,
        parent: tk.Misc,
        kind: str,
        var: tk.StringVar,
        on_result: Callable[[str, str, bool], object] | None = None,
        wrap: int = 0,
        framed: bool = True,
    ) -> None:
        self.app, self.kind, self.var, self.on_result = app, kind, var, on_result
        px = app.px
        self.checking = False
        self.closed = False
        self.ok_code = ''
        self.timer: str | None = None
        # A card of its own on the window background; on a page that is already a card
        # (Configurações), just the same surface.
        self.frame = app.card(parent, 'Card.TFrame') if framed else ttk.Frame(parent, style='Surface.TFrame')
        ttk.Label(self.frame, text=f'Seu código {SERVICE[kind]}', style='CardTitle.TLabel').pack(anchor='w')
        row = ttk.Frame(self.frame, style='Surface.TFrame')
        row.pack(fill='x', pady=(px(8), 0))
        self.entry = ttk.Entry(row, textvariable=var, show='•', style='Card.TEntry')
        self.test_button = ttk.Button(row, text='Testar', style='Card.TButton', command=self.check)
        self.test_button.pack(side='right', padx=(px(8), 0))
        self.shown = tk.BooleanVar(self.frame, value=False)
        ttk.Checkbutton(
            row,
            text='  Mostrar',
            variable=self.shown,
            style='CardSwitch.TCheckbutton',
            command=lambda: self.entry.configure(show='' if self.shown.get() else '•'),
        ).pack(side='right', padx=(px(8), 0))
        self.paste_button = ttk.Button(row, text='Colar', style='CardPrimary.TButton', command=self.paste)
        self.paste_button.pack(side='right', padx=(px(8), 0))
        # The box goes last, so at large text sizes it is the one that narrows (never a button).
        self.entry.pack(side='left', fill='x', expand=True)
        # The answer: always there (no jump when it changes), tinted by how it went.
        self.answer = ttk.Frame(self.frame, style='Inset.TFrame', padding=(px(10), px(8)))
        self.answer.pack(fill='x', pady=(px(10), 0))
        self.answer.columnconfigure(1, weight=1)
        self.answer_icon = ttk.Label(self.answer, style='Inset.TLabel')
        self.answer_icon.grid(row=0, column=0, sticky='n', padx=(0, px(8)))
        # Always room for two lines (an empty, invisible label under the text): going from a
        # two-line hint to a one-line "Tudo certo!" never moves anything below it.
        self.answer_room = ttk.Label(self.answer, text='\n', style='Inset.TLabel')
        self.answer_room.grid(row=0, column=1, sticky='nw')
        # A code already saved is only checked when she asks ("Testar"): opening a window never
        # sends it anywhere by itself.
        self.message = tk.StringVar(self.frame, value=SAVED if var.get().strip() else WAITING)
        self.answer_text = ttk.Label(
            self.answer,
            textvariable=self.message,
            style='Inset.TLabel',
            justify='left',
            wraplength=wrap or px(460),
        )
        self.answer_text.grid(row=0, column=1, sticky='nwe')
        # The answer wraps to the box's own width (it changes with the window).
        wrap_with(self.answer_text, self.answer, inset=px(54), minimum=120)
        self.tone('neutral')
        self.locked = bool(os.environ.get(kind))
        if self.locked:
            self.entry.configure(state='readonly')
            for b in (self.paste_button, self.test_button):
                b.configure(state='disabled')
            self.message.set(
                'Este código foi colocado por quem instalou o programa e não precisa ser mudado.'
            )
        self.trace = var.trace_add('write', self._edited)
        self.frame.bind('<Destroy>', self._destroyed, add='+')

    # --- look --------------------------------------------------------------------------------
    def tone(self, how: str) -> None:
        """'ok' (green), 'problem' (rose), 'busy' or 'neutral' (soft grey)."""
        c = self.app.colors
        frame, label, icon, color = {
            'ok': ('Ready.TFrame', 'Ready.TLabel', 'sparkle', c['ready_ink']),
            'problem': ('Attention.TFrame', 'Attention.TLabel', 'alert', c['attention_ink']),
            'busy': ('Inset.TFrame', 'Inset.TLabel', 'clock', c['muted']),
            'neutral': ('Inset.TFrame', 'Inset.TLabel', 'help', c['muted']),
        }[how]
        self.state = how
        self.answer.configure(style=frame)
        self.answer_text.configure(style=label)
        self.answer_room.configure(style=label)
        self.answer_icon.configure(style=label, image=self.app.icon(icon, self.app.px(18), color))

    def say(self, text: str, how: str) -> None:
        """Show this answer, tinted by how it went."""
        self.message.set(text)
        self.tone(how)

    # --- actions -----------------------------------------------------------------------------
    def paste(self) -> None:
        """ "Colar": the clipboard's code goes in (only the code, if more text came along) and is checked."""
        try:
            text = self.frame.clipboard_get()
        except tk.TclError:
            text = ''
        if not text.strip():
            self.say(
                'Ainda não há nada copiado. No site, clique no botão de copiar ao lado do código.', 'problem'
            )
            return
        self.var.set(found_code(self.kind, text))
        self.check()

    def _edited(self, *_: object) -> None:
        if self.closed:
            return
        if self.timer is not None:
            self.frame.after_cancel(self.timer)
            self.timer = None
        value = self.var.get().strip()
        self.ok_code = ''
        if not value:
            self.say(WAITING, 'neutral')
            return
        hint = gentle_hint(self.kind, value)
        if hint:
            self.say(hint, 'problem')
            return
        if looks_short(value):
            self.say(HALF, 'problem')  # "Testar" still checks it, if she is sure
            return
        self.say(CHANGED, 'neutral')
        self.timer = self.frame.after(AUTO_CHECK_MS, self.check)

    def models(self) -> list[str]:
        """The AI models the Groq code must reach (a model with an automatic fallback isn't required)."""
        s = self.app.settings
        wanted = [s['model']]
        if s.get('cleanup_pass') and s.get('cleanup_model') not in SECOND_FALLBACK:
            wanted.append(s['cleanup_model'])
        return wanted

    def check(self) -> None:
        """Check the code in the background (one check at a time)."""
        self.timer = None
        if self.checking or self.closed or self.locked:
            return
        value = self.var.get().strip()
        if not value:
            self.say('Cole o código antes de testar.', 'problem')
            return
        hint = gentle_hint(self.kind, value)
        if hint:
            self.say(hint, 'problem')
            return
        code = normalized_key(value)
        self.checking = True
        self.test_button.configure(state='disabled')
        self.say('Conferindo o código… um instantinho.', 'busy')
        models = self.models() if self.kind == GROQ else []

        def done(result: tuple[bool, str] | None, error: BaseException | None) -> None:
            self.answered(code, result if error is None else None)

        kind = self.kind  # plain values only: the thread must never hold the box (or its Tk variables)
        run_in_background(self.app, lambda: probe_key(kind, code, models), done, poll_ms=100)

    def answered(self, code: str, result: tuple[bool, str] | None) -> None:
        """The check came back (on Tk's thread)."""
        if self.closed:
            return
        self.checking = False
        self.test_button.configure(state='normal')
        ok, text = result or (False, 'Não deu para conferir agora. Confira a internet e clique em Testar.')
        if code != self.var.get().strip():
            self._edited()  # she changed it meanwhile: the new one is checked instead
            return
        self.ok_code = code if ok else ''
        self.say(text, 'ok' if ok else 'problem')
        if self.on_result is not None:
            self.on_result(self.kind, code, ok)

    def _destroyed(self, event: tk.Event) -> None:
        if event.widget is not self.frame:
            return
        self.closed = True
        try:
            self.var.trace_remove('write', self.trace)
        except tk.TclError:
            pass


class FixAccessCode:
    """ "Corrigir código agora": a small window to paste, check and save one code, then go on."""

    def __init__(self, app: App, kind: str, then: Callable[[], object] | None = None) -> None:
        self.app, self.kind, self.then = app, kind, then
        px = app.px
        self.window = w = tk.Toplevel(app.root)
        present.prepare(app, w)  # out of sight until it is complete
        w.title(f'Código de acesso {SERVICE[kind]}')
        belong_to(w, owner(app))
        w.resizable(False, False)
        w.configure(bg=app.colors['bg'])
        outer = ttk.Frame(w, padding=app.space('xl'))
        outer.pack(fill='both', expand=True)
        buttons = ttk.Frame(outer)
        buttons.pack(side='bottom', fill='x', pady=(px(18), 0))
        ttk.Label(outer, text=f'Corrigir o código de acesso {SERVICE[kind]}', style='Section.TLabel').pack(
            anchor='w'
        )
        ttk.Label(
            outer,
            text=(
                'Copie o código no site e clique em "Colar". Ele é conferido na hora.'
                if kind == YOUTUBE
                else 'Copie o código no site da Groq e clique em "Colar". Ele é conferido na hora.'
            ),
            wraplength=px(480),
            justify='left',
        ).pack(anchor='w', pady=(px(6), px(12)))
        self.var = tk.StringVar(w, value=app.local_keys.get(kind) or app.keys.get(kind) or '')
        self.box = AccessCodeBox(app, outer, kind, self.var, wrap=px(430))
        self.box.frame.pack(fill='x')
        ttk.Button(outer, text='Ver passo a passo', style='Next.Link.TButton', command=self.walkthrough).pack(
            anchor='w', pady=(px(10), 0)
        )
        self.save_button = ttk.Button(buttons, text='Salvar', style='Primary.TButton', command=self.save)
        self.save_button.pack(side='right')
        ttk.Button(buttons, text='Cancelar', style='Ghost.TButton', command=self.close).pack(
            side='right', padx=(0, px(8))
        )
        w.protocol('WM_DELETE_WINDOW', self.close)
        w.bind('<Escape>', lambda e: self.close())
        window_size.centre(w, owner(app))
        present.present(app, w)
        if self.var.get().strip() and not self.box.locked:
            self.box.check()  # the code she has now: is it still good?

    def walkthrough(self) -> None:
        """The welcome guide, on this code's own step (how to get one, free)."""
        self.close()
        self.app.onboarding(start=2 if self.kind == YOUTUBE else 3)

    def save(self) -> bool:
        """Save the code (only this one), then go on with what had stopped."""
        if self.box.checking:
            self.box.say('Espere a conferência terminar, é rapidinho.', 'busy')
            return False
        try:
            code = normalized_key(found_code(self.kind, self.var.get()))
        except SetupError:
            self.box.say(
                gentle_hint(self.kind, self.var.get()) or 'Copie só o código e cole de novo.', 'problem'
            )
            return False
        if not code:
            self.box.say('Cole o código antes de salvar.', 'problem')
            return False
        if self.box.ok_code != code and not feedback.ask(
            self.app,
            'O código ainda não foi conferido',
            'Sem a conferência, não dá para saber se ele vai funcionar. Salvar assim mesmo?',
            confirm='Salvar assim mesmo',
            cancel='Voltar',
        ):
            return False
        keys = dict(self.app.local_keys, **{self.kind: code})
        try:
            self.app.store.save(self.app.settings, keys)
        except OSError:
            feedback.show_error(self.app, 'disk')
            return False
        self.app.local_keys = keys
        self.app.keys = effective_keys(keys)
        self.app.update_mode()
        self.close()
        self.app.toast('Código de acesso salvo ✓')
        if self.then is not None:
            self.app.root.after_idle(self.then)
        return True

    def close(self) -> None:
        """Close without saving."""
        if self.window.winfo_exists():
            self.window.destroy()


def fix_access_code(app: App, kind: str, then: Callable[[], object] | None = None) -> FixAccessCode:
    """Open "Corrigir código agora" and wait for it (modal), like the other questions."""
    dialog = FixAccessCode(app, kind, then)
    if dialog.window.winfo_exists():  # it may already be done (closed while it was opening)
        run_modal(app, dialog.window, focus=dialog.box.paste_button)
    return dialog
