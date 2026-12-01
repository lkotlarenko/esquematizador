"""The Settings window: everyday choices first, technical ones last."""

import os
import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, ttk
from tkinter import font as tkfont
from types import SimpleNamespace

from receitas import __version__
from receitas.config.validation import SetupError, save_configuration
from receitas.domain.models import EFFORTS, MODELS
from receitas.domain.prompts import AUDIT_PROMPT, PROMPT
from receitas.services.components import Components
from receitas.services.drive import (
    connect_drive,
    describe_folder,
    detect_sync_folders,
    suggested_folder,
    test_api,
    test_sync,
)
from receitas.services.http import ServiceError
from receitas.storage.recovery import diagnostic
from receitas.texts import AI_NOTICE, AI_TITLE, CREDIT
from receitas.ui import feedback, scrolling
from receitas.ui.theme import safe_grab
from receitas.update import REPOSITORY, installer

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
        self.current = index
        for i, (button, page) in enumerate(zip(self.buttons, self.pages, strict=True)):
            button.configure(style='NavActive.TButton' if i == index else 'Nav.TButton')
            if i == index:
                page.pack(fill='both', expand=True)
            else:
                page.pack_forget()
        return index

    def tab(self, index, _option='text'):
        """ttk.Notebook-style access to a tab's label (only the text is kept)."""
        return self.labels[index]


class SettingsMixin:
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
        w.title('Configurações')
        w.configure(bg=c['bg'])
        w.geometry(
            f'{min(px(860), self.root.winfo_screenwidth() - 60)}x{min(px(720), self.root.winfo_screenheight() - 80)}'
        )
        w.transient(self.root)
        safe_grab(w)
        outer = ttk.Frame(w, padding=px(20))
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


def form_helpers(app, w, wrap, vals):
    """The small builders every tab uses (titles, notes, text fields, switches, choices)."""
    px = app.px

    def heading(parent, title, detail=None, top=18):
        ttk.Label(parent, text=title, style='CardTitle.TLabel').pack(anchor='w', pady=(px(top), px(2)))
        if detail:
            ttk.Label(parent, text=detail, style='CardSub.TLabel', wraplength=wrap, justify='left').pack(
                anchor='w', pady=(0, px(6))
            )

    def note(parent, text):
        ttk.Label(parent, text=text, style='CardSmall.TLabel', wraplength=wrap, justify='left').pack(
            anchor='w', pady=(px(4), px(4))
        )

    def field(parent, key, label, chooser=None, secret=False, initial=None, hint=None):
        ttk.Label(parent, text=label, style='Card.TLabel').pack(anchor='w', pady=(px(12), px(4)))
        row = ttk.Frame(parent, style='Surface.TFrame')
        row.pack(fill='x')
        v = tk.StringVar(value=app.settings.get(key, '') if initial is None else initial)
        vals[key] = v
        entry = ttk.Entry(row, textvariable=v, show='•' if secret else '', style='Card.TEntry')
        entry.pack(side='left', fill='x', expand=True)
        if secret:
            shown = tk.BooleanVar(value=False)
            ttk.Checkbutton(
                row,
                text='Mostrar',
                variable=shown,
                style='CardSwitch.TCheckbutton',
                command=lambda: entry.configure(show='' if shown.get() else '•'),
            ).pack(side='right', padx=(px(10), 0))
            if os.getenv(key):
                entry.configure(state='readonly')
                note(
                    parent,
                    'Esta chave foi definida por quem instalou o programa e não pode ser mudada aqui.',
                )
        if chooser:
            ttk.Button(
                row,
                style='Card.TButton',
                text='Escolher…',
                command=lambda: (lambda p: v.set(p) if p else None)(chooser()),
            ).pack(side='right', padx=(px(8), 0))
        if hint:
            note(parent, hint)
        return v

    def switch(parent, key, label, hint=None):
        v = tk.BooleanVar(value=app.settings[key])
        vals[key] = v
        ttk.Checkbutton(parent, text='  ' + label, variable=v, style='CardSwitch.TCheckbutton').pack(
            anchor='w', pady=(px(6), 0)
        )
        if hint:
            ttk.Label(
                parent, text=hint, style='CardSmall.TLabel', wraplength=wrap - px(52), justify='left'
            ).pack(anchor='w', padx=(px(52), 0))
        return v

    def choice(parent, key, options, initial=None):
        v = tk.StringVar(value=app.settings.get(key) if initial is None else initial)
        vals[key] = v
        for value, label in options:
            ttk.Radiobutton(parent, text=label, value=value, variable=v, style='Card.TRadiobutton').pack(
                anchor='w', pady=px(3)
            )
        return v

    return SimpleNamespace(
        heading=heading, note=note, field=field, switch=switch, choice=choice, window=w, wrap=wrap, vals=vals
    )


