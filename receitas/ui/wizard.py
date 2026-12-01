"""The welcome guide: a calm, scrollable, step-by-step setup. No network on Tk's thread."""

import os
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, ttk

from receitas.config.store import KEY_NAMES
from receitas.config.validation import (
    NAME_REQUIRED,
    SetupError,
    normalized_key,
    required_name,
    save_configuration,
)
from receitas.documents.formatting import validate_options
from receitas.domain.models import SECOND_FALLBACK
from receitas.services.drive import detect_sync_folders, suggested_folder
from receitas.services.keys import LINKS, probe_key
from receitas.storage.files import atomic_json
from receitas.storage.recovery import diagnostic
from receitas.texts import AI_NOTICE
from receitas.ui import feedback, scrolling
from receitas.ui.background import run_in_background
from receitas.ui.motion import fade_in
from receitas.ui.theme import safe_grab

TITLES = [
    'Boas-vindas',
    'Seu nome e sua divulgação',
    'Chave do YouTube',
    'Chave da Groq',
    'Onde guardar e como trabalhar',
    'Como usar no dia a dia',
    'Tudo pronto!',
]


def on_site(label):
    """Text exactly as it appears on another website, kept word for word so it can be found there."""
    return label


class SetupWizard:
    """The welcome guide: name, the two keys, the folder; nothing is saved until the end."""

    def __init__(self, app, first=False, start=0):
        self.app = app
        self.first = first
        self.index = max(0, min(start, len(TITLES) - 1))
        self.tested = {}
        self.pending = False
        self.closed = False
        px = app.px
        self.w = tk.Toplevel(app.root)
        fade_in(app, self.w)
        app.intro_dialog = self.w
        app.setup_wizard = self
        w = self.w
        w.title('Boas-vindas ao Esquematizador')
        w.configure(bg=app.colors['bg'])
        w.transient(app.root)
        w.geometry(f'{min(px(800), w.winfo_screenwidth() - 50)}x{min(px(680), w.winfo_screenheight() - 65)}')
        w.minsize(min(px(460), w.winfo_screenwidth() - 20), min(px(380), w.winfo_screenheight() - 50))
        safe_grab(w)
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
        self.messages = {
            k: tk.StringVar(
                w,
                value='Chave colada. Clique em Testar para conferir.'
                if self.keys[k].get()
                else 'Ainda sem chave.',
            )
            for k in KEY_NAMES
        }
        for k, v in self.keys.items():
            v.trace_add('write', lambda *_, k=k: self.changed(k))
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
        self.pages = {}
        self.key_buttons = {}
        self.body = self.content
        self.canvas.bind('<Configure>', self.resize)
        self.labels = []
        self.show()
        self.bind_wheel(self.canvas, recursive=False)

    # --- building blocks -----------------------------------------------------------
    def resize(self, e):
        self.canvas.itemconfigure(self.item, width=e.width)
        self.labels = [label for label in self.labels if label.winfo_exists()]
        for label in self.labels:
            label.configure(wraplength=max(200, e.width - 30))

    def text(self, s, style='TLabel', pady=(2, 8)):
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

    def step(self, number, s):
        row = ttk.Frame(self.body)
        row.pack(fill='x', pady=(self.app.px(6), self.app.px(4)))
        badge = ttk.Label(row, text=str(number), style='Badge.working.TLabel', width=2, anchor='center')
        badge.pack(side='left', anchor='n', padx=(0, self.app.px(10)))
        label = ttk.Label(row, text=s, wraplength=max(240, self.canvas.winfo_width() - 80), justify='left')
        label.pack(side='left', fill='x')
        self.labels.append(label)

    def link(self, label, key):
        ttk.Button(
            self.body, text=label + '  ↗', style='Link.TButton', command=lambda: self.browser(LINKS[key])
        ).pack(anchor='w', pady=(0, self.app.px(4)), padx=(self.app.px(30), 0))

    def browser(self, url):
        self.app.open_link(url)

    def field(self, label, var, folder=False):
        self.text(label, 'Section.TLabel', pady=(self.app.px(10), self.app.px(4)))
        row = ttk.Frame(self.body)
        row.pack(fill='x', pady=(0, self.app.px(6)))
        ttk.Entry(row, textvariable=var).pack(side='left', fill='x', expand=True)
        if folder:
            ttk.Button(row, text='Escolher…', command=lambda: self.choose(var)).pack(
                side='right', padx=(self.app.px(8), 0)
            )

    def choose(self, var):
        p = filedialog.askdirectory(
            parent=self.w, initialdir=var.get() if Path(var.get()).is_dir() else str(Path.home())
        )
        if p:
            var.set(p)

    def diagram(self, steps):
        # A simple drawn illustration of the steps (not a picture of a website that may change).
        app = self.app
        c = app.colors
        line = app.bodyfont.metrics('linespace')
        height = max(app.px(76), line * 4 + 14)
        cv = tk.Canvas(self.body, height=height, highlightthickness=0, bg=c['bg'], takefocus=0)
        cv.pack(fill='x', pady=(0, app.px(10)))

        def draw(e):
            cv.delete('all')
            n = len(steps)
            cell = (e.width - 12) / n
            for i, label in enumerate(steps):
                x = 6 + i * cell
                cv.create_rectangle(
                    x + 2, 5, x + cell - 12, height - 7, fill=c['surface'], outline=c['border']
                )
                cv.create_text(
                    x + cell / 2 - 5, line / 2 + 10, text=str(i + 1), fill=c['accent'], font=app.headingfont
                )
                cv.create_text(
                    x + cell / 2 - 5,
                    (height + line) / 2,
                    text=label,
                    fill=c['ink'],
                    font=app.bodyfont,
                    width=max(45, cell - 22),
                )
                if i < n - 1:
                    cv.create_text(x + cell - 5, height / 2, text='›', fill=c['accent'], font=app.headingfont)

        cv.bind('<Configure>', draw)

    def refresh_social(self):
        handle = self.social['social_handle'].get().strip()
        self.social_preview.set(
            self.social['social_text'].get().replace('$SocialHandle$', handle).replace('{perfil}', handle)
            if handle
            else '(sem divulgação nos documentos)'
        )

    def brand_settings(self):
        values = {k: v.get().strip() for k, v in self.social.items()}
        try:
            validate_options(values)
        except ValueError as exc:
            raise SetupError(str(exc)) from None
        return values

    def changed(self, k):
        self.tested.pop(k, None)
        self.messages[k].set(
            'Chave mudou. Clique em Testar para conferir.'
            if self.keys[k].get().strip()
            else 'Ainda sem chave.'
        )

    # --- key pages ---------------------------------------------------------------
    def key_page(self, k):
        google = k == KEY_NAMES[0]
        if google:
            self.text(
                'A chave do YouTube deixa o programa ler o título e a descrição dos vídeos. '
                'Ela não é a sua senha do Google e não dá acesso à sua conta.'
            )
            self.diagram(['Criar projeto', 'Ligar o YouTube', 'Criar a chave', 'Colar aqui'])
            self.step(1, 'Entre com sua conta Google e crie um projeto com o nome "Receitas".')
            self.link('Abrir a página de criar projeto', 'project')
            self.step(
                2,
                f'No mesmo projeto, procure "{on_site("YouTube Data API v3")}" e clique em "{on_site("Ativar")}".',
            )
            self.link('Abrir a página para ativar o YouTube', 'youtube')
            self.step(
                3,
                f'Vá em "{on_site("Credenciais")}" → "{on_site("Criar credenciais")}" → "{on_site("Chave de API")}". '
                'Copie a chave que aparecer.',
            )
            self.link('Abrir a página de credenciais', 'credentials')
            self.link('Ver as instruções do próprio Google', 'google_help')
        else:
            self.text(
                'A Groq é o serviço de inteligência artificial que lê a descrição e separa os ingredientes. '
                'Tem plano gratuito, e você não precisa de assinatura de nenhum outro serviço.\n\n'
                + AI_NOTICE
            )
            self.diagram(['Entrar', 'Criar a chave', 'Copiar', 'Colar aqui'])
            self.step(1, 'Entre na Groq (ou crie sua conta, é rapidinho).')
            self.step(
                2,
                f'Na página "{on_site("API Keys")}", clique em "{on_site("Create API Key")}" e dê o nome "Receitas".',
            )
            self.step(3, 'Copie a chave na hora: depois ela não aparece de novo.')
            self.link('Abrir a página de chaves da Groq', 'groq')
            self.link('Ver as instruções da própria Groq', 'groq_help')
        self.step(4, 'Cole a chave aqui embaixo (Ctrl+V) e clique em Testar.')
        row = ttk.Frame(self.body)
        row.pack(fill='x', pady=(self.app.px(6), self.app.px(4)))
        entry = ttk.Entry(row, textvariable=self.keys[k], show='•')
        entry.pack(side='left', fill='x', expand=True)
        self.testbtn = ttk.Button(row, text='Testar', style='Primary.TButton', command=lambda: self.test(k))
        self.testbtn.pack(side='right', padx=(self.app.px(8), 0))
        show = tk.BooleanVar(self.w)
        ttk.Checkbutton(
            row,
            text='Mostrar',
            variable=show,
            style='Switch.TCheckbutton',
            command=lambda: entry.configure(show='' if show.get() else '•'),
        ).pack(side='right', padx=(self.app.px(8), 0))
        if os.environ.get(k):
            entry.configure(state='readonly')
            self.text('Esta chave foi definida por quem instalou o programa.', 'Small.TLabel')
        label = ttk.Label(
            self.body,
            textvariable=self.messages[k],
            wraplength=max(280, self.canvas.winfo_width() - 30),
            style='Section.TLabel',
        )
        label.pack(anchor='w', fill='x', pady=self.app.px(6))
        self.labels.append(label)
        self.text(
            'Guarde a chave com carinho: ela funciona como uma senha do programa. Ela fica só neste computador. '
            'Os serviços têm limites de uso; confira as condições antes de ativar qualquer cobrança.',
            'Small.TLabel',
        )

    def test(self, k):
        if self.pending:
            return
        try:
            key = normalized_key(self.keys[k].get())
        except SetupError as e:
            self.messages[k].set(str(e))
            return
        if not key:
            self.messages[k].set('Cole a chave antes de testar.')
            return
        models = [self.app.settings['model']]
        if self.app.settings['cleanup_pass'] and self.app.settings['cleanup_model'] not in SECOND_FALLBACK:
            # A model with an automatic fallback never stops the work, so it isn't required here.
            models.append(self.app.settings['cleanup_model'])
        self.pending = True
        self.testbtn.configure(state='disabled')
        self.messages[k].set('Testando… um instantinho.')

        def done(result, error):
            if error is not None:
                result = (False, 'Não deu para testar agora. Tente de novo em instantes.')
            self.tested_answer(k, key, result)

        run_in_background(self.app, lambda: probe_key(k, key, models), done, poll_ms=100)

    def tested_answer(self, k, key, result):
        """The key test came back (on the Tk thread)."""
        if self.closed:
            return
        ok, msg = result
        self.pending = False
        if key == self.keys[k].get().strip():
            self.messages[k].set(msg)
            if ok:
                self.tested[k] = key
            else:
                self.tested.pop(k, None)
        if self.index in (2, 3):
            self.testbtn.configure(state='normal')

    # --- pages ----------------------------------------------------------------------
    def show(self):
        i = self.index
        last = len(TITLES) - 1
        for page in self.pages.values():
            page.pack_forget()
        if i == last and i in self.pages:  # the summary always shows the latest choices
            self.pages.pop(i).destroy()
        page = self.pages.get(i)
        built = page is not None
        if page is None:
            page = self.pages[i] = ttk.Frame(self.content)
        self.body = page
        page.pack(fill='both', expand=True)
        px = self.app.px
        self.title.configure(text=TITLES[i])
        self.progress.set(f'Passo {i + 1} de {len(TITLES)}')
        self.bar['value'] = i + 1
        self.prev.configure(state='normal' if i else 'disabled')
        self.next.configure(text='Salvar e começar' if i == len(TITLES) - 1 else 'Continuar')
        if built:
            if i in self.key_buttons:
                self.testbtn = self.key_buttons[i]
                self.testbtn.configure(state='disabled' if self.pending else 'normal')
            self.canvas.yview_moveto(0)
            return
        if i == 0:
            self.text('Que bom ter você aqui ♡', 'Section.TLabel')
            self.text(
                'Vamos deixar tudo pronto juntos, em poucos minutos. Você vai precisar de uma conta Google '
                '(a do Gmail serve), de uma conta na Groq e de uma pasta para guardar os documentos.'
            )
            self.diagram(['Seu nome', 'As duas chaves', 'Sua pasta'])
            self.text(
                'Pode voltar a qualquer passo. Nada é salvo antes do final, e nenhuma receita sua é apagada. '
                'Se quiser rever este guia depois, ele fica em Como usar.',
                'Sub.TLabel',
            )
        elif i == 1:
            if not self.first and self.app.migrated:
                self.text(
                    'Esta versão não traz mais nomes nem perfis prontos. Confira abaixo como eles devem aparecer '
                    'nos seus documentos.',
                    'Section.TLabel',
                )
            self.text(
                'Como você se chama? O seu nome aparece no final de cada receita, como quem a escreveu, '
                'e o primeiro nome aparece na saudação da tela inicial. (Não é o nome do canal do YouTube.)'
            )
            self.field('Seu nome', self.author)
            self.text('Ex.: Ana Souza', 'Small.TLabel', pady=(0, px(8)))
            preview = self.app.card(self.body, 'Card.TFrame')
            preview.pack(fill='x', pady=(px(4), px(8)))
            credit = tk.StringVar(self.w)
            self.author.trace_add(
                'write',
                lambda *_: credit.set(
                    f'Receita escrita por {self.author.get().strip()} em {date.today():%d/%m/%Y}.'
                    if self.author.get().strip()
                    else 'Escreva o seu nome acima: ele vai no final de cada receita.'
                ),
            )
            self.author.set(self.author.get())
            ttk.Label(preview, textvariable=credit, style='CardSub.TLabel').pack(anchor='w')
            self.text('Divulgação nas redes sociais (opcional)', 'Section.TLabel', pady=(px(14), px(2)))
            self.text(
                'Quer convidar quem lê a seguir seu perfil? Preencha abaixo. '
                'Se deixar o perfil em branco, a frase não aparece.',
                'Sub.TLabel',
            )
            self.field('Perfil (ex.: @seu_perfil)', self.social['social_handle'])
            self.field('Endereço do perfil (opcional, começa com https://)', self.social['social_url'])
            self.field('Frase de divulgação ({perfil} vira o seu perfil)', self.social['social_text'])
            sample = self.app.card(self.body, 'Card.TFrame')
            sample.pack(fill='x', pady=(px(6), 0))
            ttk.Label(sample, textvariable=self.social_preview, style='CardSub.TLabel').pack(anchor='w')
        elif i in (2, 3):
            self.key_page(KEY_NAMES[i - 2])
            self.key_buttons[i] = self.testbtn
            self.testbtn.configure(state='disabled' if self.pending else 'normal')
        elif i == 4:
            self.field('Pasta para os documentos', self.output, True)
            self.text('Dentro dela, o programa cria uma pasta para cada dia. Nada é apagado.', 'Sub.TLabel')
            self.text(
                'Dica: o jeito que as receitas ficam no Word (letras, cores, ordem das partes) pode ser mudado '
                'quando quiser, em Configurações → Documentos → Abrir modelos.',
                'Small.TLabel',
            )
            ttk.Checkbutton(
                self.body,
                text='  Criar os documentos sozinho, sem esperar minha conferência',
                variable=self.auto,
                style='Switch.TCheckbutton',
            ).pack(anchor='w', pady=(px(12), px(2)))
            self.text(
                'Desligado (recomendado): você confere cada receita e depois cria os documentos. '
                'Ligado: os documentos saem direto, e os que tiverem dúvida recebem o aviso CONFERIR LISTA.',
                'Small.TLabel',
            )
            self.text('Google Drive (opcional)', 'Section.TLabel', pady=(px(14), px(2)))
            ttk.Radiobutton(
                self.body, text='Guardar só no computador', variable=self.drive, value='off'
            ).pack(anchor='w')
            ttk.Radiobutton(
                self.body,
                text='Copiar também para a pasta do Google Drive',
                variable=self.drive,
                value='sync',
            ).pack(anchor='w')
            if self.app.settings['drive_mode'] == 'api':
                ttk.Radiobutton(
                    self.body,
                    text='Manter o envio direto que já está configurado',
                    variable=self.drive,
                    value='api',
                ).pack(anchor='w')
            self.field('Pasta do Google Drive (se escolheu copiar)', self.sync, True)
            if self.detected_drive:
                self.text(
                    f'Encontrei o seu Google Drive em {self.detected_drive[0]}. '
                    'Os documentos vão para a pasta "Receitas" dentro dele.',
                    'Small.TLabel',
                )
            else:
                self.link('Como instalar o Google Drive no computador', 'drive')
        elif i == 5:
            self.diagram(['Colar o e-mail', 'Buscar receitas', 'Conferir', 'Criar documentos'])
            self.step(1, 'Copie o e-mail com os links e clique em "Colar do e-mail".')
            self.step(2, 'Clique no botão grande, "Buscar receitas". As receitas vão aparecendo na lista.')
            self.step(3, 'Clique numa receita para conferir os ingredientes ao lado da descrição do vídeo.')
            self.step(4, 'Clique em "Conferi e aprovo" e, no final, em "Criar documentos".')
            self.text('O guia Como usar fica sempre no alto da janela.', 'Sub.TLabel')
        else:
            self.text('Confira se está tudo certo:', 'Section.TLabel')
            summary = self.app.card(self.body, 'Card.TFrame')
            summary.pack(fill='x', pady=(px(4), px(10)))
            tested = {
                k: self.tested.get(k) == self.keys[k].get().strip() and bool(self.keys[k].get().strip())
                for k in KEY_NAMES
            }
            for label, value in (
                ('Seu nome', self.author.get().strip() or 'falta escrever'),
                ('Perfil', self.social['social_handle'].get().strip() or 'sem divulgação'),
                ('Pasta', self.output.get()),
                ('Chave do YouTube', 'testada ✓' if tested[KEY_NAMES[0]] else 'ainda não testada'),
                ('Chave da Groq', 'testada ✓' if tested[KEY_NAMES[1]] else 'ainda não testada'),
            ):
                row = ttk.Frame(summary, style='Surface.TFrame')
                row.pack(fill='x', pady=px(2))
                ttk.Label(row, text=label, style='CardSmall.TLabel', width=18).pack(side='left')
                ttk.Label(row, text=value, style='Card.TLabel').pack(side='left')
            self.text(
                'Ainda não tem as chaves? Tudo bem: salve assim mesmo e termine depois, pelo guia em Como usar.',
                'Sub.TLabel',
            )
            looks = self.app.card(self.body, 'Card.TFrame')
            looks.pack(fill='x', pady=(px(10), 0))
            ttk.Label(looks, text='Quer deixar os documentos com a sua cara?', style='CardTitle.TLabel').pack(
                anchor='w'
            )
            tip = ttk.Label(
                looks,
                text='Você pode escolher as letras, as cores e a ordem das partes das receitas no Word, quando quiser. '
                'Um passo a passo mostra como, com calma.',
                style='CardSub.TLabel',
                justify='left',
            )
            tip.pack(anchor='w', fill='x', pady=(px(4), px(8)))
            self.labels.append(tip)
            self.templates_button = ttk.Button(
                looks,
                text='Salvar e abrir os modelos',
                style='Card.TButton',
                command=lambda: self.finish(then_templates=True),
            )
            self.templates_button.pack(anchor='w')
        self.canvas.yview_moveto(0)
        self.bind_wheel(self.body)

    def bind_wheel(self, widget, recursive=True):
        scrolling.register(self.canvas, self.app.px(24))  # the app-wide wheel scrolls this page
        if isinstance(widget, (ttk.Entry, ttk.Button, ttk.Checkbutton, ttk.Radiobutton)):
            widget.bind('<FocusIn>', lambda e: self.reveal(e.widget))
        if recursive:
            for child in widget.winfo_children():
                self.bind_wheel(child)

    def reveal(self, widget):
        self.canvas.update_idletasks()
        total = max(1, self.content.winfo_height())
        top = widget.winfo_rooty() - self.content.winfo_rooty()
        bottom = top + widget.winfo_height()
        start, end = self.canvas.yview()
        if top < start * total:
            self.canvas.yview_moveto(max(0, (top - 8) / total))
        elif bottom > end * total:
            self.canvas.yview_moveto(max(0, (bottom - self.canvas.winfo_height() + 8) / total))

    def warn(self, title, message):
        feedback.choose(self.app, title, message, [('Entendi', True, 'primary')], icon='alert')

    def move(self, d):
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

    def finish(self, then_templates=False):
        if self.pending:
            self.warn('Só um instantinho', 'Espere o teste da chave terminar.')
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
                'Alguma chave ainda não foi testada',
                'Sem as duas chaves funcionando, a busca dos ingredientes não vai dar certo. '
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

    def cancel(self):
        if feedback.ask(
            self.app,
            'Fazer isso depois?',
            'O que você preencheu agora não será salvo. Dá para voltar a este guia quando quiser, em Como usar.',
            confirm='Sair do guia',
            cancel='Continuar no guia',
        ):
            self.w.destroy()

    def destroyed(self, e):
        if e.widget is not self.w:
            return
        self.closed = True
