"""The Settings window: everyday choices first, technical ones last.

The side navigation, the window itself and saving; each page is built by a ``tab_*`` function."""

import os
import tkinter as tk
from tkinter import ttk

from receitas.config.validation import NAME_REQUIRED, SetupError, save_configuration
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback, scrolling
from receitas.ui.motion import fade_in
from receitas.ui.settings.form import form_helpers
from receitas.ui.settings.tabs_about import tab_credits
from receitas.ui.settings.tabs_ai import tab_advanced, tab_ai
from receitas.ui.settings.tabs_connections import tab_drive, tab_keys, tab_updates
from receitas.ui.settings.tabs_everyday import tab_appearance, tab_documents, tab_routine
from receitas.ui.theme import safe_grab

TABS = [
    ('routine', 'Rotina'),
    ('documents', 'Documentos'),
    ('appearance', 'Aparência'),
    ('keys', 'Chaves'),
    ('drive', 'Google Drive'),
    ('updates', 'Atualizações'),
    ('ai', 'Inteligência artificial'),
    ('advanced', 'Avançado'),
    ('credits', 'Créditos'),
]


class SideNav(ttk.Frame):
    """A calm vertical list of sections (instead of crowded tabs)."""

    def __init__(self, parent, app, on_change=None):
        super().__init__(parent)
        self.app = app
        self.buttons = []
        self.pages = []
        self.labels = []
        self.current = 0
        self.on_change = on_change
        self.host = ttk.Frame(parent)

    def add(self, page, text):
        index = len(self.pages)
        b = ttk.Button(self, text=text, style='Nav.TButton', command=lambda: self.select(index))
        b.pack(fill='x', pady=(0, self.app.px(2)))
        self.buttons.append(b)
        self.pages.append(page)
        self.labels.append(text)
        if index == 0:
            self.select(0)

    def select(self, index=None):
        """Show a section by index; without arguments, return the current section index."""
        if index is None:
            return self.current
        previous, self.current = self.current, index
        for i, (button, page) in enumerate(zip(self.buttons, self.pages, strict=True)):
            button.configure(style='NavActive.TButton' if i == index else 'Nav.TButton')
            if i != index:
                page.pack_forget()
                page.place_forget()
        page = self.pages[index]
        motion = getattr(self.app, 'motion', None)
        if (
            motion is None
            or motion.reduced()
            or previous == index
            or page.winfo_manager()
            or not self.winfo_viewable()
            or self.host.winfo_width() <= 1
        ):
            page.pack(fill='both', expand=True)
            return index
        # Slide in from the side it comes from: the section moves as one piece (``place``), so
        # nothing inside is laid out again; it settles back into the normal layout at the end.
        shift = self.app.px(28) * (1 if index > previous else -1)
        page.place(in_=self.host, x=shift, y=0, relwidth=1, relheight=1)

        def settle() -> None:
            if self.current == index and page.winfo_exists():
                page.place_forget()
                page.pack(fill='both', expand=True)

        motion.tween(
            shift, 0, 170, lambda v: page.place_configure(x=int(v)), settle, key=('settings', str(self.host))
        )
        return index

    def tab(self, index, _option='text'):
        """ttk.Notebook-style access to a tab's label (only the text is kept)."""
        return self.labels[index]


TAB_BUILDERS = {
    'routine': tab_routine,
    'documents': tab_documents,
    'appearance': tab_appearance,
    'keys': tab_keys,
    'drive': tab_drive,
    'updates': tab_updates,
    'ai': tab_ai,
    'advanced': tab_advanced,
    'credits': tab_credits,
}
assert list(TAB_BUILDERS) == [key for key, _ in TABS]