def tab_routine(app, form, page):
    """Rotina."""
    heading, field, switch = form.heading, form.field, form.switch
    routine = page
    heading(routine, 'Seu nome nas receitas', top=0)
    field(
        routine,
        'author',
        'Nome que aparece no final ("Receita escrita por…")',
        hint='Deixe em branco se não quiser essa linha nos documentos.',
    )
    heading(routine, 'Onde guardar os documentos')
    field(
        routine,
        'output',
        'Pasta das receitas',
        filedialog.askdirectory,
        hint='Dentro dela, o programa cria uma pasta para cada dia. Documentos antigos nunca são apagados.',
    )
    heading(routine, 'Como trabalhar')
    switch(
        routine,
        'auto_generate',
        'Criar os documentos sozinho, sem esperar minha conferência',
        hint='Quando houver dúvida, o documento recebe o aviso CONFERIR LISTA antes dos ingredientes.',
    )
    switch(
        routine,
        'clipboard_check',
        'Avisar quando eu copiar links de receitas',
        hint='Ao abrir o programa ou voltar para ele, oferece colocar no quadro as receitas copiadas. Só pergunta uma vez por texto copiado.',
    )
    switch(
        routine,
        'remind_waiting',
        'Avisar quando ficar receita de outro dia esperando conferência',
        hint='Ao abrir o programa, no máximo uma vez por dia. Não avisa no modo automático.',
    )


def tab_documents(app, form, page):
    """Documentos."""
    px, w, wrap, vals, heading, field = app.px, form.window, form.wrap, form.vals, form.heading, form.field
    documents = page
    switch = form.switch
    heading(
        documents,
        'Modelo do documento',
        'Escolha e monte como as receitas ficam no Word: letras, cores, ordem das partes e mais.',
        top=0,
    )
    model_card = app.card(documents, 'Inset.TFrame')
    model_card.pack(fill='x', pady=(px(4), 0))
    model_name = tk.StringVar(master=w)

    def refresh_model():
        model_name.set('Em uso: ' + app.active_template()['name'])

    refresh_model()
    ttk.Label(model_card, textvariable=model_name, style='Inset.TLabel').pack(side='left')
    ttk.Button(
        model_card,
        text='Abrir modelos…',
        style='CardPrimary.TButton',
        command=lambda: app.template_editor(parent=w, on_change=refresh_model),
    ).pack(side='right')
    heading(documents, 'Lista de ingredientes')
    switch(
        documents,
        'shuffle_ingredients',
        'Misturar a ordem dos ingredientes na lista',
        hint='O próprio programa mistura, depois de conferir a lista. A leitura dos ingredientes não muda.',
    )
    heading(
        documents,
        'Divulgação nas redes sociais (opcional)',
        'Deixe o perfil em branco para não incluir a frase de divulgação nos documentos.',
    )
    field(documents, 'social_handle', 'Perfil (ex.: @seu_perfil)')
    field(documents, 'social_url', 'Endereço do perfil (opcional, começa com https://)')
    field(documents, 'social_text', 'Frase de divulgação ({perfil} vira o seu perfil)')
    preview_social = tk.StringVar(master=w)

    def refresh_social(*_):
        handle = vals['social_handle'].get().strip()
        preview_social.set(
            vals['social_text'].get().replace('$SocialHandle$', handle).replace('{perfil}', handle)
            if handle
            else '(sem divulgação)'
        )

    for key in ('social_text', 'social_handle'):
        vals[key].trace_add('write', refresh_social)
    refresh_social()
    ttk.Label(documents, text='Como vai ficar:', style='CardSmall.TLabel').pack(
        anchor='w', pady=(px(12), px(2))
    )
    preview = app.card(documents, 'Inset.TFrame')
    preview.pack(fill='x')
    ttk.Label(preview, textvariable=preview_social, style='Inset.TLabel', wraplength=wrap - px(40)).pack(
        anchor='w'
    )


