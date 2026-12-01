"""Template manager and visual section editor, with a live preview of the document."""

import copy
import re
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from receitas.documents.casing import CASES, close_tag, open_tag, strip_tags, tag_mode
from receitas.documents.templates import (
    ALIGNMENTS,
    BUILTIN_NAME,
    COLORS,
    FONTS,
    HIGHLIGHTS,
    KINDS,
    LISTS,
    MAX_SECTIONS,
    SIZES,
    SPACING,
    STARTERS,
    WILDCARD_NAMES,
    WILDCARDS,
    TemplateError,
    TemplateLibrary,
    clean_template,
    default_template,
    is_builtin,
    problems,
    section,
)
from receitas.documents.writer import build_document
from receitas.storage.files import safe_filename
from receitas.storage.recovery import diagnostic
from receitas.system.desktop import open_path
from receitas.ui import feedback
from receitas.ui.doc_preview import SAMPLES, DocPreview, prune_samples, sample_paragraphs
from receitas.ui.modal import run_modal
from receitas.ui.rowlist import RowList
from receitas.ui.scrolling import ScrollFrame
from receitas.ui.theme import bind_shortcut
from receitas.ui.tutorial import Tutorial


def section_title(sec):
    label = KINDS[sec['kind']][0]
    first = next(
        (strip_tags(line).strip() for line in sec['text'].split('\n') if strip_tags(line).strip()), ''
    )
    if not first:
        return label
    if len(first) > 34:
        first = first[:33] + '…'
    return f'{label} · {first}'