class SettingsMixin:
    """Configurações; mixed into ``App``."""

    def settings_window(self, tab=None):
        if self.busy:
            return
        if getattr(self, 'intro_dialog', None) and self.intro_dialog.winfo_exists():
            self.intro_dialog.lift()
            return
        if getattr(self, 'settings_dialog', None) and self.settings_dialog.winfo_exists():
            self.settings_dialog.lift()
            return
        px = self.px
        c = self.colors
        w = tk.Toplevel(self.root)
        self.settings_dialog = w
        fade_in(self, w)
        w.title('Configurações')
        w.configure(bg=c['bg'])
        w.geometry(
            f'{min(px(860), self.root.winfo_screenwidth() - 60)}x{min(px(720), self.root.winfo_screenheight() - 80)}'
        )
        w.transient(self.root)
        safe_grab(w)
        outer = ttk.Frame(w, padding=self.space('xl'))
        outer.pack(fill='both', expand=True)
        ttk.Label(outer, text='Configurações', style='Title.TLabel').pack(anchor='w', pady=(0, px(12)))
        buttons = ttk.Frame(outer)
        buttons.pack(side='bottom', fill='x', pady=(px(14), 0))
        middle = ttk.Frame(outer)
        middle.pack(fill='both', expand=True)
        tabs = SideNav(middle, self)
        tabs.pack(side='left', fill='y', padx=(0, px(18)))
        tabs.host.pack(side='left', fill='both', expand=True)
        self.settings_tabs = tabs
        wrap = px(500)
        pages = {}

        def page(key, label):
            shell = self.card(tabs.host, 'Card.TFrame', padding=px(4))
            tabs.add(shell, label)
            canvas = tk.Canvas(shell, bg=c['surface'], highlightthickness=0)
            bar = ttk.Scrollbar(
                shell, orient='vertical', command=canvas.yview, style='Surface.Vertical.TScrollbar'
            )
            bar.pack(side='right', fill='y')
            canvas.pack(side='left', fill='both', expand=True)
            canvas.configure(yscrollcommand=bar.set)
            content = ttk.Frame(canvas, style='Surface.TFrame', padding=(px(18), px(14), px(18), px(16)))
            item = canvas.create_window((0, 0), window=content, anchor='nw')
            content.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
            canvas.bind('<Configure>', lambda e: canvas.itemconfigure(item, width=e.width))

            scrolling.register(canvas, px(24))  # the wheel works anywhere on the page, even on new rows
            pages[key] = content
            return content

        for key, label in TABS:
            page(key, label)
        if tab is not None:
            index = next((i for i, (key, _) in enumerate(TABS) if key == tab), tab)
            tabs.select(index)
        vals = {}
        form = form_helpers(self, w, wrap, vals)
        extras = {}
        for key, build in TAB_BUILDERS.items():
            extras.update(build(self, form, pages[key]) or {})
        prompt, modevar = extras['prompt'], extras['modevar']

        def save():
            settings = dict(self.settings)
            settings.update({k: v.get() for k, v in vals.items() if k in settings})
            settings.update(
                prompt=prompt.get('1.0', 'end-1c'),
                cleanup_pass=modevar.get() == 'audit',
                double_check=modevar.get() == 'double',
            )
            if not settings['output'].strip():
                feedback.choose(
                    self,
                    'Falta a pasta',
                    'Escolha a pasta onde os documentos vão ficar (aba Rotina).',
                    [('Entendi', True, 'primary')],
                )
                return
            if not settings['author'].strip():
                tabs.select(next(i for i, (key, _) in enumerate(TABS) if key == 'appearance'))
                feedback.choose(self, 'Falta o seu nome', NAME_REQUIRED, [('Entendi', True, 'primary')])
                return
            if not settings['prompt'].strip():
                feedback.choose(
                    self,
                    'Confira a aba Avançado',
                    'As instruções da leitura não podem ficar vazias. '
                    'Se tiver dúvida, clique em "Voltar instruções ao padrão".',
                    [('Entendi', True, 'primary')],
                )
                return
            keys = {k: vals[k].get().strip() for k in ('YOUTUBE_API_KEY', 'GROQ_API_KEY')}
            listen_mode = vals.get('_listen_mode')
            if listen_mode is not None and listen_mode.get() != getattr(listen_mode, 'initial', None):
                # Choosing the option here is her answer: no question later.
                settings['auto_transcribe_audio'] = listen_mode.get() == 'listen'
                settings['audio_consent_asked'] = True
            try:
                save_configuration(self, settings, keys)
            except SetupError as exc:
                feedback.choose(
                    self, 'Confira os dados', str(exc), [('Entendi', True, 'primary')], icon='alert'
                )
                return
            except OSError as exc:
                diagnostic(self.home, exc, 'configurações')
                feedback.show_error(self, 'disk')
                return
            w.destroy()
            self.thumbs.enabled = settings['show_thumbnails'] and not os.environ.get('ESQUEMATIZADOR_OFFLINE')
            if self.thumbs.enabled:
                self.thumbs.failed.clear()
            self.style()
            self.update_mode()
            self.adjust_access_size()
            self.toast('Configurações salvas ✓')

        ttk.Button(buttons, text='Salvar configurações', style='Primary.TButton', command=save).pack(
            side='right'
        )
        ttk.Button(buttons, text='Cancelar', style='Ghost.TButton', command=w.destroy).pack(
            side='right', padx=(0, px(8))
        )
        w.bind('<Escape>', lambda e: w.destroy())
