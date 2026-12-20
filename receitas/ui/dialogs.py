"""Calendar, guide, about/credits and onboarding dialogs, plus the progress animation."""

import calendar
import re
import tkinter as tk
from datetime import date, timedelta
from functools import partial
from tkinter import ttk
from typing import Any

from PIL import Image, ImageTk

from receitas.documents.formatting import recipe_title
from receitas.domain.text import plural, word
from receitas.storage.files import atomic_json
from receitas.storage.recovery import diagnostic
from receitas.storage.search import search_days
from receitas.texts import AI_NOTICE
from receitas.ui import assets, present, window_size
from receitas.ui.background import run_in_background
from receitas.ui.credit import CreditLine
from receitas.ui.guide import GUIDE, Topic
from receitas.ui.redraw import batched
from receitas.ui.state import AppBase, Row, window
from receitas.ui.theme import safe_grab
from receitas.ui.wizard import SetupWizard

MONTHS = 'Janeiro Fevereiro Março Abril Maio Junho Julho Agosto Setembro Outubro Novembro Dezembro'.split()


BUTTON_NAME = re.compile(r'"([^"]+)"')


def render_topic(app: Any, text: tk.Text, topic: Topic) -> None:
    """One topic in the guide's text box: the summary, then each part with its bullet points.

    The names of buttons (in quotes) are shown in bold, without the quotes, so they look like the
    buttons she'll find on the screen."""
    c, px = app.colors, app.px
    text.tag_configure('summary', font=app.headingfont, foreground=c['ink'], spacing3=px(10))
    text.tag_configure(
        'heading', font=app.smallboldfont, foreground=c['accent'], spacing1=px(12), spacing3=px(4)
    )
    text.tag_configure('bullet', lmargin1=px(6), lmargin2=px(24), spacing3=px(5))
    text.tag_configure('button', font=app.smallboldfont)
    text.configure(state='normal')
    text.delete('1.0', 'end')
    text.insert('end', topic.summary + '\n', ('summary',))
    for heading, bullets in topic.parts:
        text.insert('end', heading + '\n', ('heading',))
        for line in bullets:
            text.insert('end', '•  ', ('bullet',))
            last = 0
            for match in BUTTON_NAME.finditer(line):
                text.insert('end', line[last : match.start()], ('bullet',))
                text.insert('end', match.group(1), ('bullet', 'button'))
                last = match.end()
            text.insert('end', line[last:] + '\n', ('bullet',))
    text.configure(state='disabled')


