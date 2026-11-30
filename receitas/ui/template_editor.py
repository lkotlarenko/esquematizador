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
from receitas.ui.theme import bind_shortcut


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

    def __init__(self, app, parent=None, on_change=None):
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

    # --- window ---------------------------------------------------------------------
    def build(self):
        app, px, c = self.app, self.app.px, self.app.colors
        w = self.window = tk.Toplevel(self.parent)
        w.title('Modelos de documento')
        w.configure(bg=c['bg'])
        width = min(px(1240), w.winfo_screenwidth() - 40)
        height = min(px(760), w.winfo_screenheight() - 70)
        w.geometry(f'{width}x{height}')
        w.minsize(min(px(980), width), min(px(560), height))
        w.transient(self.parent)
        outer = ttk.Frame(w, padding=px(20))
        outer.pack(fill='both', expand=True)
        head = ttk.Frame(outer)
        head.pack(fill='x', pady=(0, px(12)))
        ttk.Label(head, text='Modelos de documento', style='Title.TLabel').pack(anchor='w')
        ttk.Label(
            head,
            text='Monte o jeito que as receitas ficam no Word. As mudanças são guardadas sozinhas.',
            style='Sub.TLabel',
        ).pack(anchor='w')
        foot = ttk.Frame(outer)
        foot.pack(side='bottom', fill='x', pady=(px(12), 0))
        self.status = tk.StringVar(master=w)
        self.status_label = ttk.Label(foot, textvariable=self.status, style='Sub.TLabel')
        self.status_label.pack(side='left')
        ttk.Button(foot, text='Fechar', style='Primary.TButton', command=self.close).pack(side='right')
        self.redo_button = ttk.Button(foot, text='Refazer', style='Ghost.TButton', command=self.redo)
        self.redo_button.pack(side='right', padx=(0, self.app.px(8)))
        self.undo_button = ttk.Button(foot, text='Desfazer', style='Ghost.TButton', command=self.undo)
        self.undo_button.pack(side='right')
        body = ttk.Frame(outer)
        body.pack(fill='both', expand=True)
        body.columnconfigure(0, weight=0, minsize=px(250))
        body.columnconfigure(1, weight=1, minsize=px(380), uniform='wide')
        body.columnconfigure(2, weight=1, minsize=px(340), uniform='wide')
        body.rowconfigure(0, weight=1)
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky='nsew', padx=(0, px(14)))
        self.build_templates(left)
        self.build_sections(left)
        middle = app.card(body, 'Card.TFrame', padding=4)
        middle.grid(row=0, column=1, sticky='nsew', padx=(0, px(14)))
        self.build_editor(middle)
        right = app.card(body, 'Card.TFrame')
        right.grid(row=0, column=2, sticky='nsew')
        self.build_preview(right)
        w.protocol('WM_DELETE_WINDOW', self.close)
        w.bind('<Escape>', lambda e: self.close())
        for key, action in (('z', self.undo), ('y', self.redo), ('Z', self.redo)):
            # Inside the text box, Ctrl+Z undoes typing (the box's own undo) instead.
            bind_shortcut(w, key, lambda e, a=action: None if isinstance(e.widget, tk.Text) else a(), add='+')
        self.grab()

    def grab(self):
        try:
            self.window.grab_set()
        except tk.TclError:
            pass

    def listbox(self, parent, height):
        c = self.app.colors
        box = self.app.card(parent, 'Field.TFrame', padding=4)
        box.pack(fill='both', expand=True)
        lb = tk.Listbox(
            box,
            height=height,
            width=26,
            activestyle='none',
            exportselection=False,
            font=self.app.bodyfont,
            bg=c['field'],
            fg=c['ink'],
            selectbackground=c['select'],
            selectforeground=c['ink'],
            highlightthickness=0,
            borderwidth=0,
            relief='flat',
        )
        lb.pack(fill='both', expand=True)
        return lb

    def build_templates(self, parent):
        px = self.app.px
        card = self.app.card(parent, 'Card.TFrame')
        card.pack(fill='x')
        ttk.Label(card, text='Modelos', style='CardTitle.TLabel').pack(anchor='w')
        ttk.Label(card, text='✓ é o modelo usado nos documentos novos.', style='CardSmall.TLabel').pack(
            anchor='w', pady=(0, px(6))
        )
        self.template_list = self.listbox(card, 4)
        self.template_list.bind('<<ListboxSelect>>', self.template_clicked)
        self.use_button = ttk.Button(
            card, text='Usar este modelo', style='CardPrimary.TButton', command=self.use_template
        )
        self.use_button.pack(fill='x', pady=(px(8), 0))
        row = ttk.Frame(card, style='Surface.TFrame')
        row.pack(fill='x', pady=(px(6), 0))
        self.duplicate_button = ttk.Button(
            row, text='Duplicar', style='CardChip.TButton', command=self.duplicate
        )
        self.duplicate_button.pack(side='left')
        self.rename_button = ttk.Button(row, text='Renomear', style='CardChip.TButton', command=self.rename)
        self.rename_button.pack(side='left', padx=(px(2), 0))
        self.delete_button = ttk.Button(row, text='Excluir', style='CardChip.TButton', command=self.delete)
        self.delete_button.pack(side='left', padx=(px(2), 0))
        self.starter_menu = tk.Menu(self.window, tearoff=False)
        for key, (label, hint, _, _) in STARTERS.items():
            self.starter_menu.add_command(
                label=f'{label} — {hint}', command=lambda k=key: self.new_from_starter(k)
            )
        more = ttk.Frame(card, style='Surface.TFrame')
        more.pack(fill='x', pady=(px(6), 0))
        self.starter_button = ttk.Button(
            more, text='+ Modelo pronto', style='CardChip.TButton', command=self.show_starters
        )
        self.starter_button.pack(side='left')
        # Sharing is rarely used: it lives in a small menu instead of two more buttons.
        self.share_menu = tk.Menu(self.window, tearoff=False)
        self.share_menu.add_command(label='Enviar este modelo para alguém…', command=self.export_template)
        self.share_menu.add_command(label='Abrir um modelo recebido…', command=self.import_template)
        self.share_button = ttk.Button(
            more, text='Compartilhar ▾', style='CardChip.TButton', command=self.show_share
        )
        self.share_button.pack(side='left', padx=(px(2), 0))

    def build_sections(self, parent):
        px = self.app.px
        card = self.app.card(parent, 'Card.TFrame')
        card.pack(fill='both', expand=True, pady=(px(14), 0))
        ttk.Label(card, text='Seções, de cima para baixo', style='CardTitle.TLabel').pack(anchor='w')
        ttk.Label(card, text='Arraste uma seção para mudar a ordem.', style='CardSmall.TLabel').pack(
            anchor='w'
        )
        self.add_button = ttk.Button(
            card, text='+ Adicionar seção', style='Card.TButton', command=self.show_add
        )
        self.add_button.pack(side='bottom', fill='x', pady=(px(6), 0))
        tools = ttk.Frame(card, style='Surface.TFrame')
        tools.pack(side='bottom', fill='x', pady=(px(8), 0))
        self.section_list = self.listbox(card, 8)
        self.section_list.bind('<<ListboxSelect>>', self.section_clicked)
        self.section_list.bind('<B1-Motion>', self.drag_section)
        self.up_button = ttk.Button(
            tools, text='↑', width=3, style='Card.TButton', command=lambda: self.move(-1)
        )
        self.up_button.pack(side='left')
        self.down_button = ttk.Button(
            tools, text='↓', width=3, style='Card.TButton', command=lambda: self.move(1)
        )
        self.down_button.pack(side='left', padx=(px(4), 0))
        self.remove_button = ttk.Button(
            tools, text='Remover seção', style='CardChip.TButton', command=self.remove
        )
        self.remove_button.pack(side='right')
        self.add_menu = tk.Menu(self.window, tearoff=False)
        for kind, (label, _, _) in KINDS.items():
            self.add_menu.add_command(label=label, command=lambda k=kind: self.add(k))

    def show_share(self):
        b = self.share_button
        try:
            self.share_menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
        finally:
            self.share_menu.grab_release()

    def show_starters(self):
        b = self.starter_button
        try:
            self.starter_menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
        finally:
            self.starter_menu.grab_release()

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

    def build_editor(self, parent):
        app, px, c = self.app, self.app.px, self.app.colors
        canvas = tk.Canvas(parent, bg=c['surface'], highlightthickness=0)
        bar = ttk.Scrollbar(parent, orient='vertical', command=canvas.yview)
        bar.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        canvas.configure(yscrollcommand=bar.set)
        page = ttk.Frame(canvas, style='Surface.TFrame', padding=(px(16), px(12), px(16), px(16)))
        item = canvas.create_window((0, 0), window=page, anchor='nw')
        page.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(item, width=e.width))

        def wheel(e):
            if isinstance(e.widget, (tk.Text, ttk.Combobox)):
                return None
            canvas.yview_scroll(-1 if getattr(e, 'num', 0) == 4 or getattr(e, 'delta', 0) > 0 else 1, 'units')
            return 'break'

        def bind_children(widget):
            for seq in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
                widget.bind(seq, wheel, add='+')
            for child in widget.winfo_children():
                bind_children(child)

        self.window.after_idle(lambda: bind_children(parent))
        self.editor_canvas = canvas
        wrap = px(340)
        self.wrapping = []

        def rewrap(event):
            for label, inset in self.wrapping:
                if label.winfo_exists() and str(label.winfo_toplevel()) == str(self.window):
                    label.configure(wraplength=max(px(120), event.width - inset))

        page.bind('<Configure>', rewrap, add='+')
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
            text='Texto da seção (cada linha vira uma linha no Word)',
            style='Card.TLabel',
            justify='left',
        )
        label.pack(anchor='w')
        self.wrapping.append((label, px(36)))
        holder = ttk.Frame(page, style='Surface.TFrame')
        holder.pack(fill='x', pady=(px(4), 0))
        self.section_text = app.textbox(holder, height=5)
        self.section_text.bind('<<Modified>>', self.text_changed)
        ttk.Label(page, text='Clique para colocar no texto:', style='CardSmall.TLabel').pack(
            anchor='w', pady=(px(10), px(4))
        )
        chips = ttk.Frame(page, style='Surface.TFrame')
        chips.pack(fill='x')
        self.wildcard_hint = tk.StringVar(master=self.window, value='')
        self.chips = []
        columns = 2
        for i, (wildcard, label, hint) in enumerate(WILDCARDS):
            b = ttk.Button(
                chips,
                text=label,
                style='CardChip.TButton',
                command=lambda w=wildcard: self.insert_wildcard(w),
            )
            b.grid(row=i // columns, column=i % columns, sticky='ew', padx=(0, px(4)), pady=(0, px(4)))
            b.bind('<Enter>', lambda e, w=wildcard, h=hint: self.wildcard_hint.set(f'{w} — {h}'), add='+')
            b.bind('<FocusIn>', lambda e, w=wildcard, h=hint: self.wildcard_hint.set(f'{w} — {h}'), add='+')
            self.chips.append(b)
        for col in range(columns):
            chips.columnconfigure(col, weight=1)
        hint = ttk.Label(
            page, textvariable=self.wildcard_hint, style='CardSmall.TLabel', wraplength=wrap, justify='left'
        )
        hint.pack(anchor='w')
        self.wrapping.append((hint, px(36)))
        case_label = ttk.Label(
            page,
            text='Mudar as letras só de um pedaço (selecione e clique):',
            style='CardSmall.TLabel',
            justify='left',
        )
        case_label.pack(anchor='w', pady=(px(8), px(4)))
        self.wrapping.append((case_label, px(36)))
        case_chips = ttk.Frame(page, style='Surface.TFrame')
        case_chips.pack(fill='x')
        for i, (mode, label) in enumerate(
            (
                ('upper', 'MAIÚSCULAS'),
                ('lower', 'minúsculas'),
                ('sentence', 'Primeira maiúscula'),
                ('first', 'Sempre maiúscula'),
            )
        ):
            b = ttk.Button(
                case_chips, text=label, style='CardChip.TButton', command=lambda m=mode: self.wrap_case(m)
            )
            b.grid(row=i // columns, column=i % columns, sticky='ew', padx=(0, px(4)), pady=(0, px(4)))
            tip = f'Coloca {open_tag(mode)} e {close_tag(mode)} em volta do pedaço escolhido.'
            b.bind('<Enter>', lambda e, t=tip: self.wildcard_hint.set(t), add='+')
            self.chips.append(b)
        for col in range(columns):
            case_chips.columnconfigure(col, weight=1)

        ttk.Label(page, text='Aparência desta seção', style='CardTitle.TLabel').pack(
            anchor='w', pady=(px(14), px(4))
        )
        grid = ttk.Frame(page, style='Surface.TFrame')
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
        combo(1, 0, 'align', 'Alinhamento', ALIGNMENTS)
        combo(1, 1, 'space_after', 'Espaço entre linhas', SPACING)
        combo(2, 0, 'color', 'Cor das letras', COLORS)
        combo(2, 1, 'highlight', 'Fundo das letras', HIGHLIGHTS)
        combo(3, 0, 'list', 'Lista', LISTS)
        combo(3, 1, 'case', 'Letras', CASES)
        marks = ttk.Frame(page, style='Surface.TFrame')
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
            page,
            text='  Linha em branco depois da seção',
            variable=var,
            style='CardSwitch.TCheckbutton',
            command=self.style_changed,
        )
        b.pack(anchor='w', pady=(px(8), 0))
        self.vars['blank_after'] = (var, None, None)
        self.style_widgets.append(b)

        ttk.Label(page, text='No modelo inteiro', style='CardTitle.TLabel').pack(
            anchor='w', pady=(px(16), px(2))
        )
        self.option_vars = {}
        for key, label in (('video_links', 'Link do vídeo clicável'), ('profile_links', 'Perfil clicável')):
            var = tk.BooleanVar(master=self.window)
            b = ttk.Checkbutton(
                page,
                text='  ' + label,
                variable=var,
                style='CardSwitch.TCheckbutton',
                command=self.options_changed,
            )
            b.pack(anchor='w', pady=(px(4), 0))
            self.option_vars[key] = var
            self.style_widgets.append(b)

    def build_preview(self, parent):
        px = self.app.px
        head = ttk.Frame(parent, style='Surface.TFrame')
        head.pack(fill='x')
        ttk.Label(head, text='Prévia', style='CardTitle.TLabel').pack(side='left')
        ttk.Button(head, text='Ver no Word', style='Card.TButton', command=self.open_in_word).pack(
            side='right'
        )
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
        lb = self.template_list
        lb.delete(0, 'end')
        for name in self.names:
            lb.insert('end', ('✓  ' if name.casefold() == active.casefold() else '     ') + name)
        if self.name in self.names:
            index = self.names.index(self.name)
            lb.selection_clear(0, 'end')
            lb.selection_set(index)
            lb.see(index)
        in_use = (self.name or '').casefold() == active.casefold()
        self.use_button.configure(
            text='Em uso nos documentos ✓' if in_use else 'Usar este modelo',
            state='disabled' if in_use else 'normal',
        )
        for b in (self.rename_button, self.delete_button):
            b.configure(state='disabled' if self.readonly else 'normal')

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
        self.editor_title.set(f'Seção: {KINDS[sec["kind"]][0]}')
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
        sel = self.template_list.curselection()
        if sel and self.names[sel[0]] != self.name:
            self.open_template(self.names[sel[0]])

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
            self.grab()
            return
        self.grab()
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
        entry.focus_set()
        entry.select_range(0, 'end')
        try:
            w.grab_set()
        except tk.TclError:
            pass
        app.last_question = {'title': title, 'window': w, 'entry': var, 'done': done}
        app.root.wait_window(w)
        self.grab()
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
        self.grab()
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
            self.grab()
            if keep:
                return
        if self.window.winfo_exists():
            self.window.grab_release()
            self.window.destroy()
        if self.parent is not self.app.root and self.parent.winfo_exists():
            try:
                self.parent.grab_set()
            except tk.TclError:
                pass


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

    def template_editor(self, parent=None, on_change=None):
        editor = getattr(self, 'template_window', None)
        if editor is not None and editor.window.winfo_exists():
            editor.window.lift()
            return editor
        self.template_window = TemplateEditor(self, parent, on_change)
        return self.template_window
