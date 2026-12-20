"""A page-like preview of a document, the "Ver no Word" samples, and their cleanup."""

from __future__ import annotations

import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import ttk
from typing import TYPE_CHECKING, Any

from receitas.documents.formatting import options as brand_options
from receitas.documents.template import SAMPLE_RECIPE, render

if TYPE_CHECKING:
    from receitas.documents.template import Paragraph
    from receitas.ui.app import App

PAGE = '#ffffff'


PAGE_INK = '#1a1a1a'


LINK = '#0563C1'


WARNING = '#A33D28'


DIVIDER = '#BFBFBF'  # the thin line after a part, as Word draws it


SAMPLES = 'amostras'


def prune_samples(folder: Path | str, older_than: timedelta = timedelta(days=1)) -> None:
    """Remove "Ver no Word" samples from earlier days (one still open in Word is skipped)."""
    limit = (datetime.now() - older_than).timestamp()
    try:
        files = [p for p in Path(folder).glob('Amostra - *.docx') if p.stat().st_mtime < limit]
    except OSError:
        return
    for path in files:
        try:
            path.unlink()
        except OSError:
            pass


class DocPreview:
    """A white page that shows paragraphs the way Word will, as closely as Tk can."""

    def __init__(self, app: App, parent: tk.Misc, height: int = 18) -> None:
        self.app = app
        holder = app.card(parent, 'Inset.TFrame', padding=8)
        holder.pack(fill='both', expand=True)
        self.frame = holder
        self.text = tk.Text(
            holder,
            wrap='word',
            height=height,
            width=1,
            bg=PAGE,
            fg=PAGE_INK,
            relief='flat',
            borderwidth=0,
            highlightthickness=0,
            padx=app.px(22),
            pady=app.px(20),
            cursor='arrow',
            takefocus=0,
        )
        bar = ttk.Scrollbar(holder, command=self.text.yview, style='Inset.Vertical.TScrollbar')
        bar.pack(side='right', fill='y')
        self.text.configure(yscrollcommand=bar.set)
        self.text.pack(side='left', fill='both', expand=True)
        self.text.configure(state='disabled')
        self.tags: dict[tuple[Any, ...], str] = {}
        self.paragraphs: list[Paragraph] = []
        self.rules: list[tk.Frame] = []  # the thin lines after parts, as wide as the page
        self.text.bind('<Configure>', lambda e: self.fit_rules(e.width), add='+')

    def fit_rules(self, width: int | None = None) -> None:
        """Every thin line as wide as the writing on the page."""
        width = (width or self.text.winfo_width()) - 2 * self.app.px(22) - self.app.px(4)
        for rule in self.rules:
            if int(rule.cget('width')) != max(1, width):
                rule.configure(width=max(1, width))

    def tag_for(self, style: dict[str, Any], role: str) -> str:
        """The text tag for one paragraph look (made once, then reused)."""
        key = (tuple(sorted(style.items())), role)
        if key in self.tags:
            return self.tags[key]
        name = f'p{len(self.tags)}'
        flags = []
        if style['bold'] or role == 'warning':
            flags.append('bold')
        if style['italic']:
            flags.append('italic')
        if style['underline']:
            flags.append('underline')
        size = max(6, round(style['size'] * 0.92))
        listed = role in ('item', 'listed') and style['list'] != 'none'
        indent = self.app.px(22) if listed else 0
        options: dict[str, Any] = dict(
            font=(style['font'], size, ' '.join(flags)),
            foreground=WARNING
            if role == 'warning'
            else ('#' + style['color'] if style['color'] else PAGE_INK),
            justify={'center': 'center', 'right': 'right'}.get(style['align'], 'left'),
            spacing3=round(style['space_after'] * 1.33),
            lmargin1=0,
            lmargin2=indent,
            tabs=(indent,) if indent else (),
        )
        self.text.tag_configure(name, **options)
        if style['highlight']:
            self.text.tag_configure(name + 'bg', background='#' + style['highlight'])
        self.tags[key] = name
        return name

    def show(self, paragraphs: list[Paragraph]) -> None:
        """Show the paragraphs as a page, keeping the scroll position."""
        self.paragraphs = paragraphs
        t = self.text
        top = t.yview()[0]
        t.configure(state='normal')
        t.delete('1.0', 'end')
        for rule in self.rules:
            rule.destroy()
        self.rules = []
        t.tag_configure('link', foreground=LINK, underline=True)
        number, counting = 0, None
        for i, p in enumerate(paragraphs):
            if p.role == 'divider':
                rule = tk.Frame(t, height=max(1, self.app.px(1)), bg=DIVIDER, width=1, borderwidth=0)
                t.window_create('end', window=rule, pady=self.app.px(3))
                self.rules.append(rule)
                if i < len(paragraphs) - 1:
                    t.insert('end', '\n')
                continue
            tag = self.tag_for(p.style, p.role)
            tags = (tag, tag + 'bg') if p.style['highlight'] and p.text else (tag,)
            prefix = ''
            if p.role in ('item', 'listed') and p.style['list'] == 'bullet':
                prefix = '•\t'
            elif p.role in ('item', 'listed') and p.style['list'] == 'number':
                number = number + 1 if p.section == counting else 1  # each section counts from 1
                counting = p.section
                prefix = f'{number}.\t'
            if prefix:
                t.insert('end', prefix, (tag,))
            start = t.index('end-1c')
            t.insert('end', p.text, tags)
            for label in p.links:
                found = p.text.find(label)
                if found >= 0:
                    t.tag_add('link', f'{start}+{found}c', f'{start}+{found + len(label)}c')
            if i < len(paragraphs) - 1:
                t.insert('end', '\n', (tag,))
        t.configure(state='disabled')
        t.yview_moveto(top)
        if self.rules:
            self.fit_rules()

    def plain_text(self) -> str:
        """The preview as plain text (for tests and copying)."""
        return self.text.get('1.0', 'end-1c')


def sample_paragraphs(
    app: App, template: dict[str, Any], variables: dict[str, str] | None = None
) -> list[Paragraph]:
    """A template filled with the sample recipe (and sample values of her variables), for previews."""
    return render(
        SAMPLE_RECIPE,
        template,
        app.iso,
        author=app.settings.get('author', ''),
        brand=brand_options(app.settings),
        variables=variables,
    )