def tab_appearance(app, form, page):
    """Aparência."""
    px, w, vals, heading, note, switch, choice = (
        app.px,
        form.window,
        form.vals,
        form.heading,
        form.note,
        form.switch,
        form.choice,
    )
    access = page
    heading(access, 'Você', top=0)
    form.field(
        access,
        'nickname',
        'Como você gostaria de ser chamada?',
        hint='Ex.: Ana — usado nas saudações da tela inicial. Pode deixar em branco.',
    )
    heading(
        access,
        'Tema',
        'No automático, o programa fica escuro quando o computador está no modo escuro, e claro quando está no claro.',
    )
    choice(
        access,
        'theme',
        [('auto', 'Automático (igual ao computador)'), ('light', 'Claro'), ('dark', 'Escuro')],
        initial=app.settings.get('theme', 'auto'),
    )
    heading(access, 'Tamanho das letras')
    fontvar = tk.IntVar(value=app.settings['font_size'])
    vals['font_size'] = fontvar
    sizes = ttk.Frame(access, style='Surface.TFrame')
    sizes.pack(anchor='w', pady=(px(4), 0))
    for size, label in (
        (11, 'Pequeno'),
        (12, 'Normal'),
        (14, 'Grande'),
        (16, 'Muito grande'),
        (18, 'Enorme'),
    ):
        ttk.Radiobutton(sizes, text=label, value=size, variable=fontvar, style='Card.TRadiobutton').pack(
            side='left', padx=(0, px(14))
        )
    previewfont = tkfont.Font(root=w, family=app.font_family, size=fontvar.get())
    sample = app.card(access, 'Inset.TFrame')
    sample.pack(fill='x', pady=(px(10), 0))
    ttk.Label(
        sample, text='Exemplo: 2 xícaras de farinha de trigo', style='Inset.TLabel', font=previewfont
    ).pack(anchor='w')
    fontvar.trace_add('write', lambda *_: previewfont.configure(size=fontvar.get()))
    heading(access, 'Conforto')
    switch(access, 'high_contrast', 'Alto contraste (cores mais fortes)')
    switch(access, 'reduce_motion', 'Menos animação')
    switch(
        access,
        'show_thumbnails',
        'Mostrar miniaturas dos vídeos',
        hint='As miniaturas vêm do YouTube. Desligado, os cartões mostram um desenho no lugar.',
    )
    heading(access, 'Datas especiais')
    switch(
        access,
        'seasonal_themes_off',
        'Desativar temas especiais (não recomendado)',
        hint='Nas semanas de Natal, Ano Novo, Páscoa, Dia das Mães e Festa Junina, o programa ganha cores e '
        'enfeites suaves. Os enfeites ficam parados com "Menos animação".',
    )
    note(access, 'As mudanças aparecem assim que você clicar em Salvar configurações.')


def tab_keys(app, form, page):
    """Chaves."""
    px, w, heading, field = app.px, form.window, form.heading, form.field
    keys_page = page
    heading(
        keys_page,
        'Chaves de acesso',
        'Funcionam como senhas do programa para ler os vídeos e separar os ingredientes. '
        'Ficam guardadas só neste computador. Não envie para ninguém.',
        top=0,
    )
    field(
        keys_page,
        'YOUTUBE_API_KEY',
        'Chave do YouTube',
        secret=True,
        initial=app.keys.get('YOUTUBE_API_KEY') or '',
    )
    field(
        keys_page,
        'GROQ_API_KEY',
        'Chave da Groq',
        secret=True,
        initial=app.keys.get('GROQ_API_KEY') or '',
    )
    ttk.Button(
        keys_page,
        text='Abrir o guia que ensina a criar as chaves',
        style='CardGhost.TButton',
        command=lambda: (w.destroy(), app.onboarding(start=2)),
    ).pack(anchor='w', pady=(px(14), 0))