class Extras(AppBase):
    """Smaller windows: first-run guide, calendar, search, Como usar, Sobre; mixed into ``App``."""

    # Each window exists only once it has been opened.
    calendar_dialog: tk.Toplevel
    guide_show: Any  # opens one topic of "Como usar" (set while that window is open)
    guide_dialog: tk.Toplevel
    about_dialog: tk.Toplevel
    animation_phase: int
    anim_id: str | None

    def offer_onboarding(self, first: bool) -> None:
        marker = self.home / 'onboarding.json'
        if marker.exists():
            return
        try:
            atomic_json(marker, {'offered': bool(first)})
        except OSError as exc:
            diagnostic(self.home, exc, 'introdução')
            return
        if first:
            self.root.after(250, lambda: self.onboarding(first=True))

    def onboarding(self, first: bool = False, start: int = 0) -> None:
        if self.busy:
            self.toast('Espere a busca terminar para abrir o guia.', 'info')
            return
        if getattr(self, 'intro_dialog', None) and self.intro_dialog.winfo_exists():
            self.intro_dialog.lift()
            return
        if getattr(self, 'settings_dialog', None) and self.settings_dialog.winfo_exists():
            self.settings_dialog.lift()
            return
        SetupWizard(window(self), first=first, start=start)

    def _forward_icon(self) -> Any:
        key = ('forward', self.px(18), self.colors['ink'])
        if key not in self._icon_cache:
            img = assets.icon('back', self.px(18), self.colors['ink']).transpose(
                Image.Transpose.FLIP_LEFT_RIGHT
            )
            self._icon_cache[key] = ImageTk.PhotoImage(img, master=self.root)
        return self._icon_cache[key]

    def calendar_window(self) -> None:
        if self.busy:
            return
        if getattr(self, 'calendar_dialog', None) and self.calendar_dialog.winfo_exists():
            self.calendar_dialog.lift()
            return
        px = self.px
        w = tk.Toplevel(self.root)
        self.calendar_dialog = w
        present.prepare(window(self), w)  # out of sight until it is complete
        w.title('Escolher o dia')
        w.transient(self.root)
        w.resizable(False, False)
        w.configure(bg=self.colors['bg'])
        frame = ttk.Frame(w, padding=self.space('xl'))
        frame.pack(fill='both', expand=True)
        current = date.fromisoformat(self.iso)
        month = [current.replace(day=1)]
        header = ttk.Frame(frame)
        header.pack(fill='x', pady=(0, px(12)))
        grid = ttk.Frame(frame)
        grid.pack(fill='x')
        saved = {p.stem for p in (self.home / 'days').glob('*.json')}

        def choose(d: date) -> None:
            w.destroy()
            self.change_day(d.isoformat())

        def move(offset: int) -> None:
            d = month[0]
            month[0] = (
                (d.replace(day=28) + timedelta(days=4)).replace(day=1)
                if offset > 0
                else (d - timedelta(days=1)).replace(day=1)
            )
            with batched(w):  # another month: every day changes in one repaint on Windows
                render()

        ink = self.colors['ink']
        ttk.Button(
            header, image=self.button_icon('back', 18, ink), style='Icon.TButton', command=lambda: move(-1)
        ).pack(side='left')
        ttk.Button(header, image=self._forward_icon(), style='Icon.TButton', command=lambda: move(1)).pack(
            side='right'
        )
        label = ttk.Label(header, style='Section.TLabel', anchor='center')
        label.pack(side='left', expand=True, fill='x')

        def render() -> None:
            for child in grid.winfo_children():
                child.destroy()
            d = month[0]
            label.configure(text=f'{MONTHS[d.month - 1]} de {d.year}')
            for i, weekday in enumerate(('seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom')):
                ttk.Label(grid, text=weekday, anchor='center', style='Small.TLabel').grid(
                    row=0, column=i, sticky='ew', pady=px(4)
                )
                grid.columnconfigure(i, weight=1, uniform='day')
            for r, week in enumerate(calendar.Calendar().monthdatescalendar(d.year, d.month), 1):
                for c, day in enumerate(week):
                    if day.month != d.month:
                        continue
                    has_history = day.isoformat() in saved
                    style = (
                        'Primary.TButton' if day == current else 'TButton' if has_history else 'Ghost.TButton'
                    )
                    ttk.Button(
                        grid, text=str(day.day), width=3, style=style, command=partial(choose, day)
                    ).grid(row=r, column=c, padx=px(2), pady=px(2), sticky='ew')

        render()
        ttk.Label(frame, text='Dias com fundo rosado têm receitas salvas.', style='Small.TLabel').pack(
            anchor='w', pady=(px(12), px(10))
        )
        ttk.Button(frame, text='Hoje', style='Primary.TButton', command=lambda: choose(date.today())).pack(
            fill='x'
        )
        w.bind('<Escape>', lambda e: w.destroy())
        window_size.centre(w, self.root)
        present.present(window(self), w)
        safe_grab(w)

    def search_window(self) -> None:
        """Procurar receitas: this week's recipes, or any day's by name, channel or ingredient."""
        if self.busy:
            return
        if getattr(self, 'search_dialog', None) and self.search_dialog.winfo_exists():
            self.search_dialog.lift()
            return
        px = self.px
        w = tk.Toplevel(self.root)
        self.search_dialog = w
        present.prepare(window(self), w)  # out of sight until it is complete
        w.title('Procurar receitas')
        w.transient(self.root)
        w.configure(bg=self.colors['bg'])
        window_size.centre(w, self.root, px(620), px(520))
        frame = ttk.Frame(w, padding=self.space('xl'))
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Procurar receitas', style='Title.TLabel').pack(anchor='w')
        ttk.Label(
            frame,
            text='Escreva parte do nome, do canal ou de um ingrediente. Em branco, mostra as receitas desta semana.',
            style='Sub.TLabel',
            wraplength=px(560),
            justify='left',
        ).pack(anchor='w', pady=(0, px(10)))
        query = tk.StringVar(master=w)
        entry = ttk.Entry(frame, textvariable=query)
        entry.pack(fill='x')
        # A hint inside the empty box (ttk entries have no placeholder of their own).
        hint = tk.Label(
            entry,
            text='Ex.: frango, chocolate',
            bg=self.colors['field'],
            fg=self.colors['muted'],
            font=self.bodyfont,
            cursor='xterm',
        )
        hint.bind('<Button-1>', lambda e: entry.focus_set())

        def show_hint(*_: object) -> None:
            if query.get():
                hint.place_forget()
            else:
                hint.place(x=px(10), rely=0.5, anchor='w')

        query.trace_add('write', show_hint)
        show_hint()
        info = tk.StringVar(master=w)
        ttk.Label(frame, textvariable=info, style='Small.TLabel').pack(anchor='w', pady=(px(8), px(4)))
        box = self.card(frame, 'Field.TFrame', padding=4)
        box.pack(fill='both', expand=True)
        c = self.colors
        results = tk.Listbox(
            box,
            activestyle='none',
            font=self.bodyfont,
            bg=c['field'],
            fg=c['ink'],
            selectbackground=c['select'],
            selectforeground=c['ink'],
            highlightthickness=0,
            borderwidth=0,
        )
        bar = ttk.Scrollbar(box, command=results.yview, style='Field.Vertical.TScrollbar')
        bar.pack(side='right', fill='y')
        results.configure(yscrollcommand=bar.set)
        results.pack(side='left', fill='both', expand=True)
        found: list[tuple[str, Row]] = []
        job: list[str | None] = [None]
        token = [0]

        def refresh(initial: bool = False) -> None:
            job[0] = None
            text = query.get()
            if initial:  # this week only: a few small summaries, shown at once
                show(text, search_days(self.home, text), None)
                return
            token[0] += 1
            mine = token[0]
            info.set('Procurando…')
            # Searching years of history happens away from the window, so typing never stutters.
            run_in_background(
                window(self),
                lambda: search_days(self.home, text),
                lambda result, error: show(text, result or [], error) if mine == token[0] else None,
            )

        def show(text: str, result: list[tuple[str, Row]], error: BaseException | None) -> None:
            if not w.winfo_exists():
                return
            found[:] = result
            results.delete(0, 'end')
            for iso, row in found:
                day = date.fromisoformat(iso).strftime('%d/%m')
                name = recipe_title(row.get('name') or row.get('video_title') or '') or 'Receita sem nome'
                channel = f' · {row["channel"]}' if row.get('channel') else ''
                done = '  ✓ documento criado' if row.get('file') else ''
                results.insert('end', f'{day}   {name}{channel}{done}')
            n = len(found)
            if text.strip():
                info.set(f'{plural(n, "receita")} {word(n, "encontrada")}' if n else 'Nada encontrado.')
            else:
                info.set(f'Receitas desta semana: {n}' if n else 'Nenhuma receita nesta semana ainda.')
            if found:
                results.selection_set(0)

        def changed(*_: object) -> None:
            if job[0] is not None:
                w.after_cancel(job[0])
            job[0] = w.after(250, refresh)

        def open_selected(_event: object = None) -> None:
            sel = results.curselection()
            if not sel:
                return
            iso, row = found[sel[0]]
            w.destroy()
            if iso != self.iso:
                self.change_day(iso)
            if self.get(row['id']):
                self.select_row(row['id'])

        query.trace_add('write', changed)
        results.bind('<Double-Button-1>', open_selected)
        results.bind('<Return>', open_selected)
        entry.bind('<Return>', open_selected)

        def to_results(_event: object) -> str:
            results.focus_set()
            return 'break'

        entry.bind('<Down>', to_results)
        buttons = ttk.Frame(frame)
        buttons.pack(fill='x', pady=(px(12), 0))
        ttk.Button(buttons, text='Abrir receita', style='Primary.TButton', command=open_selected).pack(
            side='right'
        )
        ttk.Button(buttons, text='Fechar', style='Ghost.TButton', command=w.destroy).pack(
            side='right', padx=(0, px(8))
        )
        w.bind('<Escape>', lambda e: w.destroy())
        self.search_results = results
        self.search_query = query
        self.search_open = open_selected
        refresh(initial=True)
        present.present(window(self), w)
        entry.focus_set()

    def help(self, topic: int = 0) -> None:
        """Como usar: a list of short topics on the left, the chosen one on the right."""
        if getattr(self, 'guide_dialog', None) and self.guide_dialog.winfo_exists():
            self.guide_dialog.lift()
            self.guide_show(topic)
            return
        px = self.px
        c = self.colors
        w = tk.Toplevel(self.root)
        self.guide_dialog = w
        present.prepare(window(self), w)  # out of sight until it is complete
        w.title('Como usar o Esquematizador')
        w.transient(self.root)
        w.configure(bg=c['bg'])
        window_size.centre(
            w,
            self.root,
            min(px(860), self.root.winfo_screenwidth() - 60),
            min(px(600), self.root.winfo_screenheight() - 80),
        )
        w.minsize(min(px(560), self.root.winfo_screenwidth() - 20), px(380))
        frame = ttk.Frame(w, padding=self.space('xl'))
        frame.pack(fill='both', expand=True)
        position = [0]
        progress = tk.StringVar(w)
        bottom = ttk.Frame(frame)
        bottom.pack(side='bottom', fill='x', pady=(px(16), 0))
        # The topics: always in view, one click away (the arrow keys move through them too).
        side = self.card(frame, 'Field.TFrame', padding=4)
        side.pack(side='left', fill='y', padx=(0, px(16)))
        topics = tk.Listbox(
            side,
            activestyle='none',
            font=self.bodyfont,
            bg=c['field'],
            fg=c['ink'],
            selectbackground=c['select'],
            selectforeground=c['ink'],
            highlightthickness=0,
            borderwidth=0,
            exportselection=False,
            width=max(len(t.title) for t in GUIDE) + 1,
        )
        for t in GUIDE:
            topics.insert('end', ' ' + t.title)
        topics.pack(fill='y', expand=True)
        page = ttk.Frame(frame)
        page.pack(side='left', fill='both', expand=True)
        ttk.Label(page, textvariable=progress, style='Small.TLabel').pack(anchor='w')
        head = ttk.Frame(page)
        head.pack(fill='x', pady=(px(2), px(10)))
        icon = ttk.Label(head)
        icon.pack(side='left', padx=(0, px(10)))
        title = ttk.Label(head, style='Title.TLabel')
        title.pack(side='left', anchor='w')
        text = self.textbox(page, readonly=True)
        text.configure(cursor='arrow', padx=px(10), pady=px(8), spacing1=px(2), spacing3=px(2))
        self.guide_text = text

        prev = ttk.Button(bottom, text='Voltar', style='Ghost.TButton', command=lambda: move(-1))
        prev.pack(side='left')
        ttk.Button(
            bottom, text='Rever o guia de boas-vindas', style='Ghost.TButton', command=self.onboarding
        ).pack(side='left')
        ttk.Button(bottom, text='Sobre', style='Ghost.TButton', command=self.about).pack(side='left')
        nxt = ttk.Button(bottom, text='Próximo', style='Primary.TButton', command=lambda: move(1))
        nxt.pack(side='right')

        # Every topic's picture is made now, out of sight: stepping through the guide makes none.
        pictures = {t.icon: self.icon(t.icon, px(26), c['accent']) for t in GUIDE}

        def show() -> None:
            i = position[0]
            t = GUIDE[i]
            progress.set(f'Tópico {i + 1} de {len(GUIDE)}')
            title.configure(text=t.title)
            icon.configure(image=pictures[t.icon])
            render_topic(self, text, t)
            text.yview_moveto(0)
            topics.selection_clear(0, 'end')
            topics.selection_set(i)
            topics.see(i)
            prev.configure(state='normal' if i else 'disabled')
            nxt.configure(text='Concluir' if i == len(GUIDE) - 1 else 'Próximo')

        def go(i: int) -> None:
            position[0] = max(0, min(len(GUIDE) - 1, i))
            show()

        def move(d: int) -> None:
            if position[0] + d == len(GUIDE):
                w.destroy()
                return
            go(position[0] + d)

        def picked(_event: object = None) -> None:
            chosen = topics.curselection()
            if chosen and chosen[0] != position[0]:
                go(chosen[0])

        topics.bind('<<ListboxSelect>>', picked)
        self.guide_show = go
        go(topic)
        w.bind('<Escape>', lambda e: w.destroy())
        w.bind('<Right>', lambda e: move(1))
        w.bind('<Left>', lambda e: move(-1))
        present.present(window(self), w)
        w.focus_set()

    def about(self) -> None:
        """A calm credits window: what the app is, its version, and who made it."""
        if getattr(self, 'about_dialog', None) and self.about_dialog.winfo_exists():
            self.about_dialog.lift()
            return
        from receitas import __version__

        px = self.px
        w = tk.Toplevel(self.root)
        self.about_dialog = w
        present.prepare(window(self), w)  # out of sight until it is complete
        w.title('Sobre o Esquematizador')
        w.transient(self.root)
        w.resizable(False, False)
        w.configure(bg=self.colors['bg'])
        frame = ttk.Frame(w, padding=(self.space('xxl'), self.space('xl')))
        frame.pack(fill='both', expand=True)
        if getattr(self, 'app_icon', None):
            self.about_icon = self.app_icon.subsample(3, 3)
            ttk.Label(frame, image=self.about_icon).pack(pady=(0, px(10)))
        ttk.Label(frame, text='Esquematizador de Receitas', style='Title.TLabel').pack()
        ttk.Label(frame, text=f'Versão {__version__}', style='Sub.TLabel').pack(pady=(px(2), px(16)))
        ttk.Label(
            frame,
            text='Do e-mail com os links ao documento pronto para editar,\ncom a sua conferência em cada passo.',
            justify='center',
        ).pack()
        ttk.Label(
            frame,
            text='Seus ajustes e códigos de acesso ficam somente neste computador.',
            style='Sub.TLabel',
            justify='center',
        ).pack(pady=(px(8), px(12)))
        ttk.Label(frame, text=AI_NOTICE, style='Sub.TLabel', justify='center', wraplength=px(420)).pack(
            pady=(0, px(20))
        )
        ttk.Separator(frame).pack(fill='x', pady=(0, px(16)))
        CreditLine(frame, window(self), 'Credit.TLabel').pack()
        ttk.Button(frame, text='Fechar', style='Primary.TButton', command=w.destroy).pack(pady=(px(22), 0))
        w.bind('<Escape>', lambda e: w.destroy())
        w.bind('<Return>', lambda e: w.destroy())
        window_size.centre(w, self.root)
        present.present(window(self), w)
        w.focus_set()

    def animate(self) -> None:
        # Smooth progress and a turning spinner while busy; cheap when idle.
        if getattr(self, 'closed', False):
            return
        if self.busy:
            self.animation_phase = (self.animation_phase + 1) % 12
            reduced = self.settings.get('reduce_motion', False)
            self.progress_icon.turn(still=reduced)
            if self.completed_count or reduced:
                self.progress.stop_shimmer()
            else:
                self.progress.shimmer()  # a soft light on the empty bar until the first recipe is done
            current = float(self.progress['value'])
            target = self.completed_count
            if current < target:
                self.progress['value'] = (
                    target if reduced or target - current < 0.04 else current + (target - current) * 0.34
                )
        # Nothing to animate while idle: stop the timer (start() wakes it up again).
        self.anim_id = self.root.after(70, self.animate) if self.busy else None

    def kick_animation(self) -> None:
        if getattr(self, 'anim_id', None) is None and not getattr(self, 'closed', False):
            self.anim_id = self.root.after(70, self.animate)
