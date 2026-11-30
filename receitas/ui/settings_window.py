"""The Settings window (tabs for routine, documents, appearance, AI, Drive, advanced)."""

import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from receitas.config.validation import SetupError, save_configuration
from receitas.documents.formatting import FORMAT_DEFAULTS, FORMATTING_KEYS
from receitas.documents.template import TEMPLATE
from receitas.domain.audit import AUDIT_PROMPT
from receitas.domain.extraction import PROMPT
from receitas.domain.models import EFFORTS, MODELS
from receitas.services.drive import connect_drive
from receitas.services.http import ServiceError
from receitas.storage.recovery import diagnostic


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
        w = tk.Toplevel(self.root)
        self.settings_dialog = w
        w.title('Configurações')
        w.geometry(
            f'{min(820, self.root.winfo_screenwidth() - 60)}x{min(690, self.root.winfo_screenheight() - 80)}'
        )
        w.transient(self.root)
        w.grab_set()
        outer = ttk.Frame(w, padding=14)
        outer.pack(fill='both', expand=True)
        buttons = ttk.Frame(outer)
        buttons.pack(side='bottom', fill='x', pady=(8, 0))
        tabs = ttk.Notebook(outer)
        tabs.pack(fill='both', expand=True)

        def page(label):
            shell = ttk.Frame(tabs)
            tabs.add(shell, text=label)
            canvas = tk.Canvas(shell, bg=self.palette[0], highlightthickness=0)
            bar = ttk.Scrollbar(shell, orient='vertical', command=canvas.yview)
            bar.pack(side='right', fill='y')
            canvas.pack(side='left', fill='both', expand=True)
            canvas.configure(yscrollcommand=bar.set)
            content = ttk.Frame(canvas, padding=14)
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
            return content

        general = page('Rotina')
        documents = page('Documentos')
        access = page('Aparência')
        ai = page('IA e revisão')
        drive = page('Google Drive')
        adv = page('Avançado')
        if tab is not None:
            tabs.select(tab)
        vals = {}

        def field(parent, key, label, chooser=None, secret=False, initial=None):
            ttk.Label(parent, text=label).pack(anchor='w', pady=(9, 3))
            row = ttk.Frame(parent)
            row.pack(fill='x')
            v = tk.StringVar(value=self.settings.get(key, '') if initial is None else initial)
            vals[key] = v
            entry = ttk.Entry(row, textvariable=v, show='•' if secret else '')
            entry.pack(side='left', fill='x', expand=True)
            if secret and os.getenv(key):
                entry.configure(state='readonly')
                ttk.Label(
                    parent,
                    text='Chave definida no ambiente; altere-a fora do aplicativo.',
                    style='Sub.TLabel',
                ).pack(anchor='w')
            if chooser:
                ttk.Button(
                    row, text='Escolher…', command=lambda: (lambda p: v.set(p) if p else None)(chooser())
                ).pack(side='right', padx=5)
            return v

        field(
            general,
            'author',
            'Nome de quem escreve as receitas (crédito no documento; deixe em branco para não incluir)',
        )
        field(general, 'output', 'Pasta local para as receitas', filedialog.askdirectory)
        ttk.Label(
            general,
            text='As pastas diárias são criadas automaticamente. Só a ação Atualizar documento pode modificar um arquivo existente, após sua confirmação e com cópia de segurança.',
            wraplength=610,
            style='Sub.TLabel',
        ).pack(anchor='w', pady=8)
        ttk.Label(documents, text='Formatação do Word', style='Section.TLabel').pack(anchor='w')
        ttk.Label(
            documents,
            text='Os nomes das receitas usam espaços e inicial maiúscula. As opções abaixo são aplicadas localmente, sem IA, a novos documentos.',
            style='Sub.TLabel',
            wraplength=610,
        ).pack(anchor='w', pady=(4, 12))
        for key, label in [
            ('ingredient_bullets', 'Usar marcadores na lista de ingredientes (•)'),
            ('video_hyperlinks', 'Criar links clicáveis para o vídeo e a referência'),
            ('channel_on_next_line', 'Nome do canal na linha abaixo do link'),
            ('social_hyperlink', 'Criar link clicável no perfil'),
        ]:
            v = tk.BooleanVar(value=self.settings[key])
            vals[key] = v
            ttk.Checkbutton(documents, text=label, variable=v).pack(anchor='w', pady=5)
        ttk.Label(documents, text='Divulgação nas redes sociais (opcional)', style='Section.TLabel').pack(
            anchor='w', pady=(18, 0)
        )
        ttk.Label(
            documents,
            text='Deixe o perfil em branco para não incluir a divulgação nos documentos.',
            style='Sub.TLabel',
            wraplength=610,
        ).pack(anchor='w', pady=(4, 0))
        field(documents, 'social_handle', 'Perfil (ex.: @seu_perfil)')
        field(documents, 'social_url', 'Endereço do perfil (opcional, começa com https://)')
        field(documents, 'social_text', 'Texto de divulgação (use $SocialHandle$ no lugar do perfil)')
        preview_social = tk.StringVar(master=w)

        def refresh_social(*_):
            handle = vals['social_handle'].get().strip()
            preview_social.set(
                vals['social_text'].get().replace('$SocialHandle$', handle) if handle else '(sem divulgação)'
            )

        for key in ('social_text', 'social_handle'):
            vals[key].trace_add('write', refresh_social)
        refresh_social()
        ttk.Label(documents, text='Prévia da divulgação', style='Section.TLabel').pack(
            anchor='w', pady=(12, 4)
        )
        ttk.Label(documents, textvariable=preview_social, wraplength=570, justify='left').pack(
            anchor='w', fill='x'
        )
        ttk.Label(
            documents,
            text='O modelo do documento usa $SocialText$ para inserir a divulgação. O texto ao redor do @ não vira link. Arquivos existentes não são renomeados nem alterados automaticamente.',
            style='Sub.TLabel',
            wraplength=610,
        ).pack(anchor='w', pady=12)
        ttk.Button(
            documents,
            text='Restaurar padrões de formatação',
            command=lambda: [vals[k].set(FORMAT_DEFAULTS[k]) for k in FORMATTING_KEYS],
        ).pack(anchor='w', pady=6)
        automatic = tk.BooleanVar(value=self.settings['auto_generate'])
        vals['auto_generate'] = automatic
        ttk.Checkbutton(general, text='Gerar automaticamente, sem aprovação manual', variable=automatic).pack(
            anchor='w', pady=(18, 5)
        )
        ttk.Label(
            general,
            text='Listas incompletas, duvidosas ou com erro recebem CONFERIR LISTA: antes dos ingredientes. Se não houver itens comprovados, o campo fica vazio. A verificação da IA continua ativa.',
            wraplength=610,
            style='Sub.TLabel',
        ).pack(anchor='w', pady=(0, 10))
        mode = tk.StringVar(value=self.settings['drive_mode'])
        vals['drive_mode'] = mode
        for val, label in [
            ('off', 'Desativado'),
            ('sync', 'Pasta do Google Drive para computador (mais simples)'),
            ('api', 'Google Drive API (envio direto)'),
        ]:
            ttk.Radiobutton(drive, text=label, value=val, variable=mode).pack(anchor='w', pady=3)
        field(drive, 'sync_path', 'Pasta sincronizada pelo Google Drive', filedialog.askdirectory)
        field(
            drive,
            'oauth_file',
            'JSON OAuth de aplicativo para computador',
            lambda: filedialog.askopenfilename(filetypes=[('JSON', '*.json')]),
        )
        field(drive, 'drive_parent', 'ID ou link da pasta (vazio: cria Receitas no Meu Drive)')
        au = tk.BooleanVar(value=self.settings['auto_upload'])
        vals['auto_upload'] = au
        ttk.Checkbutton(drive, text='Enviar automaticamente após gerar documentos', variable=au).pack(
            anchor='w', pady=4
        )
        convert = tk.BooleanVar(value=self.settings['drive_convert'])
        vals['drive_convert'] = convert
        ttk.Checkbutton(drive, text='Converter para Google Docs (modo API)', variable=convert).pack(
            anchor='w', pady=6
        )

        def auth():
            local = dict(self.settings)
            local.update({k: v.get() for k, v in vals.items() if k in self.settings})
            authbtn.configure(state='disabled')
            msg.set('Autorização no navegador…')
            results = queue.Queue()

            def run():
                try:
                    client = connect_drive(local, self.token, True)
                    client.close()
                    results.put('Conta conectada com sucesso.')
                except ServiceError as e:
                    results.put(str(e))
                except Exception as exc:
                    diagnostic(self.home, exc, 'autorização Drive')
                    results.put('Não foi possível concluir a conexão. Confira runtime.log e tente novamente.')

            def check():
                try:
                    msg.set(results.get_nowait())
                    authbtn.configure(state='normal')
                except queue.Empty:
                    if w.winfo_exists():
                        w.after(200, check)

            threading.Thread(target=run, daemon=True).start()
            w.after(200, check)

        authbtn = ttk.Button(drive, text='Conectar conta no navegador', command=auth)
        authbtn.pack(anchor='w')
        msg = tk.StringVar()
        ttk.Label(drive, textvariable=msg, wraplength=600).pack(anchor='w')
        field(
            adv,
            'YOUTUBE_API_KEY',
            'Chave YouTube Data API',
            secret=True,
            initial=self.keys.get('YOUTUBE_API_KEY') or '',
        )
        field(adv, 'GROQ_API_KEY', 'Chave Groq', secret=True, initial=self.keys.get('GROQ_API_KEY') or '')

        def heading(parent, title, detail=None):
            ttk.Label(parent, text=title, style='Section.TLabel').pack(anchor='w', pady=(12, 4))
            if detail:
                ttk.Label(parent, text=detail, style='Sub.TLabel', wraplength=570).pack(
                    anchor='w', pady=(0, 5)
                )

        def model_picker(key, title):
            heading(ai, title)
            choices = {label: mid for mid, (label, _) in MODELS.items()}
            current = self.settings[key]
            if current not in MODELS:
                choices['Personalizado: ' + current] = current
            display = tk.StringVar(value=next(label for label, mid in choices.items() if mid == current))
            value = tk.StringVar(value=current)
            vals[key] = value
            cb = ttk.Combobox(ai, textvariable=display, values=list(choices), state='readonly')
            cb.pack(fill='x', pady=(3, 5))
            info = tk.StringVar()
            ttk.Label(ai, textvariable=info, wraplength=570, style='Sub.TLabel').pack(anchor='w')

            def update(*_):
                mid = choices[display.get()]
                value.set(mid)
                info.set(
                    MODELS.get(mid, ('', 'Modelo personalizado; precisa aceitar JSON Schema estrito.'))[1]
                )

            cb.bind('<<ComboboxSelected>>', update)
            update()
            ttk.Entry(ai, textvariable=value).pack(fill='x', pady=(3, 0))
            return cb

        transcript = tk.BooleanVar(value=self.settings['transcript_fallback'])
        vals['transcript_fallback'] = transcript
        ttk.Checkbutton(
            ai, text='Buscar na transcrição se a descrição não tiver ingredientes', variable=transcript
        ).pack(anchor='w', pady=5)
        heading(ai, '1. Extração', 'O primeiro modelo localiza os ingredientes na descrição original.')
        model_picker('model', 'Modelo principal')
        heading(
            ai,
            '2. Revisão',
            'O revisor recebe a descrição inteira e a seleção preliminar. Correções e dúvidas são sinalizadas.',
        )
        modevar = tk.StringVar(
            value='audit'
            if self.settings['cleanup_pass']
            else 'double'
            if self.settings['double_check']
            else 'single'
        )
        for key, label in [
            ('audit', 'Dois modelos: extração + auditoria (recomendado)'),
            ('double', 'Duas leituras independentes (modo anterior)'),
            ('single', 'Uma leitura, com validação de trechos'),
        ]:
            ttk.Radiobutton(ai, text=label, value=key, variable=modevar).pack(anchor='w', pady=3)
        auditbox = model_picker('cleanup_model', 'Modelo revisor')
        parallel = tk.BooleanVar(value=self.settings['parallel_checks'])
        vals['parallel_checks'] = parallel
        parallelbox = ttk.Checkbutton(
            ai, text='Leituras independentes em paralelo (modo anterior)', variable=parallel
        )
        parallelbox.pack(anchor='w', pady=4)

        def mode_changed(*_):
            auditbox.configure(state='readonly' if modevar.get() == 'audit' else 'disabled')
            parallelbox.configure(state='normal' if modevar.get() == 'double' else 'disabled')

        modevar.trace_add('write', mode_changed)
        mode_changed()
        heading(
            ai,
            '3. Lista final',
            'A lista fica em minúsculas. O programa embaralha linhas inteiras, preserva quantidades e sinaliza receitas com partes distintas.',
        )
        for key, label in [
            ('shuffle_ingredients', 'Embaralhar a ordem dos ingredientes'),
            ('portuguese_cleanup', 'Normalizar termos simples para português brasileiro'),
        ]:
            v = tk.BooleanVar(value=self.settings[key])
            vals[key] = v
            ttk.Checkbutton(ai, text=label, variable=v).pack(anchor='w', pady=4)
        heading(
            ai,
            '4. Velocidade',
            'As receitas continuam sendo processadas em paralelo. Cada auditoria espera apenas pela sua própria extração.',
        )
        effortvar = tk.StringVar(value=self.settings['effort'])
        vals['effort'] = effortvar
        for key, label in EFFORTS.items():
            ttk.Radiobutton(ai, text=label, value=key, variable=effortvar).pack(anchor='w', pady=2)
        workers = tk.IntVar(value=self.settings['workers'])
        vals['workers'] = workers
        wr = ttk.Frame(ai)
        wr.pack(fill='x', pady=(10, 0))
        ttk.Label(wr, text='Receitas simultâneas (1–6):').pack(side='left')
        ttk.Combobox(wr, values=[1, 2, 3, 4, 5, 6], textvariable=workers, width=5, state='readonly').pack(
            side='left', padx=8
        )
        ttk.Label(
            ai,
            text='Se houver limites da API, reduza o número de receitas simultâneas. As pausas da Groq são separadas por modelo.',
            wraplength=570,
            style='Sub.TLabel',
        ).pack(anchor='w', pady=5)
        heading(access, 'Tema', 'Escolha o visual mais confortável para você.')
        theme = tk.StringVar(value=self.settings.get('theme', 'light'))
        vals['theme'] = theme
        for key, label in [('light', 'Claro — creme e rosa'), ('dark', 'Escuro — ameixa e rosa')]:
            ttk.Radiobutton(access, text=label, value=key, variable=theme).pack(anchor='w', pady=4)
        ttk.Label(access, text='Tamanho do texto', style='Section.TLabel').pack(anchor='w')
        fontvar = tk.IntVar(value=self.settings['font_size'])
        vals['font_size'] = fontvar
        ttk.Combobox(
            access, values=[10, 11, 12, 13, 14, 15, 16], textvariable=fontvar, state='readonly', width=8
        ).pack(anchor='w', pady=8)
        previewfont = tkfont.Font(root=w, family=self.font_family, size=fontvar.get())
        ttk.Label(
            access, text='Exemplo: 2 xícaras de farinha de trigo', font=previewfont, wraplength=550
        ).pack(anchor='w', pady=8)
        fontvar.trace_add('write', lambda *_: previewfont.configure(size=fontvar.get()))
        for key, label in [
            ('high_contrast', 'Alto contraste'),
            ('reduce_motion', 'Reduzir movimento (sem animação de atividade)'),
        ]:
            v = tk.BooleanVar(value=self.settings[key])
            vals[key] = v
            ttk.Checkbutton(access, text=label, variable=v).pack(anchor='w', pady=7)
        ttk.Label(
            access,
            text='Os ajustes são aplicados ao salvar. Use F1 para abrir o guia, Tab para navegar e Enter para ativar os controles.',
            wraplength=600,
            style='Sub.TLabel',
        ).pack(anchor='w', pady=8)
        subtabs = ttk.Notebook(adv)
        subtabs.pack(fill='both', expand=True)
        p = ttk.Frame(subtabs)
        t = ttk.Frame(subtabs)
        subtabs.add(p, text='Prompt')
        subtabs.add(t, text='Modelo do documento')
        auditpage = ttk.Frame(subtabs)
        subtabs.add(auditpage, text='Prompt do revisor')
        audittext = self.textbox(auditpage)

        audittext.insert('1.0', AUDIT_PROMPT)
        audittext.configure(state='disabled')
        prompt = self.textbox(p)
        prompt.insert('1.0', self.settings['prompt'])
        template = self.textbox(t)
        template.insert('1.0', self.settings['template'])
        ttk.Label(
            adv,
            text='Use $Author$ para o nome editorial (Rotina), $SocialText$ para a divulgação e $SocialHandle$ para o perfil (Documentos).',
            style='Sub.TLabel',
            wraplength=580,
        ).pack(anchor='w', pady=3)

        def restore():
            prompt.delete('1.0', 'end')
            prompt.insert('1.0', PROMPT)
            template.delete('1.0', 'end')
            template.insert('1.0', TEMPLATE)

        ttk.Button(adv, text='Restaurar prompt e modelo originais desta versão', command=restore).pack(
            anchor='w', pady=3
        )

        def save():
            settings = dict(self.settings)
            settings.update({k: v.get() for k, v in vals.items() if k in settings})
            settings.update(
                prompt=prompt.get('1.0', 'end-1c'),
                template=template.get('1.0', 'end-1c'),
                cleanup_pass=modevar.get() == 'audit',
                double_check=modevar.get() == 'double',
            )
            if (
                '\n' in settings['author']
                or not settings['output'].strip()
                or not settings['model'].strip()
                or (settings['cleanup_pass'] and not settings['cleanup_model'].strip())
                or not settings['prompt'].strip()
                or '$IngredientsList$' not in settings['template']
            ):
                messagebox.showwarning(
                    'Configuração inválida',
                    'Confira autoria, pasta, modelo, prompt e marcador $IngredientsList$.',
                    parent=w,
                )
                return
            keys = {k: vals[k].get().strip() for k in ('YOUTUBE_API_KEY', 'GROQ_API_KEY')}
            try:
                save_configuration(self, settings, keys)
                w.destroy()
                self.style()
                self.update_mode()
                self.adjust_access_size()
            except SetupError as exc:
                messagebox.showwarning('Configuração inválida', str(exc), parent=w)
            except OSError as exc:
                diagnostic(self.home, exc, 'configurações')
                messagebox.showerror(
                    'Erro',
                    'Não foi possível salvar todos os ajustes. Confira o espaço e as permissões; tente salvar novamente.',
                    parent=w,
                )

        ttk.Button(buttons, text='Salvar configurações', style='Primary.TButton', command=save).pack(
            side='right', pady=(10, 0)
        )
        ttk.Button(buttons, text='Cancelar', command=w.destroy).pack(side='right', padx=6, pady=(10, 0))
