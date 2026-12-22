"""The welcome guide: a calm, scrollable, step-by-step setup. No network on Tk's thread."""

from __future__ import annotations

import tkinter as tk
from functools import partial
from pathlib import Path
from tkinter import filedialog, ttk
from typing import TYPE_CHECKING

from receitas.config.store import KEY_NAMES
from receitas.config.validation import (
    NAME_REQUIRED,
    SetupError,
    normalized_key,
    required_name,
    save_configuration,
)
from receitas.documents.formatting import validate_options
from receitas.services.drive import detect_sync_folders, suggested_folder
from receitas.services.keys import LINKS
from receitas.storage.files import atomic_json
from receitas.storage.recovery import diagnostic
from receitas.texts import AI_NOTICE, on_site
from receitas.ui import feedback, present, scrolling, window_size
from receitas.ui.access_code import OK, AccessCodeBox
from receitas.ui.charts import rounded_points
from receitas.ui.theme import safe_grab
from receitas.ui.wizard.steps import BUILDERS

if TYPE_CHECKING:
    from receitas.ui.app import App

TITLES = [
    'Boas-vindas',
    'Seu nome e sua divulgação',
    'Código de acesso do YouTube',
    'Código de acesso da Groq',
    'Onde guardar e como trabalhar',
    'Como usar no dia a dia',
    'Tudo pronto!',
]

NEXT = 'next'  # in ``clicks``: an arrow between one button and the one that comes after it


