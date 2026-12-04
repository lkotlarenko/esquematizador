"""'Você já fez esta receita': the notice in the review panel and its two choices.

After links are added, the earlier days are searched in the background (``storage/earlier``);
a recipe already made gets a calm notice on its card and, when opened, a small box with
**Abrir a de antes** and **Fazer de novo hoje**. The earlier document is never changed.
"""

from __future__ import annotations

from pathlib import Path
from tkinter import ttk
from typing import Any

from receitas.domain.text import plural
from receitas.storage.earlier import active, find_earlier, notice, open_target
from receitas.storage.recovery import diagnostic
from receitas.system.desktop import open_path
from receitas.ui import feedback
from receitas.ui.background import run_in_background
from receitas.ui.state import AppBase, Row, window


class EarlierMixin(AppBase):
    """Recipes made on an earlier day: find them, say so, open the earlier document or go ahead."""

    earlierbox: Any
    earlier_text: Any

    def build_earlier_box(self, parent: Any) -> None:
        """The box under the note in the review panel (shown only for a recipe made before)."""
        px = self.px
        self.earlierbox = self.card(parent, 'Look.TFrame')
        self.earlier_text = ttk.Label(self.earlierbox, style='Look.TLabel', justify='left')
        self.earlier_text.pack(anchor='w', fill='x')
        self.earlierbox.bind(
            '<Configure>', lambda e: self.earlier_text.configure(wraplength=max(160, e.width - px(40)))
        )
        buttons = ttk.Frame(self.earlierbox, style='Look.TFrame')
        buttons.pack(anchor='w', pady=(px(8), 0))
        ttk.Button(buttons, text='Abrir a de antes', style='Look.TButton', command=self.open_earlier).pack(
            side='left'
        )
        ttk.Button(
            buttons, text='Fazer de novo hoje', style='Look.TButton', command=self.ignore_earlier
        ).pack(side='left', padx=(px(8), 0))

    def check_earlier(self, rows: list[Row]) -> None:
        """Look for these new recipes on earlier days, away from the screen's thread."""
        ids = [r['id'] for r in rows if not r.get('earlier')]
        if not ids:
            return
        home, iso = self.home, self.iso

        def done(found: Any, error: BaseException | None) -> None:
            if error is not None:
                diagnostic(self.home, error, 'receitas de antes')  # only a convenience: carry on
                return
            if not found or self.iso != iso:
                return
            marked = []
            for vid, info in found.items():
                row = self.get(vid)
                if row is not None and not row.get('file') and not row.get('earlier'):
                    row['earlier'] = info
                    marked.append(vid)
            if not marked:
                return
            try:
                self.persist()
            except OSError as exc:
                diagnostic(self.home, exc, 'receitas de antes')
            self.refresh(marked)
            if self.current in marked:
                self.update_notebox(self.get())
            n = len(marked)
            self.toast(
                f'{plural(n, "receita")} desta lista você já fez antes. '
                f'{"Elas estão marcadas" if n != 1 else "Ela está marcada"} na lista.',
                'info',
                duration=8000,
            )

        run_in_background(window(self), lambda: find_earlier(home, ids, iso), done)

    def update_earlier(self, row: Row | None) -> None:
        """Show the box for a recipe made before (or hide it)."""
        box = getattr(self, 'earlierbox', None)
        if box is None:
            return
        earlier = active(row) if row else None
        if earlier is None:
            if box.winfo_manager():
                box.pack_forget()
            return
        self.earlier_text.configure(
            text=notice(earlier)
            + ' O documento de antes continua do jeito que está. Quer abrir aquele ou fazer outro hoje?'
        )
        if not box.winfo_manager():
            box.pack(fill='x', pady=(0, self.px(12)), after=self.notebox)

    def open_earlier(self) -> None:
        """Abrir a de antes: the file, its Google Drive link, its folder, or that day's list."""
        row = self.get()
        earlier = row.get('earlier') if row else None
        if not isinstance(earlier, dict):
            return
        kind, where = open_target(earlier)
        if kind == 'link':
            self.open_link(where)
            return
        if kind in ('file', 'folder'):
            try:
                open_path(Path(where))
                return
            except OSError as exc:
                diagnostic(self.home, exc, 'abrir documento de antes')
        day = str(earlier.get('day', ''))
        self.toast(
            'Não encontrei o documento de antes neste computador (ele pode ter sido movido ou apagado). '
            'A receita continua na lista daquele dia.',
            'info',
            action=lambda: self.change_day(day),
            action_label='Ver aquele dia',
            duration=12000,
        )

    def ignore_earlier(self) -> None:
        """Fazer de novo hoje: the notice goes away and the recipe follows the usual way."""
        row = self.get()
        if row is None or not isinstance(row.get('earlier'), dict):
            return
        previous = dict(row['earlier'])
        row['earlier'] = dict(previous, ignored=True)
        try:
            self.persist()
        except OSError as exc:
            row['earlier'] = previous
            diagnostic(self.home, exc, 'fazer de novo')
            feedback.show_error(window(self), 'disk', actions=self.error_actions(row))
            return
        self.refresh([row['id']])
        self.update_notebox(row)