def tab_drive(app, form, page):
    """Google Drive."""
    px, w, wrap, vals, heading, field, switch, choice = (
        app.px,
        form.window,
        form.wrap,
        form.vals,
        form.heading,
        form.field,
        form.switch,
        form.choice,
    )
    drive = page
    heading(drive, 'Enviar os documentos ao Google Drive', top=0)
    choice(
        drive,
        'drive_mode',
        [
            ('off', 'Não enviar (só no computador)'),
            ('sync', 'Copiar para a pasta do Google Drive no computador (mais simples)'),
            ('api', 'Enviar direto pela internet (avançado)'),
        ],
    )
    status = tk.StringVar(master=w)
    detected = detect_sync_folders()
    sync_var = field(
        drive,
        'sync_path',
        'Pasta do Google Drive no computador',
        filedialog.askdirectory,
        hint='Com o Google Drive para computador instalado, tudo o que vai para esta pasta aparece no seu Drive sozinho.',
    )
    card = app.card(drive, 'Inset.TFrame')
    card.pack(fill='x', pady=(px(8), 0))
    ttk.Label(card, textvariable=status, style='Inset.TLabel', wraplength=wrap - px(40), justify='left').pack(
        anchor='w'
    )
    row = ttk.Frame(card, style='Inset.TFrame')
    row.pack(fill='x', pady=(px(8), 0))
    use_btn = ttk.Button(row, text='Usar esta pasta', style='CardChip.TButton')
    test_btn = ttk.Button(row, text='Testar envio', style='CardChip.TButton')
    test_btn.pack(side='right')

    def refresh_status(*_):
        path = Path(sync_var.get().strip()) if sync_var.get().strip() else None
        use_btn.pack_forget()
        if path and path.is_dir():
            status.set(f'Conectado ✓ · {describe_folder(path)}')
        elif path and path.parent.is_dir():
            status.set(f'Pronto para usar: {describe_folder(path)} (a pasta será criada no primeiro envio).')
        elif detected:
            status.set(
                f'Encontrei o seu Google Drive em {detected[0]}. Os documentos irão para a pasta "Receitas" dentro dele.'
            )
            use_btn.pack(side='left')
        else:
            status.set(
                'Não encontrei o Google Drive no computador. Instale o Google Drive para computador '
                '(é gratuito) ou escolha a pasta à mão.'
            )

    def use_detected():
        sync_var.set(str(suggested_folder(detected[0])))
        vals['drive_mode'].set('sync')

    def test():
        # The Drive folder can be slow to answer: test in the background, one test at a time.
        if str(test_btn.cget('state')) == 'disabled':
            return
        test_btn.configure(state='disabled')
        status.set('Testando a pasta do Google Drive…')
        results = queue.Queue()
        folder = sync_var.get().strip()

        def run():
            try:
                where = test_sync(folder)
                results.put(f'Tudo certo ✓ Consegui gravar um arquivo de teste em {where} (e já apaguei).')
            except ServiceError as exc:
                results.put(str(exc))
            except Exception as exc:
                diagnostic(app.home, exc, 'teste do Google Drive')
                results.put('Não consegui testar a pasta agora. Tente de novo em alguns minutos.')

        def check():
            if not w.winfo_exists():
                return
            try:
                status.set(results.get_nowait())
                test_btn.configure(state='normal')
            except queue.Empty:
                w.after(150, check)

        threading.Thread(target=run, daemon=True).start()
        w.after(150, check)

    use_btn.configure(command=use_detected)
    test_btn.configure(command=test)
    sync_var.trace_add('write', refresh_status)
    refresh_status()
    switch(drive, 'auto_upload', 'Enviar sozinho depois de criar os documentos')
    heading(
        drive,
        'Envio direto (avançado)',
        'Só para quem configurou uma autorização do Google para este programa. '
        'Para a maioria das pessoas, a pasta do Google Drive no computador é mais simples.',
    )
    field(
        drive,
        'oauth_file',
        'Arquivo de autorização baixado do Google',
        lambda: filedialog.askopenfilename(filetypes=[('Arquivo de autorização', '*.json')]),
    )
    field(drive, 'drive_folder_name', 'Nome da pasta no Drive (o programa cria se ainda não existir)')
    switch(drive, 'drive_convert', 'Transformar em Google Docs ao enviar')
    msg = tk.StringVar(master=w)

    def run_in_background(job, busy_text, done_text):
        local = dict(app.settings)
        local.update({k: v.get() for k, v in vals.items() if k in app.settings})
        for b in (authbtn, apitest):
            b.configure(state='disabled')
        msg.set(busy_text)
        results = queue.Queue()

        def run():
            try:
                results.put(done_text(job(local)))
            except ServiceError as e:
                results.put(str(e))
            except Exception as exc:
                diagnostic(app.home, exc, 'Google Drive')
                results.put('Não deu para falar com o Google Drive agora. Tente de novo em alguns minutos.')

        def check():
            try:
                msg.set(results.get_nowait())
                for b in (authbtn, apitest):
                    b.configure(state='normal')
            except queue.Empty:
                if w.winfo_exists():
                    w.after(200, check)

        threading.Thread(target=run, daemon=True).start()
        w.after(200, check)

    def auth():
        def connect(local):
            connect_drive(local, app.token, True).close()

        run_in_background(connect, 'Abrindo o navegador para você autorizar…', lambda _: 'Conta conectada ✓')

    def api_test():
        run_in_background(
            lambda local: test_api(local, app.token),
            'Testando o envio…',
            lambda name: f'Tudo certo ✓ Consegui enviar e apagar um arquivo de teste na pasta "{name}".',
        )

    buttons = ttk.Frame(drive, style='Surface.TFrame')
    buttons.pack(anchor='w', pady=(px(12), 0))
    authbtn = ttk.Button(buttons, text='Conectar conta', style='Card.TButton', command=auth)
    authbtn.pack(side='left')
    apitest = ttk.Button(buttons, text='Testar envio', style='CardChip.TButton', command=api_test)
    apitest.pack(side='left', padx=(px(8), 0))
    ttk.Label(drive, textvariable=msg, wraplength=wrap, style='Card.TLabel').pack(anchor='w', pady=(px(6), 0))


