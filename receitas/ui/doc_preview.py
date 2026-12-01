"""A page-like preview of a document, the "Ver no Word" samples, and their cleanup."""

import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import ttk

from receitas.documents.formatting import options as brand_options
from receitas.documents.template import SAMPLE_RECIPE, render

PAGE = '#ffffff'


PAGE_INK = '#1a1a1a'


LINK = '#0563C1'


WARNING = '#A33D28'


SAMPLES = 'amostras'


def prune_samples(folder, older_than=timedelta(days=1)):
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

    def __init__(self, app, parent, height=18):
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
        self.tags = {}
        self.paragraphs = []

    def tag_for(self, style, role):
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
        self.text.tag_configure(
            name,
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
        if style['highlight']:
            self.text.tag_configure(name + 'bg', background='#' + style['highlight'])
        self.tags[key] = name
        return name

    def show(self, paragraphs):
        self.paragraphs = paragraphs
        t = self.text
        top = t.yview()[0]
        t.configure(state='normal')
        t.delete('1.0', 'end')
        t.tag_configure('link', foreground=LINK, underline=True)
        number, counting = 0, None
        for i, p in enumerate(paragraphs):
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

    def plain_text(self):
        return self.text.get('1.0', 'end-1c')


def sample_paragraphs(app, template):
    return render(
        SAMPLE_RECIPE,
        template,
        app.iso,
        author=app.settings.get('author', ''),
        brand=brand_options(app.settings),
    )