class SetupWizard:
    """The welcome guide: name, the two access codes, the folder; nothing is saved until the end."""

    def __init__(self, app: App, first: bool = False, start: int = 0) -> None:
        self.app = app
        self.first = first
        self.index = max(0, min(start, len(TITLES) - 1))
        self.tested: dict[str, str] = {}
        self.closed = False
        px = app.px
        self.w = tk.Toplevel(app.root)
        present.prepare(app, self.w)  # out of sight until its first step is built
        app.intro_dialog = self.w
        app.setup_wizard = self
        w = self.w
        w.title('Boas-vindas ao Esquematizador')
        w.configure(bg=app.colors['bg'])
        w.transient(app.root)
        window_size.centre(
            w, app.root, min(px(800), w.winfo_screenwidth() - 50), min(px(680), w.winfo_screenheight() - 65)
        )
        w.minsize(min(px(460), w.winfo_screenwidth() - 20), min(px(380), w.winfo_screenheight() - 50))
        w.protocol('WM_DELETE_WINDOW', self.cancel)
        w.bind('<Escape>', lambda e: self.cancel())
        w.bind('<Destroy>', self.destroyed, add='+')
        self.author = tk.StringVar(w, value='' if first else app.settings['author'])
        self.output = tk.StringVar(w, value=app.settings['output'])
        self.auto = tk.BooleanVar(w, value=app.settings['auto_generate'])
        self.drive = tk.StringVar(w, value=app.settings['drive_mode'])
        self.detected_drive = detect_sync_folders()
        suggestion = str(suggested_folder(self.detected_drive[0])) if self.detected_drive else ''
        self.sync = tk.StringVar(w, value=app.settings['sync_path'] or suggestion)
        self.social = {
            k: tk.StringVar(w, value=app.settings[k]) for k in ('social_handle', 'social_url', 'social_text')
        }
        self.social_preview = tk.StringVar(w)
        for v in self.social.values():
            v.trace_add('write', lambda *_: self.refresh_social())
        self.refresh_social()
        self.keys = {k: tk.StringVar(w, value=app.keys.get(k) or '') for k in KEY_NAMES}
        self.boxes: dict[str, AccessCodeBox] = {}
        for k, v in self.keys.items():
            v.trace_add('write', partial(self._key_edited, k))
        outer = ttk.Frame(w, padding=app.space('xl'))
        outer.pack(fill='both', expand=True)
        header = ttk.Frame(outer)
        header.pack(fill='x')
        self.progress = tk.StringVar(w)
        ttk.Label(header, textvariable=self.progress, style='Small.TLabel').pack(side='left')
        self.bar = ttk.Progressbar(outer, maximum=len(TITLES))
        self.bar.pack(fill='x', pady=(px(8), px(14)))
        self.title = ttk.Label(outer, style='Title.TLabel')
        self.title.pack(anchor='w', pady=(0, px(10)))
        footer = ttk.Frame(outer)
        footer.pack(side='bottom', fill='x', pady=(px(16), 0))
        self.prev = ttk.Button(footer, text='Voltar', style='Ghost.TButton', command=lambda: self.move(-1))
        self.prev.pack(side='left')
        self.skip = ttk.Button(footer, text='Fazer isso depois', style='Ghost.TButton', command=self.cancel)
        self.skip.pack(side='left', padx=(px(6), 0))
        self.next = ttk.Button(
            footer, text='Continuar', style='Primary.TButton', command=lambda: self.move(1)
        )
        self.next.pack(side='right')
        self.canvas = tk.Canvas(outer, bg=app.colors['bg'], highlightthickness=0)
        sb = ttk.Scrollbar(outer, orient='vertical', command=self.canvas.yview)
        sb.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.canvas.configure(yscrollcommand=sb.set)
        self.content = ttk.Frame(self.canvas, padding=(2, 2, px(14), px(10)))
        self.item = self.canvas.create_window((0, 0), window=self.content, anchor='nw')
        self.content.bind(
            '<Configure>', lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all'))
        )
        # Each step is built once and kept (rebuilding every control on each step was slow on
        # Windows); ``self.body`` is the step being shown, where the building helpers add things.
        self.pages: dict[int, ttk.Frame] = {}
        self.body = self.content
        self.canvas.bind('<Configure>', self.resize)
        self.labels: list[ttk.Label] = []
        self.insets: dict[str, int] = {}  # how much narrower than the page some texts wrap
        present.stage(w)  # at its real size already, so the steps wrap to it the first time
        self.show()
        present.present(app, w)
        safe_grab(w)
        self.bind_wheel(self.canvas, recursive=False)

    # --- building blocks -----------------------------------------------------------
    def resize(self, e: tk.Event) -> None:
        self.canvas.itemconfigure(self.item, width=e.width)
        self.labels = [label for label in self.labels if label.winfo_exists()]
        for label in self.labels:
            label.configure(wraplength=max(200, e.width - 30 - self.insets.get(str(label), 0)))

    def wrap_inside(self, label: ttk.Label, inset: int) -> None:
        """Wrap ``label`` to the page width minus ``inset`` (it sits in a card or beside a badge)."""
        self.labels.append(label)
        self.insets[str(label)] = inset
        label.configure(wraplength=max(200, self.canvas.winfo_width() - 30 - inset))  # right away, too

    def text(self, s: str, style: str = 'TLabel', pady: tuple[int, int] = (2, 8)) -> ttk.Label:
        label = ttk.Label(
            self.body,
            text=s,
            style=style,
            wraplength=max(280, self.canvas.winfo_width() - 30),
            justify='left',
        )
        label.pack(anchor='w', fill='x', pady=pady)
        self.labels.append(label)
        return label

    def step(self, number: int, s: str) -> None:
        row = ttk.Frame(self.body)
        row.pack(fill='x', pady=(self.app.px(6), self.app.px(4)))
        badge = ttk.Label(row, text=str(number), style='Badge.working.TLabel', width=2, anchor='center')
        badge.pack(side='left', anchor='n', padx=(0, self.app.px(10)))
        label = ttk.Label(row, text=s, wraplength=max(240, self.canvas.winfo_width() - 80), justify='left')
        label.pack(side='left', fill='x')
        self.wrap_inside(label, self.app.px(48))

    def link(self, label: str, key: str) -> None:
        ttk.Button(
            self.body, text=label, style='Out.Link.TButton', command=lambda: self.browser(LINKS[key])
        ).pack(anchor='w', pady=(0, self.app.px(4)), padx=(self.app.px(30), 0))

    def browser(self, url: str) -> None:
        self.app.open_link(url)

    def field(self, label: str, var: tk.StringVar, folder: bool = False) -> None:
        self.text(label, 'Section.TLabel', pady=(self.app.px(10), self.app.px(4)))
        row = ttk.Frame(self.body)
        row.pack(fill='x', pady=(0, self.app.px(6)))
        ttk.Entry(row, textvariable=var).pack(side='left', fill='x', expand=True)
        if folder:
            ttk.Button(row, text='Escolher…', command=lambda: self.choose(var)).pack(
                side='right', padx=(self.app.px(8), 0)
            )

    def choose(self, var: tk.StringVar) -> None:
        p = filedialog.askdirectory(
            parent=self.w, initialdir=var.get() if Path(var.get()).is_dir() else str(Path.home())
        )
        if p:
            var.set(p)

    def diagram(self, steps: list[str]) -> None:
        # A simple drawn illustration of the steps (not a picture of a website that may change).
        app = self.app
        c = app.colors
        line = app.bodyfont.metrics('linespace')
        height = max(app.px(76), line * 4 + 14)
        cv = tk.Canvas(self.body, height=height, highlightthickness=0, bg=c['bg'], takefocus=0)
        cv.pack(fill='x', pady=(0, app.px(10)))

        px = app.px

        def draw(e: tk.Event) -> None:
            cv.delete('all')
            n = len(steps)
            cell = (e.width - 12) / n
            for i, label in enumerate(steps):
                x = 6 + i * cell
                # A rounded card like the others on this page (Card.TFrame), its number in a badge.
                cv.create_polygon(
                    *rounded_points(x + 2, 5, x + cell - 12, height - 7, px(14)),
                    smooth=True, fill=c['surface'], outline=c['border'],
                )  # fmt: skip
                bx, by, half = x + cell / 2 - 5, line / 2 + 12, max(line * 0.62, px(11))
                cv.create_polygon(
                    *rounded_points(bx - half, by - half, bx + half, by + half, px(7)),
                    smooth=True, fill=c['pale'], outline='',
                )  # fmt: skip
                cv.create_text(bx, by, text=str(i + 1), fill=c['accent'], font=app.smallboldfont)
                cv.create_text(
                    x + cell / 2 - 5,
                    (height + line) / 2,
                    text=label,
                    fill=c['ink'],
                    font=app.bodyfont,
                    width=max(45, cell - 22),
                )
                if i < n - 1:
                    cv.create_image(
                        x + cell - 5, height / 2 - 1, image=app.icon('chevron_right', 16, c['accent'])
                    )

        cv.bind('<Configure>', draw)

    def refresh_social(self) -> None:
        handle = self.social['social_handle'].get().strip()
        self.social_preview.set(
            self.social['social_text'].get().replace('$SocialHandle$', handle).replace('{perfil}', handle)
            if handle
            else '(sem divulgação nos documentos)'
        )

    def brand_settings(self) -> dict[str, str]:
        values = {k: v.get().strip() for k, v in self.social.items()}
        try:
            validate_options(values)
        except ValueError as exc:
            raise SetupError(str(exc)) from None
        return values

    def _key_edited(self, k: str, *_: object) -> None:
        self.tested.pop(k, None)

    # --- access code pages -------------------------------------------------------------
    def pills(self, labels: list[str]) -> None:
        """Small green reassurances in a row ("100% gratuito", with a check mark)."""
        row = ttk.Frame(self.body)
        row.pack(anchor='w', pady=(self.app.px(2), self.app.px(10)))
        for label in labels:
            ttk.Label(
                row,
                text=label,
                image=self.app.icon('check', 14, self.app.colors['ready_ink']),
                compound='left',
                style='Free.TLabel',
            ).pack(side='left', padx=(0, self.app.px(6)))

    def clicks(self, parts: list[str], lead: str = 'Clique em:') -> None:
        """The buttons to click on the other website, drawn like small buttons, word for word.

        ``parts`` are button names (``on_site``) with NEXT between steps and 'ou' between choices."""
        px = self.app.px
        row = ttk.Frame(self.body)
        row.pack(anchor='w', fill='x', pady=(0, px(4)), padx=(px(34), 0))
        ttk.Label(row, text=lead, style='Small.TLabel').pack(side='left', padx=(0, px(6)))
        for part in parts:
            if part == NEXT:
                arrow = self.app.icon('chevron_right', 16, self.app.colors['muted'])
                ttk.Label(row, image=arrow).pack(side='left', padx=px(4))
            elif part == 'ou':
                ttk.Label(row, text=part, style='Small.TLabel').pack(side='left', padx=px(4))
            else:
                ttk.Label(row, text=on_site(part), style='SiteButton.TLabel').pack(side='left')

    def site_button(self, key: str) -> None:
        """The big "Abrir site para pegar o código" button (the exact page, in the browser)."""
        ttk.Button(
            self.body,
            text='Abrir site para pegar o código',
            style='Out.Primary.TButton',
            command=lambda: self.browser(LINKS[key]),
        ).pack(anchor='w', pady=(self.app.px(2), self.app.px(10)))

    def key_page(self, k: str) -> None:
        google = k == KEY_NAMES[0]
        free = ['100% gratuito', 'Sem cartão de crédito', 'Fica só neste computador']
        if google:
            self.text(
                'É um passe gratuito e pessoal que deixa o programa ler o título e a descrição dos vídeos '
                'do YouTube. Não é a sua senha do Google e não dá acesso à sua conta.'
            )
            self.pills(free)
            self.text('Leva uns 5 minutos, só desta vez. Siga os passos com calma:', 'Sub.TLabel')
            self.site_button('project')
            self.step(
                1, 'Entre com a sua conta Google (a do Gmail serve) e crie um projeto chamado "Receitas".'
            )
            self.clicks(['Criar', 'ou', 'Create'])
            self.step(2, 'No mesmo projeto, ligue o YouTube na página que abre aqui embaixo.')
            self.link('Abrir a página para ligar o YouTube', 'youtube')
            self.clicks(['Ativar', 'ou', 'Enable'])
            self.step(3, 'Crie o seu código e copie (o botão de copiar fica ao lado dele).')
            self.link('Abrir a página de criar o código', 'credentials')
            self.clicks(['Criar credenciais', NEXT, 'Chave de API'])
            self.clicks(['Create credentials', NEXT, 'API key'], lead='Em inglês:')
            self.text(
                'Se o Google oferecer um teste gratuito com cartão de crédito, pode fechar: o código do '
                'YouTube funciona sem isso.',
                'Small.TLabel',
                pady=(self.app.px(2), self.app.px(6)),
            )
        else:
            self.text(
                'É um passe gratuito e pessoal para a inteligência artificial que lê a descrição dos vídeos '
                'e separa os ingredientes. Você não precisa assinar nenhum serviço.'
            )
            self.pills(free)
            self.text('Leva uns 2 minutos. Siga os passos com calma:', 'Sub.TLabel')
            self.site_button('groq')
            self.step(1, 'Entre na Groq com a sua conta Google (ou crie uma conta, é rapidinho).')
            self.step(2, 'Na página de códigos, crie um código novo e dê o nome "Receitas".')
            self.clicks(['Create API Key'])
            self.step(
                3,
                'Copie o código na hora, pelo botão de copiar ao lado dele: depois ele não aparece de novo.',
            )
        self.step(4, 'Volte aqui e clique em "Colar". O código é conferido sozinho.')
        box = AccessCodeBox(
            self.app,
            self.body,
            k,
            self.keys[k],
            on_result=self.code_checked,
            wrap=self.canvas.winfo_width() - 90,
        )
        box.frame.pack(fill='x', pady=(self.app.px(8), self.app.px(6)))
        if self.keys[k].get().strip() and self.tested.get(k) == self.keys[k].get().strip():
            box.say(OK, 'ok')  # back on this page: it was already checked
        self.boxes[k] = box
        self.link(
            'Ver as instruções do próprio Google' if google else 'Ver as instruções da própria Groq',
            'google_help' if google else 'groq_help',
        )
        self.text(
            'Guarde o código com carinho: ele funciona como uma senha do programa e fica só neste computador.'
            + ('' if google else '\n\n' + AI_NOTICE),
            'Small.TLabel',
        )

    @property
    def pending(self) -> bool:
        """A code is being checked right now."""
        return any(box.checking for box in self.boxes.values())

    def test(self, k: str) -> None:
        """Check this code now (the box checks by itself after "Colar", too)."""
        if k in self.boxes:
            self.boxes[k].check()

    def code_checked(self, k: str, code: str, ok: bool) -> None:
        """A check came back (on Tk's thread): remember which codes work."""
        if self.closed:
            return
        if ok:
            self.tested[k] = code
        else:
            self.tested.pop(k, None)

    # --- pages ----------------------------------------------------------------------
    def show(self) -> None:
        i = self.index
        last = len(TITLES) - 1
        for shown in self.pages.values():
            shown.pack_forget()
        if i == last and i in self.pages:  # the summary always shows the latest choices
            self.pages.pop(i).destroy()
        page = self.pages.get(i)
        built = page is not None
        if page is None:
            page = self.pages[i] = ttk.Frame(self.content)
        self.body = page
        page.pack(fill='both', expand=True)
        self.title.configure(text=TITLES[i])
        self.progress.set(f'Passo {i + 1} de {len(TITLES)}')
        self.bar['value'] = i + 1
        self.prev.configure(state='normal' if i else 'disabled')
        self.next.configure(text='Salvar e começar' if i == len(TITLES) - 1 else 'Continuar')
        if built:
            self.canvas.yview_moveto(0)
            return
        BUILDERS[i](self)  # each step is in its own module under steps/
        self.canvas.yview_moveto(0)
        self.bind_wheel(self.body)

    def bind_wheel(self, widget: tk.Misc, recursive: bool = True) -> None:
        scrolling.register(self.canvas, self.app.px(24))  # the app-wide wheel scrolls this page
        if isinstance(widget, (ttk.Entry, ttk.Button, ttk.Checkbutton, ttk.Radiobutton)):
            widget.bind('<FocusIn>', lambda e: self.reveal(e.widget))
        if recursive:
            for child in widget.winfo_children():
                self.bind_wheel(child)

    def reveal(self, widget: tk.Misc) -> None:
        self.canvas.update_idletasks()
        total = max(1, self.content.winfo_height())
        top = widget.winfo_rooty() - self.content.winfo_rooty()
        bottom = top + widget.winfo_height()
        start, end = self.canvas.yview()
        if top < start * total:
            self.canvas.yview_moveto(max(0, (top - 8) / total))
        elif bottom > end * total:
            self.canvas.yview_moveto(max(0, (bottom - self.canvas.winfo_height() + 8) / total))

    def warn(self, title: str, message: str) -> None:
        feedback.choose(self.app, title, message, [('Entendi', True, 'primary')], icon='alert')

    def move(self, d: int) -> None:
        if self.index == len(TITLES) - 1 and d > 0:
            self.finish()
            return
        if self.index == 1 and d > 0:
            try:
                required_name(self.author.get())
                self.brand_settings()
            except SetupError as e:
                self.warn('Falta o seu nome' if str(e) == NAME_REQUIRED else 'Confira os dados', str(e))
                return
        self.index = max(0, self.index + d)
        self.show()

    def finish(self, then_templates: bool = False) -> None:
        if self.pending:
            self.warn('Só um instantinho', 'Espere a conferência do código terminar.')
            return
        try:
            name = required_name(self.author.get())
            brand = self.brand_settings()
            keys = {k: normalized_key(v.get()) for k, v in self.keys.items()}
            output = self.output.get().strip()
            sync = self.sync.get().strip()
            if not output:
                raise SetupError('Escolha uma pasta para os documentos.')
            if self.drive.get() == 'sync' and sync and not Path(sync).is_dir() and Path(sync).parent.is_dir():
                Path(sync).mkdir(exist_ok=True)  # the "Receitas" folder inside Meu Drive
            if self.drive.get() == 'sync' and (not sync or not Path(sync).is_dir()):
                raise SetupError('Escolha a pasta do Google Drive, ou marque "Guardar só no computador".')
            Path(output).expanduser().mkdir(parents=True, exist_ok=True)
        except (SetupError, OSError) as e:
            self.warn(
                'Confira os ajustes',
                str(e)
                if isinstance(e, SetupError)
                else 'Não consegui criar essa pasta. Escolha outra, por favor.',
            )
            return
        if any(not keys[k] or self.tested.get(k) != keys[k] for k in KEY_NAMES):
            if not feedback.ask(
                self.app,
                'Algum código ainda não foi conferido',
                'Sem os dois códigos de acesso funcionando, a busca dos ingredientes não vai dar certo. '
                'Você pode salvar agora e terminar depois. Salvar assim mesmo?',
                confirm='Salvar assim mesmo',
                cancel='Voltar',
            ):
                return
        settings = dict(
            self.app.settings,
            **brand,
            author=name,
            output=str(Path(output).expanduser()),
            auto_generate=self.auto.get(),
            drive_mode=self.drive.get(),
            sync_path=sync,
        )
        try:
            save_configuration(self.app, settings, keys)
        except (OSError, SetupError) as exc:
            diagnostic(self.app.home, exc, 'configuração inicial')
            if isinstance(exc, SetupError):
                self.warn('Confira os ajustes', str(exc))
            else:
                feedback.show_error(self.app, 'disk')
            return
        self.app.update_mode()
        self.app.status.set('Tudo pronto! Cole o e-mail para começar ♡')
        try:
            atomic_json(self.app.home / 'onboarding.json', {'offered': True, 'completed': True})
        except OSError:
            pass
        self.w.destroy()
        self.app.toast('Tudo pronto! ♡')
        if then_templates:
            # The editor opens on top of the main window, with the step-by-step tour.
            self.app.root.after(300, lambda: self.app.template_editor(tutorial=True))

    def cancel(self) -> None:
        if feedback.ask(
            self.app,
            'Fazer isso depois?',
            'O que você preencheu agora não será salvo. Dá para voltar a este guia quando quiser, em Como usar.',
            confirm='Sair do guia',
            cancel='Continuar no guia',
        ):
            self.w.destroy()

    def destroyed(self, e: tk.Event) -> None:
        if e.widget is not self.w:
            return
        self.closed = True