def tab_updates(app, form, page):
    """Atualizações."""
    px, w, heading, note, switch = app.px, form.window, form.heading, form.note, form.switch
    updates = page
    heading(updates, 'Atualizações', f'Você está usando a versão {__version__}.', top=0)
    switch(
        updates,
        'auto_update_check',
        'Verificar atualizações automaticamente',
        hint='Uma vez por dia, em segundo plano. Quando houver novidade, o programa avisa e pergunta antes de instalar.',
    )
    app.settings_update_button = ttk.Button(
        updates,
        text='Verificar atualizações agora',
        style='CardPrimary.TButton',
        command=lambda: (w.destroy(), app.check_updates_now()),
    )
    app.settings_update_button.pack(anchor='w', pady=(px(16), 0))
    if not installer.is_packaged():
        note(updates, 'Esta cópia roda direto dos arquivos de desenvolvimento e não se atualiza sozinha.')


def tab_ai(app, form, page):
    """Inteligência artificial."""
    px, wrap, vals, heading, note, switch, choice = (
        app.px,
        form.wrap,
        form.vals,
        form.heading,
        form.note,
        form.switch,
        form.choice,
    )
    ai = page
    notice = app.card(ai, 'Inset.TFrame')
    notice.pack(fill='x', pady=(0, px(14)))
    ttk.Label(notice, text=AI_TITLE, style='Inset.TLabel', font=app.smallboldfont).pack(anchor='w')
    ttk.Label(notice, text=AI_NOTICE, style='Inset.TLabel', wraplength=wrap - px(40), justify='left').pack(
        anchor='w', pady=(px(4), 0)
    )
    heading(
        ai,
        'Leitura dos ingredientes',
        'Estas opções já vêm ajustadas. Mude só se alguém que cuida do programa pedir.',
        top=0,
    )
    heading(ai, 'Quando a descrição não tiver a lista', top=12)
    captions = tk.BooleanVar(value=app.settings.get('transcript_fallback', True))
    hearing = tk.BooleanVar(value=app.settings.get('listen_videos', True))
    vals['transcript_fallback'], vals['listen_videos'] = captions, hearing
    mode = tk.StringVar(
        value='listen'
        if captions.get() and hearing.get() and app.settings.get('auto_transcribe_audio', False)
        else 'captions'
        if captions.get()
        else 'off'
    )
    mode.initial = mode.get()
    vals['_listen_mode'] = mode

    def mode_set(*_):
        captions.set(mode.get() != 'off')
        hearing.set(mode.get() == 'listen')

    for key, label in (
        ('listen', 'Procurar nas legendas e ouvir o vídeo (recomendado)'),
        ('captions', 'Procurar só nas legendas'),
        ('off', 'Não procurar (eu confiro no vídeo)'),
    ):
        ttk.Radiobutton(
            ai, text=label, value=key, variable=mode, style='Card.TRadiobutton', command=mode_set
        ).pack(anchor='w', pady=px(3))
    pieces_status = tk.StringVar(master=page, value=Components(app.home).summary())
    pieces = ttk.Frame(ai, style='Surface.TFrame')
    pieces.pack(fill='x', pady=(px(6), 0))
    ttk.Label(pieces, textvariable=pieces_status, style='CardSmall.TLabel').pack(side='left')

    def download():
        pieces_status.set('Baixando… pode continuar usando o programa.')
        app.download_listening_pieces(
            done=lambda error: page.winfo_exists() and pieces_status.set(Components(app.home).summary())
        )

    ttk.Button(pieces, text='Baixar as peças agora', style='CardChip.TButton', command=download).pack(
        side='right'
    )
    note(
        ai,
        'Para ouvir, o programa baixa duas peças extras uma vez só e manda o áudio do vídeo para a Groq, '
        'que escreve o que foi falado. O áudio é apagado logo depois.',
    )

    def model_picker(key, title):
        ttk.Label(ai, text=title, style='Card.TLabel').pack(anchor='w', pady=(px(12), px(4)))
        choices = {label: mid for mid, (label, _) in MODELS.items()}
        current = app.settings[key]
        if current not in MODELS:
            choices['Outro: ' + current] = current
        display = tk.StringVar(value=next(label for label, mid in choices.items() if mid == current))
        value = tk.StringVar(value=current)
        vals[key] = value
        cb = ttk.Combobox(ai, textvariable=display, values=list(choices), state='readonly')
        cb.pack(fill='x')
        info = tk.StringVar()
        ttk.Label(ai, textvariable=info, wraplength=wrap, style='CardSmall.TLabel').pack(
            anchor='w', pady=(px(4), 0)
        )

        def update(*_):
            mid = choices[display.get()]
            value.set(mid)
            if key == 'cleanup_model' and mid != current:
                vals['cleanup_model_chosen'].set(True)  # her choice: future defaults won't replace it
            info.set(MODELS.get(mid, ('', 'Modelo escolhido à mão por quem cuida do programa.'))[1])

        cb.bind('<<ComboboxSelected>>', update)
        update()
        return cb

    model_picker('model', 'Primeira leitura')
    heading(ai, 'Conferência automática')
    modevar = tk.StringVar(
        value='audit'
        if app.settings['cleanup_pass']
        else 'double'
        if app.settings['double_check']
        else 'single'
    )
    for key, label in [
        ('audit', 'Uma segunda leitura confere a primeira (recomendado)'),
        ('double', 'Duas leituras separadas comparadas no final'),
        ('single', 'Só uma leitura (mais rápido)'),
    ]:
        ttk.Radiobutton(ai, text=label, value=key, variable=modevar, style='Card.TRadiobutton').pack(
            anchor='w', pady=px(3)
        )
    vals['cleanup_model_chosen'] = tk.BooleanVar(value=app.settings.get('cleanup_model_chosen', False))
    auditbox = model_picker('cleanup_model', 'Segunda leitura')
    parallel = switch(ai, 'parallel_checks', 'Fazer as duas leituras ao mesmo tempo')
    parallelbox = ai.winfo_children()[-1]

    def mode_changed(*_):
        auditbox.configure(state='readonly' if modevar.get() == 'audit' else 'disabled')
        parallelbox.configure(state='normal' if modevar.get() == 'double' else 'disabled')

    modevar.trace_add('write', mode_changed)
    mode_changed()
    del parallel
    heading(ai, 'Lista final')
    switch(ai, 'portuguese_cleanup', 'Traduzir ingredientes simples que vierem em inglês')
    heading(ai, 'Velocidade')
    choice(ai, 'effort', list(EFFORTS.items()))
    workers = tk.IntVar(value=app.settings['workers'])
    vals['workers'] = workers
    wr = ttk.Frame(ai, style='Surface.TFrame')
    wr.pack(fill='x', pady=(px(10), 0))
    ttk.Label(wr, text='Receitas ao mesmo tempo:', style='Card.TLabel').pack(side='left')
    ttk.Combobox(wr, values=[1, 2, 3, 4, 5, 6], textvariable=workers, width=5, state='readonly').pack(
        side='left', padx=px(8)
    )
    note(ai, 'Se o serviço pedir pausas com frequência, diminua este número.')

    return {'modevar': modevar}


