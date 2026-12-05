"""Smart clipboard check: offer recipe links she copied, without nagging or wasting work.

When the app opens or its window becomes active again, the clipboard text is read once and
reduced to a fingerprint. If it's the same text as last time (even after a restart), nothing
else happens. Only new text is parsed, and only recipes that aren't already in the list, in the
paste box, or turned down before are offered. Adding never starts a search by itself.
"""

import tkinter as tk
from tkinter import ttk
from typing import Any

from receitas.domain.clipboard import MAX_CHARS, fingerprint, message, new_recipes
from receitas.domain.parsing import parse_email
from receitas.storage.files import atomic_json, read_json
from receitas.ui.state import AppBase, Row

STATE = 'area-de-transferencia.json'


MAX_DISMISSED = 500


class ClipboardMixin(AppBase):
    """Notices recipe links copied elsewhere and offers to add them; mixed into ``App``."""

    # --- state -----------------------------------------------------------------
    def clip_state(self) -> dict[str, Any]:
        if not hasattr(self, '_clip'):
            try:
                data = read_json(self.home / STATE, {})
            except (OSError, ValueError, UnicodeError):
                data = {}
            data = data if isinstance(data, dict) else {}
            self._clip = {
                'last': str(data.get('last', '')),
                'dismissed': [str(x) for x in data.get('dismissed', []) if isinstance(x, str)][
                    -MAX_DISMISSED:
                ],
            }
        return self._clip

    def save_clip_state(self) -> None:
        try:
            atomic_json(self.home / STATE, self.clip_state())
        except OSError:
            pass  # only a convenience

    # --- building ----------------------------------------------------------------
    def build_clipboard_card(self, parent: tk.Misc) -> None:
        px = self.px
        card = self.card(parent, 'Card.TFrame')
        self.clip_card = card
        self.clip_offer: list[Row] = []
        self.clip_icon = ttk.Label(card, style='Card.TLabel')
        self.clip_icon.pack(side='left', padx=(0, px(14)))
        self.clip_text = tk.StringVar(master=self.root)
        ttk.Label(
            card, textvariable=self.clip_text, style='Card.TLabel', wraplength=px(520), justify='left'
        ).pack(side='left', fill='x', expand=True)
        self.clip_later = ttk.Button(
            card, text='Agora não', style='CardGhost.TButton', command=self.dismiss_clipboard
        )
        self.clip_later.pack(side='right', padx=(px(8), 0))
        self.clip_add = ttk.Button(
            card, text='Adicionar à lista', style='CardPrimary.TButton', command=self.accept_clipboard
        )
        self.clip_add.pack(side='right', padx=(px(8), 0))

    def watch_clipboard(self) -> None:
        """Startup check, then one check each time the window becomes active again."""
        self._clip_away = False
        self._clip_job: str | None = None
        self.root.bind('<FocusOut>', self._clip_focus_out, add='+')
        self.root.bind('<FocusIn>', self._clip_focus_in, add='+')
        self.root.after(1200, self.check_clipboard)

    def _clip_focus_out(self, _event: object = None) -> None:
        # Focus moving between our own widgets also sends FocusOut; only "nothing of ours has
        # focus" means the person went to another program.
        self.root.after_idle(lambda: setattr(self, '_clip_away', self._focus_owner() is None))

    def _focus_owner(self) -> tk.Misc | None:
        try:
            return self.root.focus_get()
        except (KeyError, tk.TclError):
            return None

    def _clip_focus_in(self, _event: object = None) -> None:
        if not getattr(self, '_clip_away', False):
            return
        self._clip_away = False
        if self._clip_job is not None:
            self.root.after_cancel(self._clip_job)
        self._clip_job = self.root.after(400, self.check_clipboard)

    # --- checking ----------------------------------------------------------------
    def read_clipboard(self) -> str:
        try:
            return self.root.clipboard_get()[:MAX_CHARS]
        except tk.TclError:
            return ''  # empty clipboard, an image, a file…

    def known_ids(self) -> set[str]:
        ids = {r['id'] for r in self.rows}
        try:
            pasted, _ = parse_email(self.input.get('1.0', 'end-1c'))
        except tk.TclError:
            pasted = []
        return ids | {r['id'] for r in pasted}

    def check_clipboard(self) -> int:
        """Returns how many new recipes were offered (0 when nothing to do)."""
        self._clip_job = None
        if not self.settings.get('clipboard_check', True) or self.busy or getattr(self, 'closed', False):
            return 0
        try:
            if self.root.grab_current() is not None:
                return 0  # a window like Configurações is open: never interrupt it
        except tk.TclError:
            return 0
        text = self.read_clipboard()
        if not text.strip():
            return 0
        state = self.clip_state()
        mark = fingerprint(text)
        if mark == state['last']:
            return 0  # same text as last time: no parsing, no question
        state['last'] = mark
        self.save_clip_state()
        fresh = new_recipes(text, self.known_ids(), state['dismissed'])
        if not fresh:
            return 0
        self.clip_offer = fresh
        self.clip_text.set(message(len(fresh)))
        self.clip_icon.configure(image=self.icon('paste', 26, self.colors['accent']))
        self.update_view()
        return len(fresh)

    def accept_clipboard(self) -> None:
        """Put the links in the paste box, like a paste. The search waits for her click."""
        fresh, self.clip_offer = self.clip_offer, []
        if fresh:
            lines = [f'https://youtu.be/{r["id"]}' + (f' ({r["name"]})' if r['name'] else '') for r in fresh]
            current = self.input.get('1.0', 'end-1c')
            joiner = '' if not current.strip() or current.endswith('\n') else '\n'
            self.input.insert('end', joiner + '\n'.join(lines) + '\n')
            self.update_placeholder()
            self.input.see('end')
            n = len(fresh)
            self.toast(
                f'{"Receita adicionada" if n == 1 else f"{n} receitas adicionadas"} ao quadro. '
                'Clique em Buscar receitas quando quiser.',
                'info',
            )
        self.update_view()

    def dismiss_clipboard(self) -> None:
        state = self.clip_state()
        state['dismissed'] = (state['dismissed'] + [r['id'] for r in self.clip_offer])[-MAX_DISMISSED:]
        self.save_clip_state()
        self.clip_offer = []
        self.update_view()
