"""'Você já fez esta receita': the notice in the review panel and its choices.

After links are added, the earlier days are searched in the background (``storage/earlier``);
a recipe already made gets a calm notice on its card and, when opened, a small box with
**Abrir a de antes** and **Fazer de novo hoje**. The earlier document is never changed. With
several, one question decides for all of them (take them off the list, or make them all again).

A recipe that is still waiting on another day's list (no document yet) offers **Trazer para
hoje**, which brings it here with what was already found (no new search) and takes it off that
day, or **Deixar nas duas listas**.
"""

from __future__ import annotations

from pathlib import Path
from tkinter import ttk
from typing import Any

from receitas.domain.earlier import short_date, waiting
from receitas.domain.text import plural, word
from receitas.storage import index
from receitas.storage.earlier import active, find_earlier, notice, open_target
from receitas.storage.files import atomic_json
from receitas.storage.recovery import diagnostic, load_rows
from receitas.system.desktop import open_path
from receitas.ui import feedback
from receitas.ui.background import run_in_background
from receitas.ui.state import AppBase, Row, window
from receitas.ui.steady import on_width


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
        on_width(
            self.earlierbox, lambda width: self.earlier_text.configure(wraplength=max(160, width - px(40)))
        )
        buttons = ttk.Frame(self.earlierbox, style='Look.TFrame')
        buttons.pack(anchor='w', pady=(px(8), 0))
        self.earlier_first = ttk.Button(buttons, style='Look.TButton', command=self.earlier_first_choice)
        self.earlier_first.pack(side='left')
        self.earlier_second = ttk.Button(buttons, style='Look.TButton', command=self.ignore_earlier)
        self.earlier_second.pack(side='left', padx=(px(8), 0))

    def earlier_first_choice(self) -> None:
        """Abrir a de antes (made before) or Trazer para hoje (still waiting on another day)."""
        row = self.get()
        earlier = row.get('earlier') if row else None
        if isinstance(earlier, dict) and waiting(earlier):
            self.bring_waiting([row] if row else [])
        else:
            self.open_earlier()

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
            made = [v for v in marked if not waiting(found[v])]
            later = [v for v in marked if waiting(found[v])]
            if made:
                n = len(made)
                self.toast(
                    f'{plural(n, "receita")} desta lista você já fez antes. '
                    f'{"Elas estão marcadas" if n != 1 else "Ela está marcada"} na lista.',
                    'info',
                    action=self.choose_repeats if n > 1 else None,
                    action_label='O que fazer?',
                    duration=10000,
                )
            if later:
                n = len(later)
                self.toast(
                    f'{plural(n, "receita")} desta lista também {word(n, "está", "estão")} na lista de outro dia, '
                    'ainda sem documento.',
                    'info',
                    action=lambda: self.bring_waiting([r for r in (self.get(v) for v in later) if r]),
                    action_label='Trazer para hoje',
                    duration=12000,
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
        if waiting(earlier):
            self.earlier_text.configure(
                text=notice(earlier)
                + ' Trazendo para cá, ela vem com o que já foi encontrado (sem buscar de '
                'novo) e sai da lista daquele dia.'
            )
            self.earlier_first.configure(text='Trazer para hoje')
            self.earlier_second.configure(text='Deixar nas duas listas')
        else:
            self.earlier_text.configure(
                text=notice(earlier)
                + ' O documento de antes continua do jeito que está. Quer abrir aquele ou fazer outro hoje?'
            )
            self.earlier_first.configure(text='Abrir a de antes')
            self.earlier_second.configure(text='Fazer de novo hoje')
        if not box.winfo_manager():
            box.pack(fill='x', pady=(0, self.px(12)), after=self.notebox)

    def open_earlier(self) -> None:
        """Abrir a de antes: the file, its Google Drive link, its folder, or that day's list.

        Looking for the file runs in the background: on a Google Drive drive that is offline, just
        asking whether a file exists can take a few seconds on Windows."""
        row = self.get()
        earlier = row.get('earlier') if row else None
        if not isinstance(earlier, dict):
            return
        info = dict(earlier)

        def done(found: Any, error: BaseException | None) -> None:
            kind, where = found if error is None else ('day', str(info.get('day', '')))
            if kind == 'link':
                self.open_link(where)
                return
            if kind in ('file', 'folder'):
                try:
                    open_path(Path(where))
                    return
                except OSError as exc:
                    diagnostic(self.home, exc, 'abrir documento de antes')
            day = str(info.get('day', ''))
            self.toast(
                'Não encontrei o documento de antes neste computador (ele pode ter sido movido ou apagado). '
                'A receita continua na lista daquele dia.',
                'info',
                action=lambda: self.change_day(day),
                action_label='Ver aquele dia',
                duration=12000,
            )

        run_in_background(window(self), lambda: open_target(info), done)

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

    # --- several at once ---------------------------------------------------------------
    def repeated_rows(self) -> list[Row]:
        """Recipes on this list she already made on another day and hasn't decided about."""
        return [r for r in self.rows if (e := active(r)) is not None and not waiting(e)]

    def choose_repeats(self) -> None:
        """⋯ → Receitas que você já fez…: one question for all of them."""
        if self.busy:
            return
        rows = self.repeated_rows()
        if not rows:
            self.toast('Nenhuma receita desta lista foi feita antes.', 'info')
            return
        n = len(rows)
        names = '\n'.join(f'• {r["name"] or r["id"]} ({short_date(r["earlier"]["day"])})' for r in rows[:8])
        if n > 8:
            names += f'\n… e mais {n - 8}'
        answer = feedback.choose(
            window(self),
            f'{plural(n, "receita")} que você já fez',
            f'{"Estas receitas já viraram documento" if n != 1 else "Esta receita já virou documento"} '
            f'em outro dia:\n\n{names}\n\nOs documentos de antes continuam do jeito que estão.',
            [
                ('Tirar da lista', 'remove', 'primary'),
                ('Fazer todas de novo hoje', 'again', 'ghost'),
                ('Decidir uma por uma', None, 'ghost'),
            ],
            escape=None,
        )
        if answer == 'remove':
            self.remove_repeats(rows)
        elif answer == 'again':
            self.make_repeats_again(rows)

    def remove_repeats(self, rows: list[Row]) -> None:
        """Take these recipes off today's list (with Desfazer)."""
        before = self.rows[:]
        gone = {r['id'] for r in rows}
        self.rows = [r for r in self.rows if r['id'] not in gone]
        try:
            self.persist()
        except OSError as exc:
            self.rows = before
            diagnostic(self.home, exc, 'tirar repetidas')
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
            return
        if self.current in gone:
            self.load_editor(None)
        self.refresh()
        self.update_view()

        def undo() -> None:
            if self.busy:
                return
            here = {r['id'] for r in self.rows}
            self.rows = [r for r in before if r['id'] in gone or r['id'] in here] + [
                r for r in self.rows if r['id'] not in {b['id'] for b in before}
            ]
            try:
                self.persist()
            except OSError as exc:
                diagnostic(self.home, exc, 'desfazer repetidas')
                return
            self.refresh()
            self.update_view()

        n = len(gone)
        self.toast(f'{plural(n, "receita")} {word(n, "saiu", "saíram")} da lista.', 'undo', action=undo)

    def make_repeats_again(self, rows: list[Row]) -> None:
        """Fazer todas de novo hoje: the notices go away; they follow the usual way."""
        for r in rows:
            r['earlier'] = dict(r['earlier'], ignored=True)
        try:
            self.persist()
        except OSError as exc:
            diagnostic(self.home, exc, 'fazer de novo')
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
            return
        self.refresh([r['id'] for r in rows])
        if self.current:
            self.update_notebox(self.get())
        self.toast('Pronto: elas seguem o caminho de sempre hoje ✓', 'info')

    # --- still waiting on another day ------------------------------------------------------
    def bring_waiting(self, rows: list[Row]) -> None:
        """Trazer para hoje: each recipe comes with what was already found and leaves that day."""
        if self.busy:
            self.toast('Espere a busca terminar para trazer as receitas.', 'info')
            return
        rows = [r for r in rows if isinstance(r.get('earlier'), dict) and waiting(r['earlier'])]
        if not rows:
            return
        brought: list[tuple[str, str, list[Row]]] = []  # (id, day, that day's rows before)
        previous = {r['id']: dict(r) for r in rows}
        notices: list[str] = []
        try:
            for r in rows:
                day = str(r['earlier'].get('day', ''))
                path = self.home / 'days' / f'{day}.json'
                there = load_rows(path, notices) if day and path.is_file() else []
                old = next(
                    (x for x in there if x['id'] == r['id'] and not (x.get('file') or x.get('uploaded'))),
                    None,
                )
                if old is None:
                    r.pop('earlier', None)  # it isn't waiting there any more
                    continue
                rest = [x for x in there if x['id'] != r['id']]
                atomic_json(path, rest)
                index.refresh(self.home, day, rest)
                brought.append((r['id'], day, there))
                kept = {k: v for k, v in old.items() if k != 'earlier'}
                r.clear()
                r.update(kept)
            self.persist()
        except OSError as exc:
            diagnostic(self.home, exc, 'trazer para hoje')
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
            return
        ids = list(previous)
        self.refresh(ids)
        if self.current in ids:
            self.load_editor(self.current)
        self.update_controls()
        self.update_view()
        if not brought:
            return

        def undo() -> None:
            if self.busy:
                return
            try:
                for vid, day, there in brought:
                    path = self.home / 'days' / f'{day}.json'
                    atomic_json(path, there)
                    index.refresh(self.home, day, there)
                    row = self.get(vid)
                    if row is not None:
                        row.clear()
                        row.update(previous[vid])
                self.persist()
            except OSError as exc:
                diagnostic(self.home, exc, 'desfazer trazer para hoje')
                return
            self.refresh([vid for vid, _, _ in brought])
            if self.current:
                self.load_editor(self.current)
            self.update_view()

        n = len(brought)
        self.toast(
            'Trouxe a receita para hoje ✓ Ela vem com o que já tinha sido encontrado.'
            if n == 1
            else f'Trouxe {plural(n, "receita")} para hoje ✓ Elas vêm com o que já tinha sido encontrado.',
            'success',
            action=undo,
            action_label='Desfazer',
        )