class TemplateEditor:
    """One window: the template list, its sections, the selected section and the preview."""

    def __init__(self, app, parent=None, on_change=None, tutorial=False):
        self.app = app
        self.parent = parent or app.root
        self.on_change = on_change
        self.library = TemplateLibrary(app.home)
        self.name = None
        self.data = None
        self.selected = 0
        self.loading = False
        self.saved = True
        self._save_job = None
        self._preview_job = None
        prune_samples(Path(app.home) / SAMPLES)
        self.build()
        names = self.library.names()
        active = app.settings.get('active_template', BUILTIN_NAME)
        self.open_template(active if active in names else BUILTIN_NAME)
        self.tutorial = None
        if not app.settings.get('template_tutorial_seen', False) and not tutorial:
            self.window.after(450, lambda: self.window.winfo_exists() and self.start_tutorial(first=True))
        elif tutorial:
            self.window.after(250, lambda: self.window.winfo_exists() and self.start_tutorial())

    # --- window ---------------------------------------------------------------------
    def build(self):
        app, px, c = self.app, self.app.px, self.app.colors
        w = self.window = tk.Toplevel(self.parent)
        w.title('Modelos de documento')
        w.configure(bg=c['bg'])
        # Always fits the screen (1366×768 with 150 % text included); every part scrolls.
        width = min(px(1180), w.winfo_screenwidth() - 40)
        height = min(px(760), w.winfo_screenheight() - 80)
        w.geometry(f'{width}x{height}')
        w.minsize(min(px(720), width), min(px(460), height))
        w.transient(self.parent)
        outer = ttk.Frame(w, padding=(px(18), px(14), px(18), px(14)))
        outer.pack(fill='both', expand=True)
        head = ttk.Frame(outer)
        head.pack(fill='x', pady=(0, px(10)))
        self.tutorial_button = ttk.Button(
            head, text='Como funciona?', style='Ghost.TButton', command=lambda: self.start_tutorial()
        )
        self.tutorial_button.pack(side='right', anchor='n')
        titles = ttk.Frame(head)
        titles.pack(side='left', fill='x', expand=True)
        ttk.Label(titles, text='Modelos de documento', style='Title.TLabel').pack(anchor='w')
        self.head_note = ttk.Label(
            titles,
            text='Monte o jeito que as receitas ficam no Word. As mudanças são guardadas sozinhas.',
            style='Sub.TLabel',
            justify='left',
        )
        self.head_note.pack(anchor='w', fill='x')
        titles.bind('<Configure>', lambda e: self.head_note.configure(wraplength=max(px(200), e.width)))
        # On short screens the subtitle steps aside so the parts list gets the room.
        w.bind('<Configure>', lambda e: self.fit_height(e) if e.widget is w else None, add='+')
        foot = ttk.Frame(outer)
        foot.pack(side='bottom', fill='x', pady=(px(10), 0))
        ttk.Button(foot, text='Fechar', style='Primary.TButton', command=self.close).pack(side='right')
        self.redo_button = ttk.Button(foot, text='Refazer', style='Ghost.TButton', command=self.redo)
        self.redo_button.pack(side='right', padx=(0, px(8)))
        self.undo_button = ttk.Button(foot, text='Desfazer', style='Ghost.TButton', command=self.undo)
        self.undo_button.pack(side='right')
        self.status = tk.StringVar(master=w)
        self.status_label = ttk.Label(foot, textvariable=self.status, style='Sub.TLabel', justify='left')
        self.status_label.pack(side='left', fill='x', expand=True)
        foot.bind(
            '<Configure>', lambda e: self.status_label.configure(wraplength=max(px(160), e.width - px(330)))
        )
        body = ttk.Frame(outer)
        body.pack(fill='both', expand=True)
        self.body = body
        body.rowconfigure(1, weight=1)
        body.columnconfigure(0, weight=0, minsize=px(300))
        body.columnconfigure(1, weight=1)
        body.columnconfigure(2, weight=0)
        # Top: which template (one calm row).
        self.build_templates(body)
        # Left: the parts of the document (the column scrolls only if the screen is very short).
        self.left = ScrollFrame(body, app)
        self.left.grid(row=1, column=0, sticky='nsew', padx=(0, px(14)))
        self.left.canvas.configure(width=px(300))
        self.build_sections(self.left.inner)
        # Right: tabs for the text, the look and the preview.
        self.tabs_card = app.card(body, 'Card.TFrame', padding=6)
        self.tabs_card.grid(row=1, column=1, sticky='nsew')
        self.tabs = ttk.Notebook(self.tabs_card, style='Card.TNotebook')
        self.tabs.pack(fill='both', expand=True)
        pad = (px(16), px(12), px(16), px(16))
        self.text_page = ScrollFrame(self.tabs, app, 'Surface.TFrame', padding=pad)
        self.look_page = ScrollFrame(self.tabs, app, 'Surface.TFrame', padding=pad)
        self.preview_tab = ttk.Frame(self.tabs, style='Surface.TFrame', padding=px(12))
        self.tabs.add(self.text_page, text='  Texto  ')
        self.tabs.add(self.look_page, text='  Aparência  ')
        self.tabs.add(self.preview_tab, text='  Prévia  ')
        self.build_editor(self.text_page.inner, self.look_page.inner)
        # The preview sits beside the tabs on wide windows, or in its own tab on narrow ones.
        self.preview_side = app.card(body, 'Card.TFrame')
        self.preview_box = ttk.Frame(body, style='Surface.TFrame')
        self.build_preview(self.preview_box)
        self.preview_box.lift()
        self.wide = None
        body.bind('<Configure>', self.arrange, add='+')
        w.protocol('WM_DELETE_WINDOW', self.close)
        w.bind('<Escape>', lambda e: self.close())
        for key, action in (('z', self.undo), ('y', self.redo), ('Z', self.redo)):
            # Inside the text box, Ctrl+Z undoes typing (the box's own undo) instead.
            bind_shortcut(w, key, lambda e, a=action: None if isinstance(e.widget, tk.Text) else a(), add='+')
        self.grab()

    def fit_height(self, event):
        short = event.height < self.app.px(700)
        if short and self.head_note.winfo_manager():
            self.head_note.pack_forget()
        elif not short and not self.head_note.winfo_manager():
            self.head_note.pack(anchor='w', fill='x')

    def arrange(self, event=None):
        """Wide window: preview beside the tabs. Narrow: preview in the "Prévia" tab."""
        px = self.app.px
        width = event.width if event is not None else self.body.winfo_width()
        wide = width >= px(1040)
        if wide == self.wide:
            return
        self.wide = wide
        self.preview_box.pack_forget()
        if wide:
            self.body.columnconfigure(1, weight=3, minsize=px(360))
            self.body.columnconfigure(2, weight=2, minsize=px(320))
            self.preview_side.grid(row=1, column=2, sticky='nsew', padx=(px(14), 0))
            self.preview_box.pack(in_=self.preview_side, fill='both', expand=True)
            if self.tabs.select() == str(self.preview_tab):
                self.tabs.select(self.text_page)
            self.tabs.tab(self.preview_tab, state='hidden')
        else:
            self.preview_side.grid_remove()
            self.body.columnconfigure(1, weight=1, minsize=0)
            self.body.columnconfigure(2, weight=0, minsize=0)
            self.tabs.tab(self.preview_tab, state='normal')
            self.preview_box.pack(in_=self.preview_tab, fill='both', expand=True)
        self.preview_box.lift()

    def restyle(self):
        """The computer switched between light and dark while the editor was open."""
        if not self.window.winfo_exists():
            return
        self.window.configure(bg=self.app.colors['bg'])
        for page in (self.left, self.text_page, self.look_page):
            page.restyle()
        self.section_list.restyle()
        self.show_section()
        if getattr(self, 'tutorial', None) is not None:
            self.tutorial.restyle()

    def show_preview(self):
        """Make sure the preview is visible (switches to the Prévia tab on narrow windows)."""
        if not self.wide:
            self.tabs.select(self.preview_tab)

    def grab(self):
        try:
            self.window.grab_set()
        except tk.TclError:
            pass

    def build_templates(self, parent):
        px = self.app.px
        bar = self.app.card(parent, 'Card.TFrame', padding=(14, 10))
        bar.grid(row=0, column=0, columnspan=3, sticky='ew', pady=(0, px(12)))
        self.templates_card = bar
        ttk.Label(bar, text='Modelo:', style='CardTitle.TLabel').pack(side='left', padx=(0, px(8)))
        self.template_var = tk.StringVar(master=self.window)
        self.template_picker = ttk.Combobox(
            bar, textvariable=self.template_var, state='readonly', height=12, width=24
        )
        self.template_picker.pack(side='left')
        self.template_picker.bind('<<ComboboxSelected>>', self.template_clicked, add='+')
        self.more_button = ttk.Button(
            bar, text='Mais opções ▾', style='CardChip.TButton', command=self.show_more
        )
        self.more_button.pack(side='right')
        self.duplicate_button = ttk.Button(
            bar, text='Duplicar', style='CardChip.TButton', command=self.duplicate
        )
        self.duplicate_button.pack(side='right', padx=(px(6), px(6)))
        self.use_button = ttk.Button(
            bar, text='Usar este modelo', style='CardPrimary.TButton', command=self.use_template
        )
        self.use_button.pack(side='right')
        self.in_use_note = ttk.Label(bar, style='CardSmall.TLabel')
        self.in_use_note.pack(side='left', padx=(px(10), px(6)))
        self.more_menu = tk.Menu(self.window, tearoff=False)
        self.more_menu.add_command(label='Renomear este modelo…', command=self.rename)
        self.more_menu.add_command(label='Excluir este modelo…', command=self.delete)
        self.more_menu.add_separator()
        self.starter_menu = tk.Menu(self.more_menu, tearoff=False)
        for key, (label, hint, _, _) in STARTERS.items():
            self.starter_menu.add_command(
                label=f'{label} — {hint}', command=lambda k=key: self.new_from_starter(k)
            )
        self.more_menu.add_cascade(label='Começar de um modelo pronto', menu=self.starter_menu)
        self.more_menu.add_separator()
        self.more_menu.add_command(label='Enviar este modelo para alguém…', command=self.export_template)
        self.more_menu.add_command(label='Abrir um modelo recebido…', command=self.import_template)

    def show_more(self):
        b = self.more_button
        try:
            self.more_menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
        finally:
            self.more_menu.grab_release()

    def build_sections(self, parent):
        px = self.app.px
        card = self.app.card(parent, 'Card.TFrame')
        card.pack(fill='x')
        self.sections_card = card
        ttk.Label(card, text='Partes do documento', style='CardTitle.TLabel').pack(anchor='w')
        self.sections_hint = ttk.Label(
            card,
            text='Clique numa parte para mudar o texto ou a aparência.',
            style='CardSmall.TLabel',
            justify='left',
            wraplength=px(250),
        )
        self.sections_hint.pack(anchor='w', fill='x', pady=(px(2), px(6)))
        self.section_list = RowList(card, self.app, rows=7, on_drag=self.drag_to_row)
        self.section_list.pack(fill='both', expand=True)
        self.section_list.bind('<<ListboxSelect>>', self.section_clicked)
        tools = ttk.Frame(card, style='Surface.TFrame')
        tools.pack(fill='x', pady=(px(8), 0))
        tools.columnconfigure(0, weight=1, uniform='move')
        tools.columnconfigure(1, weight=1, uniform='move')
        self.up_button = ttk.Button(
            tools, text='↑ Subir', style='Card.TButton', command=lambda: self.move(-1)
        )
        self.up_button.grid(row=0, column=0, sticky='ew', padx=(0, px(3)))
        self.down_button = ttk.Button(
            tools, text='↓ Descer', style='Card.TButton', command=lambda: self.move(1)
        )
        self.down_button.grid(row=0, column=1, sticky='ew', padx=(px(3), 0))
        actions = ttk.Frame(card, style='Surface.TFrame')
        actions.pack(fill='x', pady=(px(6), 0))
        actions.columnconfigure(0, weight=1, uniform='edit')
        actions.columnconfigure(1, weight=1, uniform='edit')
        self.add_button = ttk.Button(
            actions, text='+ Adicionar', style='CardChip.TButton', command=self.show_add
        )
        self.add_button.grid(row=0, column=0, sticky='ew', padx=(0, px(3)))
        self.remove_button = ttk.Button(
            actions, text='Remover', style='CardChip.TButton', command=self.remove
        )
        self.remove_button.grid(row=0, column=1, sticky='ew', padx=(px(3), 0))
        self.add_menu = tk.Menu(self.window, tearoff=False)
        for kind, (label, _, _) in KINDS.items():
            self.add_menu.add_command(label=label, command=lambda k=kind: self.add(k))

    def drag_to_row(self, index):
        if index >= 0 and index != self.selected:
            self.drag_to(index)

    def new_from_starter(self, key):
        if not self.flush():
            return
        try:
            data = self.library.create_from_starter(key)
        except (TemplateError, OSError) as exc:
            self.status.set(str(exc) if isinstance(exc, TemplateError) else 'Não consegui criar o modelo.')
            return
        self.open_template(data['name'])
        self.status.set(f'Criei "{data["name"]}". Mude o que quiser e clique em "Usar este modelo".')

    def export_template(self, path=None):
        """Save this template as a file to send by e-mail or WhatsApp."""
        if not self.flush():
            return
        if path is None:
            path = filedialog.asksaveasfilename(
                parent=self.window,
                title='Salvar o modelo para enviar',
                initialfile=safe_filename(self.name) + '.json',
                defaultextension='.json',
                filetypes=[('Modelo do Esquematizador', '*.json')],
            )
            self.grab()
        if not path:
            return
        try:
            self.library.export_to(self.name, path)
        except (TemplateError, OSError) as exc:
            diagnostic(self.app.home, exc, 'exportar modelo')
            self.status.set('Não consegui salvar o arquivo do modelo. Escolha outra pasta e tente de novo.')
            return
        self.status.set(
            f'Pronto! O arquivo "{Path(path).name}" pode ser enviado para quem quiser usar este modelo.'
        )

    def import_template(self, path=None):
        """Add a template someone sent (the file saved by "Enviar para alguém…")."""
        if not self.flush():
            return
        if path is None:
            path = filedialog.askopenfilename(
                parent=self.window,
                title='Abrir um modelo recebido',
                filetypes=[('Modelo do Esquematizador', '*.json')],
            )
            self.grab()
        if not path:
            return
        try:
            data = self.library.import_from(path)
        except TemplateError as exc:
            self.status.set(str(exc))
            return
        except OSError as exc:
            diagnostic(self.app.home, exc, 'importar modelo')
            self.status.set('Não consegui abrir esse arquivo. Confira se ele terminou de baixar.')
            return
        self.open_template(data['name'])
        self.status.set(
            f'"{data["name"]}" foi adicionado aos seus modelos. Clique em "Usar este modelo" para usar.'
        )

    def drag_section(self, event):
        """Drag a section up or down the list to move it."""
        self.drag_to(self.section_list.nearest(event.y))
        return 'break'

    def drag_to(self, target):
        if self.readonly:
            return
        while target != self.selected and 0 <= target < len(self.data['sections']):
            self.move(1 if target > self.selected else -1, coalesce=True)

    def show_add(self):
        b = self.add_button
        try:
            self.add_menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
        finally:
            self.add_menu.grab_release()

    def build_editor(self, page, look):
        app, px = self.app, self.app.px
        wrap = px(340)
        self.wrapping = []

        def rewrap(event):
            for label, inset in self.wrapping:
                if label.winfo_exists() and str(label.winfo_toplevel()) == str(self.window):
                    label.configure(wraplength=max(px(120), event.width - inset))

        page.bind('<Configure>', rewrap, add='+')
        look.bind('<Configure>', rewrap, add='+')
        self.readonly_note = app.card(page, 'Inset.TFrame')
        note = ttk.Label(
            self.readonly_note,
            text='O Modelo Padrão vem com o programa e não muda. Para criar o seu, faça uma cópia.',
            style='Inset.TLabel',
            wraplength=wrap,
            justify='left',
        )
        note.pack(anchor='w')
        self.wrapping.append((note, px(64)))
        ttk.Button(
            self.readonly_note,
            text='Fazer uma cópia para mudar',
            style='CardPrimary.TButton',
            command=self.duplicate,
        ).pack(anchor='w', pady=(px(8), 0))
        self.editor_title = tk.StringVar(master=self.window)
        self.editor_heading = ttk.Label(page, textvariable=self.editor_title, style='CardTitle.TLabel')
        self.editor_heading.pack(anchor='w', pady=(px(4), px(6)))
        label = ttk.Label(
            page,
            text='Texto desta parte (cada linha vira uma linha no Word)',
            style='Card.TLabel',
            justify='left',
        )
        label.pack(anchor='w')
        self.wrapping.append((label, px(36)))
        holder = ttk.Frame(page, style='Surface.TFrame')
        holder.pack(fill='x', pady=(px(4), 0))
        self.section_text = app.textbox(holder, height=6)
        self.section_text.bind('<<Modified>>', self.text_changed)
        ttk.Label(page, text='Clique para colocar no texto:', style='CardSmall.TLabel').pack(
            anchor='w', pady=(px(10), px(4))
        )
        chips = ttk.Frame(page, style='Surface.TFrame')
        chips.pack(fill='x')
        self.chips_frame = chips
        self.wildcard_hint = tk.StringVar(master=self.window, value='')
        self.chips = []
        self.wildcard_chips = []
        for wildcard, label, hint in WILDCARDS:
            b = ttk.Button(
                chips,
                text=label,
                style='CardChip.TButton',
                command=lambda w=wildcard: self.insert_wildcard(w),
            )
            b.bind('<Enter>', lambda e, w=wildcard, h=hint: self.wildcard_hint.set(f'{w} — {h}'), add='+')
            b.bind('<FocusIn>', lambda e, w=wildcard, h=hint: self.wildcard_hint.set(f'{w} — {h}'), add='+')
            self.chips.append(b)
            self.wildcard_chips.append(b)
        hint = ttk.Label(
            page, textvariable=self.wildcard_hint, style='CardSmall.TLabel', wraplength=wrap, justify='left'
        )
        hint.pack(anchor='w')
        self.wrapping.append((hint, px(36)))
        case_label = ttk.Label(
            page,
            text='Mudar as letras só de um pedaço (selecione o pedaço no texto e clique):',
            style='CardSmall.TLabel',
            justify='left',
        )
        case_label.pack(anchor='w', pady=(px(8), px(4)))
        self.wrapping.append((case_label, px(36)))
        case_chips = ttk.Frame(page, style='Surface.TFrame')
        case_chips.pack(fill='x')
        self.case_frame = case_chips
        self.case_chips = []
        for mode, label in (
            ('upper', 'MAIÚSCULAS'),
            ('lower', 'minúsculas'),
            ('sentence', 'Primeira maiúscula'),
            ('first', 'Sempre maiúscula'),
        ):
            b = ttk.Button(
                case_chips, text=label, style='CardChip.TButton', command=lambda m=mode: self.wrap_case(m)
            )
            tip = f'Coloca {open_tag(mode)} e {close_tag(mode)} em volta do pedaço escolhido.'
            b.bind('<Enter>', lambda e, t=tip: self.wildcard_hint.set(t), add='+')
            self.chips.append(b)
            self.case_chips.append(b)
        self.chip_columns = None
        page.bind('<Configure>', self.lay_chips, add='+')
        self.lay_chips()

        # --- Aparência tab ---
        self.look_title = tk.StringVar(master=self.window)
        ttk.Label(look, textvariable=self.look_title, style='CardTitle.TLabel').pack(
            anchor='w', pady=(px(4), px(2))
        )
        look_note = ttk.Label(
            look,
            text='Vale para a parte escolhida à esquerda. A prévia mostra o resultado na hora.',
            style='CardSmall.TLabel',
            justify='left',
        )
        look_note.pack(anchor='w', pady=(0, px(8)))
        self.wrapping.append((look_note, px(36)))
        grid = ttk.Frame(look, style='Surface.TFrame')
        grid.pack(fill='x')
        grid.columnconfigure(0, weight=1, uniform='look')
        grid.columnconfigure(1, weight=1, uniform='look')
        self.vars = {}
        self.style_widgets = []

        def combo(row, col, key, label, choices):
            cell = ttk.Frame(grid, style='Surface.TFrame')
            cell.grid(row=row, column=col, sticky='ew', padx=(0, px(10)), pady=(0, px(8)))
            ttk.Label(cell, text=label, style='CardSmall.TLabel').pack(anchor='w')
            labels = [str(v) if not isinstance(v, tuple) else v[1] for v in choices]
            values = [v if not isinstance(v, tuple) else v[0] for v in choices]
            var = tk.StringVar(master=self.window)
            box = ttk.Combobox(cell, textvariable=var, values=labels, state='readonly', height=12)
            box.pack(fill='x')
            box.bind('<<ComboboxSelected>>', lambda e: self.style_changed(), add='+')
            self.vars[key] = (
                var,
                dict(zip(labels, values, strict=True)),
                dict(zip(values, labels, strict=True)),
            )
            self.style_widgets.append(box)

        combo(0, 0, 'font', 'Letra', FONTS)
        combo(0, 1, 'size', 'Tamanho', SIZES)
        combo(1, 0, 'color', 'Cor das letras', COLORS)
        combo(1, 1, 'highlight', 'Fundo das letras', HIGHLIGHTS)
        combo(2, 0, 'align', 'Alinhamento', ALIGNMENTS)
        combo(2, 1, 'space_after', 'Espaço entre linhas', SPACING)
        combo(3, 0, 'list', 'Lista', LISTS)
        combo(3, 1, 'case', 'Letras', CASES)
        marks = ttk.Frame(look, style='Surface.TFrame')
        marks.pack(fill='x', pady=(px(2), 0))
        for key, label in (('bold', 'Negrito'), ('italic', 'Itálico'), ('underline', 'Sublinhado')):
            var = tk.BooleanVar(master=self.window)
            b = ttk.Checkbutton(
                marks, text=label, variable=var, style='Card.TCheckbutton', command=self.style_changed
            )
            b.pack(side='left', padx=(0, px(14)))
            self.vars[key] = (var, None, None)
            self.style_widgets.append(b)
        var = tk.BooleanVar(master=self.window)
        b = ttk.Checkbutton(
            look,
            text='  Linha em branco depois desta parte',
            variable=var,
            style='CardSwitch.TCheckbutton',
            command=self.style_changed,
        )
        b.pack(anchor='w', pady=(px(8), 0))
        self.vars['blank_after'] = (var, None, None)
        self.style_widgets.append(b)

        ttk.Label(look, text='No modelo inteiro', style='CardTitle.TLabel').pack(
            anchor='w', pady=(px(16), px(2))
        )
        self.option_vars = {}
        for key, label in (('video_links', 'Link do vídeo clicável'), ('profile_links', 'Perfil clicável')):
            var = tk.BooleanVar(master=self.window)
            b = ttk.Checkbutton(
                look,
                text='  ' + label,
                variable=var,
                style='CardSwitch.TCheckbutton',
                command=self.options_changed,
            )
            b.pack(anchor='w', pady=(px(4), 0))
            self.option_vars[key] = var
            self.style_widgets.append(b)

    def lay_chips(self, event=None):
        """Two or three chips per row, depending on the room available."""
        px = self.app.px
        width = event.width if event is not None else self.chips_frame.winfo_width()
        columns = 3 if width >= px(560) else 2
        if columns == self.chip_columns:
            return
        self.chip_columns = columns
        for frame, buttons in ((self.chips_frame, self.wildcard_chips), (self.case_frame, self.case_chips)):
            for col in range(3):
                used = col < columns
                frame.columnconfigure(col, weight=1 if used else 0, uniform='chip' if used else '')
            for i, b in enumerate(buttons):
                b.grid(row=i // columns, column=i % columns, sticky='ew', padx=(0, px(4)), pady=(0, px(4)))

    def build_preview(self, parent):
        px = self.app.px
        head = ttk.Frame(parent, style='Surface.TFrame')
        head.pack(fill='x')
        ttk.Label(head, text='Prévia', style='CardTitle.TLabel').pack(side='left')
        self.word_button = ttk.Button(
            head, text='Ver no Word', style='Card.TButton', command=self.open_in_word
        )
        self.word_button.pack(side='right')
        note = ttk.Label(
            parent,
            text='Com uma receita de exemplo. Seu nome e o perfil vêm de Configurações; '
            'as linhas com eles somem enquanto estiverem vazios.',
            style='CardSmall.TLabel',
            wraplength=px(300),
            justify='left',
        )
        note.pack(anchor='w', pady=(px(4), px(8)))
        parent.bind(
            '<Configure>', lambda e: note.configure(wraplength=max(px(120), e.width - px(36))), add='+'
        )
        self.preview = DocPreview(self.app, parent)

    # --- state ------------------------------------------------------------------------
    @property
    def readonly(self):
        return is_builtin(self.name or BUILTIN_NAME)

    def refresh_templates(self):
        active = self.app.settings.get('active_template', BUILTIN_NAME)
        self.names = self.library.names()
        self.template_picker.configure(values=self.names)
        if self.name in self.names:
            self.template_var.set(self.name)
        in_use = (self.name or '').casefold() == active.casefold()
        self.in_use_note.configure(text='' if in_use else f'(em uso: {active})')
        self.use_button.configure(
            text='Em uso nos documentos ✓' if in_use else 'Usar este modelo',
            state='disabled' if in_use else 'normal',
        )
        state = 'disabled' if self.readonly else 'normal'
        for index in (0, 1):  # Renomear, Excluir
            self.more_menu.entryconfigure(index, state=state)

    def open_template(self, name):
        self.flush()
        try:
            self.data = self.library.get(name)
        except TemplateError:
            self.data = default_template()
        self.name = self.data['name']
        self.selected = 0
        self.saved = True
        self.history, self.future = [], []
        self.snapshot = copy.deepcopy(self.data)
        self.last_change = 0.0
        self.status.set('')
        self.refresh_templates()
        self.refresh_sections()
        self.show_section()
        self.refresh_preview()
        self.refresh_history_buttons()

    def refresh_sections(self):
        lb = self.section_list
        lb.delete(0, 'end')
        for i, sec in enumerate(self.data['sections'], 1):
            lb.insert('end', f'{i}. {section_title(sec)}')
        if self.data['sections']:
            self.selected = max(0, min(self.selected, len(self.data['sections']) - 1))
            lb.selection_set(self.selected)
            lb.see(self.selected)
        state = 'disabled' if self.readonly else 'normal'
        count = len(self.data['sections'])
        self.up_button.configure(state='disabled' if self.readonly or self.selected == 0 else 'normal')
        self.down_button.configure(
            state='disabled' if self.readonly or self.selected >= count - 1 else 'normal'
        )
        self.remove_button.configure(state='disabled' if self.readonly or count <= 1 else 'normal')
        self.add_button.configure(state='disabled' if self.readonly or count >= MAX_SECTIONS else state)

    def show_section(self):
        self.loading = True
        sec = self.data['sections'][self.selected]
        self.editor_title.set(f'Parte: {KINDS[sec["kind"]][0]}')
        self.look_title.set(f'Aparência: {KINDS[sec["kind"]][0]}')
        t = self.section_text
        t.configure(state='normal')
        t.delete('1.0', 'end')
        t.insert('1.0', sec['text'])
        self.highlight_text()
        t.edit_reset()
        t.edit_modified(False)
        for key, (var, _, to_label) in self.vars.items():
            value = sec['style'][key]
            var.set(value if to_label is None else to_label.get(value, str(value)))
        for key, var in self.option_vars.items():
            var.set(self.data['options'][key])
        ro = self.readonly
        if ro:
            self.readonly_note.pack(fill='x', pady=(0, self.app.px(10)), before=self.editor_heading)
        else:
            self.readonly_note.pack_forget()
        t.configure(state='disabled' if ro else 'normal')
        if ro:
            t.configure(bg=self.app.colors['surface_alt'])
        else:
            self.app.apply_text_style(t)
        for widget in self.style_widgets:
            if isinstance(widget, ttk.Combobox):
                widget.configure(state='disabled' if ro else 'readonly')
            else:
                widget.configure(state='disabled' if ro else 'normal')
        for b in self.chips:
            b.configure(state='disabled' if ro else 'normal')
        self.loading = False

    # --- events ----------------------------------------------------------------------
    def template_clicked(self, _event=None):
        name = self.template_var.get()
        if name in self.names and name != self.name:
            self.open_template(name)
            if self.name != name:  # could not leave the current one (it has a problem)
                self.template_var.set(self.name)

    def section_clicked(self, _event=None):
        sel = self.section_list.curselection()
        if sel and sel[0] != self.selected:
            self.selected = sel[0]
            self.refresh_sections()
            self.show_section()

    def text_changed(self, _event=None):
        t = self.section_text
        if not t.edit_modified():
            return
        t.edit_modified(False)
        if self.loading or self.readonly:
            return
        self.data['sections'][self.selected]['text'] = t.get('1.0', 'end-1c')
        self.highlight_text()
        self.section_list.delete(self.selected)
        self.section_list.insert(
            self.selected, f'{self.selected + 1}. {section_title(self.data["sections"][self.selected])}'
        )
        self.section_list.selection_set(self.selected)
        self.changed(coalesce=True)

    def style_changed(self):
        if self.loading or self.readonly:
            return
        style = self.data['sections'][self.selected]['style']
        for key, (var, to_value, _) in self.vars.items():
            style[key] = bool(var.get()) if to_value is None else to_value.get(var.get(), style[key])
        self.changed()

    def options_changed(self):
        if self.loading or self.readonly:
            return
        for key, var in self.option_vars.items():
            self.data['options'][key] = bool(var.get())
        self.changed()

    def insert_wildcard(self, wildcard):
        if self.readonly:
            return
        t = self.section_text
        if wildcard in ('{ingredientes}', '{preparo}'):
            # These stand alone on their line.
            line = t.get('insert linestart', 'insert lineend')
            if line.strip():
                t.mark_set('insert', 'insert lineend')
                wildcard = '\n' + wildcard
        t.insert('insert', wildcard)
        t.focus_set()

    def wrap_case(self, mode):
        """Put a case tag around the selected text (or an empty pair with the cursor inside)."""
        if self.readonly:
            return
        t = self.section_text
        opening, closing = open_tag(mode), close_tag(mode)
        try:
            first, last = t.index('sel.first'), t.index('sel.last')
        except tk.TclError:
            t.insert('insert', opening + closing)
            t.mark_set('insert', f'insert - {len(closing)}c')
        else:
            t.insert(last, closing)
            t.insert(first, opening)
            t.tag_remove('sel', '1.0', 'end')
        t.focus_set()

    def highlight_text(self):
        """Colour wildcards and case tags so the braces read as "special", not as typos."""
        t = self.section_text
        c = self.app.colors
        t.tag_configure('wildcard', foreground=c['accent'])
        t.tag_configure('casetag', foreground=c['muted'], background=c['pale'])
        for tag in ('wildcard', 'casetag'):
            t.tag_remove(tag, '1.0', 'end')
        text = t.get('1.0', 'end-1c')
        for match in re.finditer(r'\{/?[^{}\n]{3,30}\}', text):
            name = match.group().strip('{}/')
            kind = 'wildcard' if match.group() in WILDCARD_NAMES else 'casetag' if tag_mode(name) else None
            if kind:
                t.tag_add(kind, f'1.0+{match.start()}c', f'1.0+{match.end()}c')

    def move(self, step, coalesce=False):
        i, j = self.selected, self.selected + step
        sections = self.data['sections']
        if self.readonly or not 0 <= j < len(sections):
            return
        sections[i], sections[j] = sections[j], sections[i]
        self.selected = j
        self.refresh_sections()
        self.changed(coalesce=coalesce)

    def add(self, kind):
        if self.readonly or len(self.data['sections']) >= MAX_SECTIONS:
            return
        self.data['sections'].insert(self.selected + 1, section(kind))
        self.selected += 1
        self.refresh_sections()
        self.show_section()
        self.changed()
        self.section_text.focus_set()

    def remove(self):
        sections = self.data['sections']
        if self.readonly or len(sections) <= 1:
            return
        if '{ingredientes}' in sections[self.selected]['text'] and not feedback.ask(
            self.app,
            'Remover a seção dos ingredientes?',
            'Sem ela, a lista de ingredientes não aparece no documento e o modelo não pode ser usado '
            'até você colocar {ingredientes} em outra seção.',
            confirm='Remover',
            cancel='Manter',
            danger=True,
        ):
            return
        del sections[self.selected]
        self.refresh_sections()
        self.show_section()
        self.changed()

    def changed(self, coalesce=False):
        """Record an edit: undo history, preview, and a save half a second later."""
        now = time.monotonic()
        # Typing or dragging in quick succession is one step for "Desfazer".
        if not (coalesce and now - self.last_change < 1.5 and self.history):
            self.history.append(self.snapshot)
            del self.history[:-50]
        self.last_change = now if coalesce else 0.0
        self.snapshot = copy.deepcopy(self.data)
        self.future = []
        self.refresh_history_buttons()
        self.saved = False
        self.schedule_preview()
        if self._save_job is not None:
            self.window.after_cancel(self._save_job)
        self._save_job = self.window.after(500, self.save)
        notes = problems(self.data)
        self.status.set(notes[0] if notes else 'Guardando…')

    def refresh_history_buttons(self):
        ro = self.readonly
        self.undo_button.configure(state='disabled' if ro or not self.history else 'normal')
        self.redo_button.configure(state='disabled' if ro or not self.future else 'normal')

    def restore(self, data):
        self.data = data
        self.snapshot = copy.deepcopy(data)
        self.last_change = 0.0
        self.selected = min(self.selected, len(data['sections']) - 1)
        self.refresh_sections()
        self.show_section()
        self.refresh_history_buttons()
        self.saved = False
        self.schedule_preview()
        if self._save_job is not None:
            self.window.after_cancel(self._save_job)
        self._save_job = self.window.after(500, self.save)

    def undo(self, _event=None):
        if self.readonly or not self.history:
            return 'break'
        self.future.append(copy.deepcopy(self.data))
        self.restore(self.history.pop())
        self.status.set('Desfeito.')
        return 'break'

    def redo(self, _event=None):
        if self.readonly or not self.future:
            return 'break'
        self.history.append(copy.deepcopy(self.data))
        self.restore(self.future.pop())
        self.status.set('Refeito.')
        return 'break'

    def schedule_preview(self):
        if self._preview_job is not None:
            self.window.after_cancel(self._preview_job)
        self._preview_job = self.window.after(120, self.refresh_preview)

    def refresh_preview(self):
        self._preview_job = None
        self.preview.show(sample_paragraphs(self.app, self.data))

    def save(self):
        """Store the template being edited. Returns False if it cannot be stored yet."""
        self._save_job = None
        if self.readonly or self.saved:
            return True
        try:
            self.data = self.library.save(self.data, old_name=self.name)
        except TemplateError as exc:
            self.status.set('Ainda não guardei: ' + str(exc))
            return False
        except OSError as exc:
            diagnostic(self.app.home, exc, 'modelo do documento')
            self.status.set('Não consegui guardar o modelo. Confira o espaço no disco e tente de novo.')
            return False
        self.saved = True
        notes = problems(self.data)
        self.status.set(notes[0] if notes else 'Tudo guardado ✓')
        return True

    def flush(self):
        if self._save_job is not None:
            self.window.after_cancel(self._save_job)
            self._save_job = None
        return self.save() if self.data is not None else True

    def start_tutorial(self, first=False):
        """Como montar e editar seus modelos (offered by itself the first time)."""
        if getattr(self, 'tutorial', None) is not None:
            self.tutorial.close()
        if self.window.winfo_exists():
            self.tutorial = Tutorial(self, first=first)
        return self.tutorial

    # --- template actions -------------------------------------------------------------
    def use_template(self):
        if not self.flush():
            return
        self.app.set_active_template(self.name)
        self.refresh_templates()
        self.status.set(f'Pronto! Os próximos documentos vão usar "{self.name}".')
        if self.on_change:
            self.on_change()

    def duplicate(self):
        if not self.flush():
            return
        try:
            data = self.library.duplicate(self.name)
        except (TemplateError, OSError) as exc:
            self.status.set(str(exc) if isinstance(exc, TemplateError) else 'Não consegui criar a cópia.')
            return
        self.open_template(data['name'])
        self.status.set(f'Criei "{data["name"]}". Agora é só mudar o que quiser.')

    def ask_name(self, title, initial):
        app, px = self.app, self.app.px
        w, outer, buttons = feedback._dialog(app, title)
        ttk.Label(outer, text=title, style='Section.TLabel').pack(anchor='w')
        ttk.Label(outer, text='Nome do modelo', style='TLabel').pack(anchor='w', pady=(px(10), px(4)))
        var = tk.StringVar(master=w, value=initial)
        entry = ttk.Entry(outer, textvariable=var, width=40)
        entry.pack(fill='x')
        result = {'value': None}

        def done(value):
            result['value'] = value
            w.destroy()

        ttk.Button(
            buttons, text='Salvar nome', style='Primary.TButton', command=lambda: done(var.get())
        ).pack(side='right', padx=(px(8), 0))
        ttk.Button(buttons, text='Cancelar', style='Ghost.TButton', command=lambda: done(None)).pack(
            side='right'
        )
        w.bind('<Return>', lambda e: done(var.get()))
        w.bind('<Escape>', lambda e: done(None))
        w.protocol('WM_DELETE_WINDOW', lambda: done(None))
        feedback._show_centered(app, w)
        entry.select_range(0, 'end')
        run_modal(app, w, focus=entry)
        return result['value']

    def rename(self):
        if self.readonly or not self.flush():
            return
        new = self.ask_name('Renomear modelo', self.name)
        if new is None or new.strip() == self.name:
            return
        old = self.name
        try:
            data = self.library.rename(old, new)
        except TemplateError as exc:
            self.status.set(str(exc))
            return
        except OSError as exc:
            diagnostic(self.app.home, exc, 'renomear modelo')
            self.status.set('Não consegui renomear o modelo.')
            return
        if self.app.settings.get('active_template', '').casefold() == old.casefold():
            self.app.set_active_template(data['name'])
            if self.on_change:
                self.on_change()
        self.open_template(data['name'])
        self.status.set('Nome trocado ✓')

    def delete(self):
        if self.readonly:
            return
        name = self.name
        confirmed = feedback.ask(
            self.app,
            f'Excluir o modelo "{name}"?',
            'Os documentos que você já criou continuam iguais. Só o modelo deixa de existir.',
            confirm='Excluir',
            cancel='Manter',
            danger=True,
        )
        if not confirmed:
            return
        if self._save_job is not None:
            self.window.after_cancel(self._save_job)
            self._save_job = None
        try:
            self.library.delete(name)
        except (TemplateError, OSError) as exc:
            self.status.set(str(exc) if isinstance(exc, TemplateError) else 'Não consegui excluir o modelo.')
            return
        self.data = None
        if self.app.settings.get('active_template', '').casefold() == name.casefold():
            self.app.set_active_template(BUILTIN_NAME)
            if self.on_change:
                self.on_change()
        self.open_template(BUILTIN_NAME)
        self.status.set(f'"{name}" foi excluído.')

    def open_in_word(self):
        """Create a sample document with this template and open it in Word."""
        if getattr(self, 'opening_sample', False):
            return  # a double click opens one sample, not two
        self.opening_sample = True
        self.word_button.configure(state='disabled')

        def ready():
            self.opening_sample = False
            if self.window.winfo_exists():
                self.word_button.configure(state='normal')

        self.window.after(1500, ready)
        folder = Path(self.app.home) / SAMPLES
        try:
            data = clean_template(copy.deepcopy(self.data))
        except TemplateError as exc:
            self.status.set(str(exc))
            return
        try:
            folder.mkdir(parents=True, exist_ok=True)
            doc = build_document(sample_paragraphs(self.app, data))
            for i in range(1, 30):
                path = folder / (f'Amostra - {data["name"]}' + (f' ({i})' if i > 1 else '') + '.docx')
                try:
                    doc.save(path)  # samples are ours; an older one may be replaced
                    break
                except PermissionError:
                    continue  # still open in Word
            else:
                raise PermissionError(path)
        except OSError as exc:
            diagnostic(self.app.home, exc, 'amostra do modelo')
            self.status.set(
                'Não consegui criar a amostra. Feche as amostras abertas no Word e tente de novo.'
            )
            return
        self.last_sample = path
        self.status.set('Abrindo a amostra no Word…')
        if not getattr(self.app, 'no_open', False):
            open_path(path)

    def close(self):
        if not self.flush():
            keep = feedback.choose(
                self.app,
                'O modelo ainda não foi guardado',
                self.status.get().removeprefix('Ainda não guardei: '),
                [('Voltar e arrumar', True, 'primary'), ('Fechar sem guardar', False, 'ghost')],
                icon='alert',
                escape=True,
            )
            if keep:
                return
        self.stop_timers()
        if self.window.winfo_exists():
            self.window.grab_release()
            self.window.destroy()
        if self.parent is not self.app.root and self.parent.winfo_exists():
            try:
                self.parent.grab_set()
            except tk.TclError:
                pass

    def stop_timers(self):
        """Cancel pending saves/previews and the tour before the window goes away."""
        for name in ('_save_job', '_preview_job'):
            job = getattr(self, name, None)
            if job is not None:
                try:
                    self.window.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, name, None)
        if getattr(self, 'tutorial', None) is not None:
            self.tutorial.close()


class TemplatesMixin:
    """App methods: which template documents use, and the editor window."""

    @property
    def templates(self):
        return TemplateLibrary(self.home)

    def active_template(self):
        """The template documents use. If its file is gone or damaged, that's Modelo Padrão,
        and the settings say so too (instead of naming a template that isn't used)."""
        library = self.templates
        name = self.settings.get('active_template', BUILTIN_NAME)
        if not library.exists(name):
            self.settings['active_template'] = BUILTIN_NAME
        return library.resolve(self.settings['active_template'])

    def set_active_template(self, name):
        self.settings['active_template'] = name
        try:
            self.store.save(self.settings, self.local_keys)
        except OSError as exc:
            diagnostic(self.home, exc, 'modelo em uso')
            feedback.show_error(self, 'disk')

    def template_editor(self, parent=None, on_change=None, tutorial=False):
        editor = getattr(self, 'template_window', None)
        if editor is not None and editor.window.winfo_exists():
            editor.window.lift()
            if tutorial:
                editor.start_tutorial()
            return editor
        self.template_window = TemplateEditor(self, parent, on_change, tutorial=tutorial)
        return self.template_window