def tab_advanced(app, form, page):
    """Avançado."""
    px, heading = app.px, form.heading
    adv = page
    heading(
        adv,
        'Para quem cuida do programa',
        'Instruções da inteligência artificial. Mudanças aqui afetam todas as receitas.',
        top=0,
    )
    subtabs = ttk.Notebook(adv, style='Card.TNotebook')
    subtabs.pack(fill='both', expand=True, pady=(px(6), 0))
    p = app.card(subtabs, 'Inset.TFrame')
    auditpage = app.card(subtabs, 'Inset.TFrame')
    subtabs.add(p, text='Instruções da leitura')
    subtabs.add(auditpage, text='Instruções da segunda leitura')
    prompt = app.textbox(p, height=12)
    prompt.insert('1.0', app.settings['prompt'])
    audittext = app.textbox(auditpage, height=12, readonly=True)
    audittext.insert('1.0', AUDIT_PROMPT)
    audittext.configure(state='disabled')

    def restore():
        prompt.delete('1.0', 'end')
        prompt.insert('1.0', PROMPT)

    ttk.Button(adv, text='Voltar instruções ao padrão', style='CardGhost.TButton', command=restore).pack(
        anchor='w', pady=(px(6), 0)
    )

    return {'prompt': prompt}


def tab_credits(app, form, page):
    """Créditos: who made it, the version, the AI notice and the licence."""
    px, heading = app.px, form.heading
    top = ttk.Frame(page, style='Surface.TFrame')
    top.pack(fill='x')
    if getattr(app, 'app_icon', None):
        app.credits_icon = app.app_icon.subsample(4, 4)
        ttk.Label(top, image=app.credits_icon, style='Card.TLabel').pack(side='left', padx=(0, px(14)))
    names = ttk.Frame(top, style='Surface.TFrame')
    names.pack(side='left', fill='x', expand=True)
    ttk.Label(names, text='Esquematizador de Receitas', style='CardTitle.TLabel').pack(anchor='w')
    ttk.Label(names, text=f'Versão {__version__}', style='CardSub.TLabel').pack(anchor='w')
    app.credits_label = ttk.Label(page, text=CREDIT, style='CardCredit.TLabel')
    app.credits_label.pack(anchor='w', pady=(px(18), 0))
    heading(page, AI_TITLE, AI_NOTICE)
    heading(
        page,
        'Privacidade',
        'Seus ajustes, chaves, histórico e estatísticas ficam só neste computador. '
        'O programa só usa a internet para buscar receitas (YouTube e inteligência artificial), '
        'enviar documentos ao Google Drive e procurar atualizações.',
    )
    heading(
        page,
        'Licença',
        'Programa livre e de código aberto, com licença MIT: pode ser usado, copiado e compartilhado '
        'à vontade. Usa ferramentas livres como Python, python-docx e yt-dlp.',
    )

    def open_repository():
        url = f'https://github.com/{REPOSITORY}'
        try:
            opened = webbrowser.open(url)
        except (OSError, webbrowser.Error):
            opened = False
        if not opened:
            app.inform('Não consegui abrir o navegador', f'Você pode copiar este endereço:\n\n{url}')

    ttk.Button(
        page, text='Ver o código e a licença', style='CardGhost.TButton', command=open_repository
    ).pack(anchor='w', pady=(px(10), 0))


TAB_BUILDERS = {key: globals()['tab_' + key] for key, _ in TABS}
