"""The Settings window: everyday choices first, technical ones last."""

import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, ttk
from tkinter import font as tkfont

from receitas import __version__
from receitas.config.validation import SetupError, save_configuration
from receitas.documents.formatting import FORMAT_DEFAULTS, FORMATTING_KEYS
from receitas.documents.template import TEMPLATE
from receitas.domain.models import EFFORTS, MODELS
from receitas.domain.prompts import AUDIT_PROMPT, PROMPT
from receitas.services.drive import connect_drive
from receitas.services.http import ServiceError
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback
from receitas.update import installer

TABS = [
    ('routine', 'Rotina'),
    ('documents', 'Documentos'),
    ('appearance', 'Aparência'),
    ('keys', 'Chaves'),
    ('drive', 'Google Drive'),
    ('updates', 'Atualizações'),
    ('ai', 'Inteligência artificial'),
    ('advanced', 'Avançado'),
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

    def tab(self, index, option='text'):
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
        w.grab_set()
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
            bar = ttk.Scrollbar(shell, orient='vertical', command=canvas.yview)
            bar.pack(side='right', fill='y')
            canvas.pack(side='left', fill='both', expand=True)
            canvas.configure(yscrollcommand=bar.set)
            content = ttk.Frame(canvas, style='Surface.TFrame', padding=(px(18), px(14), px(18), px(16)))
            item = canvas.create_window((0, 0), window=content, anchor='nw')
            content.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
            canvas.bind('<Configure>', lambda e: canvas.itemconfigure(item, width=e.width))

            def wheel(e):
                if isinstance(e.widget, (tk.Text, ttk.Combobox, ttk.Spinbox)):
                    return
                delta = -1 if getattr(e, 'num', 0) == 4 or getattr(e, 'delta', 0) > 0 else 1
                canvas.yview_scroll(delta, 'units')
                return 'break'

            def bind_children(widget):
                widget.bind('<MouseWheel>', wheel, add='+')
                widget.bind('<Button-4>', wheel, add='+')
                widget.bind('<Button-5>', wheel, add='+')
                for child in widget.winfo_children():
                    bind_children(child)

            w.after_idle(lambda: bind_children(shell))
            pages[key] = content
            return content

        for key, label in TABS:
            page(key, label)
        if tab is not None:
            index = next((i for i, (key, _) in enumerate(TABS) if key == tab), tab)
            tabs.select(index)
        vals = {}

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
            v = tk.StringVar(value=self.settings.get(key, '') if initial is None else initial)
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
            v = tk.BooleanVar(value=self.settings[key])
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
            v = tk.StringVar(value=self.settings.get(key) if initial is None else initial)
            vals[key] = v
            for value, label in options:
                ttk.Radiobutton(parent, text=label, value=value, variable=v, style='Card.TRadiobutton').pack(
                    anchor='w', pady=px(3)
                )
            return v

        # --- Rotina ------------------------------------------------------------
        routine = pages['routine']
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

        # --- Documentos -----------------------------------------------------------
        documents = pages['documents']
        heading(documents, 'Aparência do documento no Word', top=0)
        for key, label in [
            ('ingredient_bullets', 'Usar marcadores (•) na lista de ingredientes'),
            ('video_hyperlinks', 'Deixar o link do vídeo clicável'),
            ('channel_on_next_line', 'Nome do canal na linha de baixo do link'),
            ('social_hyperlink', 'Deixar o perfil clicável'),
        ]:
            switch(documents, key, label)
        ttk.Button(
            documents,
            text='Voltar ao padrão',
            style='CardGhost.TButton',
            command=lambda: [vals[k].set(FORMAT_DEFAULTS[k]) for k in FORMATTING_KEYS],
        ).pack(anchor='w', pady=(px(8), 0))
        heading(
            documents,
            'Divulgação nas redes sociais (opcional)',
            'Deixe o perfil em branco para não incluir a frase de divulgação nos documentos.',
        )
        field(documents, 'social_handle', 'Perfil (ex.: @seu_perfil)')
        field(documents, 'social_url', 'Endereço do perfil (opcional, começa com https://)')
        field(documents, 'social_text', 'Frase de divulgação ($SocialHandle$ vira o seu perfil)')
        preview_social = tk.StringVar(master=w)

        def refresh_social(*_):
            handle = vals['social_handle'].get().strip()
            preview_social.set(
                vals['social_text'].get().replace('$SocialHandle$', handle) if handle else '(sem divulgação)'
            )

        for key in ('social_text', 'social_handle'):
            vals[key].trace_add('write', refresh_social)
        refresh_social()
        ttk.Label(documents, text='Como vai ficar:', style='CardSmall.TLabel').pack(
            anchor='w', pady=(px(12), px(2))
        )
        preview = self.card(documents, 'Inset.TFrame')
        preview.pack(fill='x')
        ttk.Label(preview, textvariable=preview_social, style='Inset.TLabel', wraplength=wrap - px(40)).pack(
            anchor='w'
        )

        # --- Aparência ------------------------------------------------------------
        access = pages['appearance']
        heading(
            access,
            'Tema',
            'No automático, o programa fica escuro quando o computador está no modo escuro, e claro quando está no claro.',
            top=0,
        )
        choice(
            access,
            'theme',
            [('auto', 'Automático (igual ao computador)'), ('light', 'Claro'), ('dark', 'Escuro')],
            initial=self.settings.get('theme', 'auto'),
        )
        heading(access, 'Tamanho das letras')
        fontvar = tk.IntVar(value=self.settings['font_size'])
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
        previewfont = tkfont.Font(root=w, family=self.font_family, size=fontvar.get())
        sample = self.card(access, 'Inset.TFrame')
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
        note(access, 'As mudanças aparecem assim que você clicar em Salvar configurações.')

        # --- Chaves -----------------------------------------------------------------
        keys_page = pages['keys']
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
            initial=self.keys.get('YOUTUBE_API_KEY') or '',
        )
        field(
            keys_page,
            'GROQ_API_KEY',
            'Chave da Groq',
            secret=True,
            initial=self.keys.get('GROQ_API_KEY') or '',
        )
        ttk.Button(
            keys_page,
            text='Abrir o guia que ensina a criar as chaves',
            style='CardGhost.TButton',
            command=lambda: (w.destroy(), self.onboarding(start=2)),
        ).pack(anchor='w', pady=(px(14), 0))

        # --- Google Drive -----------------------------------------------------------
        drive = pages['drive']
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
        field(drive, 'sync_path', 'Pasta do Google Drive no computador', filedialog.askdirectory)
        switch(drive, 'auto_upload', 'Enviar sozinho depois de criar os documentos')
        heading(
            drive,
            'Envio direto (avançado)',
            'Só para quem configurou uma autorização do Google para este programa.',
        )
        field(
            drive,
            'oauth_file',
            'Arquivo de autorização baixado do Google',
            lambda: filedialog.askopenfilename(filetypes=[('Arquivo de autorização', '*.json')]),
        )
        field(drive, 'drive_parent', 'Link da pasta no Drive (em branco: cria a pasta Receitas)')
        switch(drive, 'drive_convert', 'Transformar em Google Docs ao enviar')

        def auth():
            local = dict(self.settings)
            local.update({k: v.get() for k, v in vals.items() if k in self.settings})
            authbtn.configure(state='disabled')
            msg.set('Abrindo o navegador para você autorizar…')
            results = queue.Queue()

            def run():
                try:
                    client = connect_drive(local, self.token, True)
                    client.close()
                    results.put('Conta conectada ✓')
                except ServiceError as e:
                    results.put(str(e))
                except Exception as exc:
                    diagnostic(self.home, exc, 'autorização Drive')
                    results.put('Não deu para conectar agora. Tente de novo em alguns minutos.')

            def check():
                try:
                    msg.set(results.get_nowait())
                    authbtn.configure(state='normal')
                except queue.Empty:
                    if w.winfo_exists():
                        w.after(200, check)

            threading.Thread(target=run, daemon=True).start()
            w.after(200, check)

        authbtn = ttk.Button(drive, text='Conectar conta', style='Card.TButton', command=auth)
        authbtn.pack(anchor='w', pady=(px(12), 0))
        msg = tk.StringVar()
        ttk.Label(drive, textvariable=msg, wraplength=wrap, style='Card.TLabel').pack(
            anchor='w', pady=(px(6), 0)
        )

        # --- Atualizações ----------------------------------------------------------
        updates = pages['updates']
        heading(updates, 'Atualizações', f'Você está usando a versão {__version__}.', top=0)
        switch(
            updates,
            'auto_update_check',
            'Verificar atualizações automaticamente',
            hint='Uma vez por dia, em segundo plano. Quando houver novidade, o programa avisa e pergunta antes de instalar.',
        )
        self.settings_update_button = ttk.Button(
            updates,
            text='Verificar atualizações agora',
            style='CardPrimary.TButton',
            command=lambda: (w.destroy(), self.check_updates_now()),
        )
        self.settings_update_button.pack(anchor='w', pady=(px(16), 0))
        if not installer.is_packaged():
            note(updates, 'Esta cópia roda direto dos arquivos de desenvolvimento e não se atualiza sozinha.')

        # --- Inteligência artificial ---------------------------------------------------
        ai = pages['ai']
        heading(
            ai,
            'Leitura dos ingredientes',
            'Estas opções já vêm ajustadas. Mude só se alguém que cuida do programa pedir.',
            top=0,
        )
        switch(ai, 'transcript_fallback', 'Procurar nas legendas quando a descrição não tiver a lista')

        def model_picker(key, title):
            ttk.Label(ai, text=title, style='Card.TLabel').pack(anchor='w', pady=(px(12), px(4)))
            choices = {label: mid for mid, (label, _) in MODELS.items()}
            current = self.settings[key]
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
                info.set(MODELS.get(mid, ('', 'Modelo escolhido à mão por quem cuida do programa.'))[1])

            cb.bind('<<ComboboxSelected>>', update)
            update()
            return cb

        model_picker('model', 'Primeira leitura')
        heading(ai, 'Conferência automática')
        modevar = tk.StringVar(
            value='audit'
            if self.settings['cleanup_pass']
            else 'double'
            if self.settings['double_check']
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
        switch(ai, 'shuffle_ingredients', 'Misturar a ordem dos ingredientes')
        switch(ai, 'portuguese_cleanup', 'Traduzir ingredientes simples que vierem em inglês')
        heading(ai, 'Velocidade')
        choice(ai, 'effort', list(EFFORTS.items()))
        workers = tk.IntVar(value=self.settings['workers'])
        vals['workers'] = workers
        wr = ttk.Frame(ai, style='Surface.TFrame')
        wr.pack(fill='x', pady=(px(10), 0))
        ttk.Label(wr, text='Receitas ao mesmo tempo:', style='Card.TLabel').pack(side='left')
        ttk.Combobox(wr, values=[1, 2, 3, 4, 5, 6], textvariable=workers, width=5, state='readonly').pack(
            side='left', padx=px(8)
        )
        note(ai, 'Se o serviço pedir pausas com frequência, diminua este número.')

        # --- Avançado ------------------------------------------------------------
        adv = pages['advanced']
        heading(
            adv,
            'Para quem cuida do programa',
            'Instruções da inteligência artificial e o modelo do documento. Mudanças aqui afetam todas as receitas.',
            top=0,
        )
        subtabs = ttk.Notebook(adv, style='Card.TNotebook')
        subtabs.pack(fill='both', expand=True, pady=(px(6), 0))
        p = self.card(subtabs, 'Inset.TFrame')
        t = self.card(subtabs, 'Inset.TFrame')
        auditpage = self.card(subtabs, 'Inset.TFrame')
        subtabs.add(t, text='Modelo do documento')
        subtabs.add(p, text='Instruções da leitura')
        subtabs.add(auditpage, text='Instruções da segunda leitura')
        template = self.textbox(t, height=12)
        template.insert('1.0', self.settings['template'])
        prompt = self.textbox(p, height=12)
        prompt.insert('1.0', self.settings['prompt'])
        audittext = self.textbox(auditpage, height=12, readonly=True)
        audittext.insert('1.0', AUDIT_PROMPT)
        audittext.configure(state='disabled')
        note(
            adv,
            'Marcadores do modelo: $Author$ (seu nome), $SocialText$ (frase de divulgação), '
            '$SocialHandle$ (perfil) e $IngredientsList$ (lista de ingredientes, obrigatório).',
        )

        def restore():
            prompt.delete('1.0', 'end')
            prompt.insert('1.0', PROMPT)
            template.delete('1.0', 'end')
            template.insert('1.0', TEMPLATE)

        ttk.Button(
            adv, text='Voltar instruções e modelo ao padrão', style='CardGhost.TButton', command=restore
        ).pack(anchor='w', pady=(px(6), 0))

        def save():
            settings = dict(self.settings)
            settings.update({k: v.get() for k, v in vals.items() if k in settings})
            settings.update(
                prompt=prompt.get('1.0', 'end-1c'),
                template=template.get('1.0', 'end-1c'),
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
            if '$IngredientsList$' not in settings['template'] or not settings['prompt'].strip():
                feedback.choose(
                    self,
                    'Confira a aba Avançado',
                    'O modelo do documento precisa ter o marcador $IngredientsList$, e as instruções não podem ficar vazias. '
                    'Se tiver dúvida, clique em "Voltar instruções e modelo ao padrão".',
                    [('Entendi', True, 'primary')],
                )
                return
            keys = {k: vals[k].get().strip() for k in ('YOUTUBE_API_KEY', 'GROQ_API_KEY')}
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
