"""A self-contained, scrollable, modal setup wizard; no network on Tk's thread."""

import os
import queue
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from receitas.config.store import KEY_NAMES
from receitas.config.validation import SetupError, editorial_name, normalized_key, save_configuration
from receitas.documents.formatting import validate_options
from receitas.services.keys import LINKS, probe_key
from receitas.storage.files import atomic_json
from receitas.storage.recovery import diagnostic
from receitas.system.shortcut import create_desktop_shortcut

TITLES = [
    'Boas-vindas',
    'Seu nome e sua divulgação',
    'Chave do YouTube',
    'Chave da Groq',
    'Sua rotina e arquivos',
    'Como usar no dia a dia',
    'Tudo pronto!',
]


class SetupWizard:
    def __init__(self, app, first=False, start=0):
        self.app = app
        self.first = first
        self.index = max(0, min(start, len(TITLES) - 1))
        self.results = queue.Queue()  # key tests
        self.shortcut_results = queue.Queue()
        self.tested = {}
        self.pending = False
        self.closed = False
        self.poll_id = None
        self.w = tk.Toplevel(app.root)
        app.intro_dialog = self.w
        app.setup_wizard = self
        w = self.w
        w.title('Primeiros passos • Esquematizador')
        w.transient(app.root)
        w.geometry(f'{min(790, w.winfo_screenwidth() - 50)}x{min(660, w.winfo_screenheight() - 65)}')
        w.minsize(min(450, w.winfo_screenwidth() - 20), min(360, w.winfo_screenheight() - 50))
        w.grab_set()
        w.protocol('WM_DELETE_WINDOW', self.cancel)
        w.bind('<Escape>', lambda e: self.cancel())
        w.bind('<Destroy>', self.destroyed, add='+')
        self.author = tk.StringVar(w, value='' if first else app.settings['author'])
        self.output = tk.StringVar(w, value=app.settings['output'])
        self.auto = tk.BooleanVar(w, value=app.settings['auto_generate'])
        self.drive = tk.StringVar(w, value=app.settings['drive_mode'])
        self.sync = tk.StringVar(w, value=app.settings['sync_path'])
        self.shortcut = tk.BooleanVar(w, value=False)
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
                value='Chave preenchida. Teste a conexão.'
                if self.keys[k].get()
                else 'Ainda não configurada.',
            )
            for k in KEY_NAMES
        }
        for k, v in self.keys.items():
            v.trace_add('write', lambda *_, k=k: self.changed(k))
        outer = ttk.Frame(w, padding=16)
        outer.pack(fill='both', expand=True)
        header = ttk.Frame(outer)
        header.pack(fill='x')
        ttk.Label(header, text='Primeiros passos', style='Title.TLabel').pack(side='left')
        self.progress = tk.StringVar(w)
        ttk.Label(header, textvariable=self.progress, style='Sub.TLabel').pack(side='right')
        self.bar = ttk.Progressbar(outer, maximum=len(TITLES))
        self.bar.pack(fill='x', pady=(8, 10))
        self.title = ttk.Label(outer, style='Section.TLabel')
        self.title.pack(anchor='w', pady=(0, 8))
        footer = ttk.Frame(outer)
        footer.pack(side='bottom', fill='x', pady=(10, 0))
        self.prev = ttk.Button(footer, text='‹ Voltar', command=lambda: self.move(-1))
        self.prev.pack(side='left')
        self.skip = ttk.Button(footer, text='Sair do guia', command=self.cancel)
        self.skip.pack(side='left', padx=6)
        self.next = ttk.Button(
            footer, text='Continuar ›', style='Primary.TButton', command=lambda: self.move(1)
        )
        self.next.pack(side='right')
        self.canvas = tk.Canvas(outer, bg=app.palette[0], highlightthickness=0)
        sb = ttk.Scrollbar(outer, orient='vertical', command=self.canvas.yview)
        sb.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.canvas.configure(yscrollcommand=sb.set)
        self.body = ttk.Frame(self.canvas, padding=(2, 2, 12, 10))
        self.item = self.canvas.create_window((0, 0), window=self.body, anchor='nw')
        self.body.bind('<Configure>', lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>', self.resize)
        self.labels = []
        self.show()
        self.bind_wheel(self.canvas, recursive=False)

    def resize(self, e):
        self.canvas.itemconfigure(self.item, width=e.width)
        for label in self.labels:
            label.configure(wraplength=max(200, e.width - 30))

    def text(self, s, style='TLabel'):
        label = ttk.Label(
            self.body,
            text=s,
            style=style,
            wraplength=max(280, self.canvas.winfo_width() - 30),
            justify='left',
        )
        label.pack(anchor='w', fill='x', pady=(2, 7))
        self.labels.append(label)
        return label

    def link(self, label, key):
        ttk.Button(self.body, text=label, command=lambda: self.browser(LINKS[key])).pack(
            anchor='w', pady=(0, 6)
        )

    def browser(self, url):
        try:
            if not webbrowser.open(url):
                raise OSError()
        except Exception:
            messagebox.showinfo(
                'Abrir no navegador', 'Copie este endereço para o navegador:\n\n' + url, parent=self.w
            )

    def field(self, label, var, folder=False):
        self.text(label, 'Section.TLabel')
        row = ttk.Frame(self.body)
        row.pack(fill='x', pady=(0, 10))
        ttk.Entry(row, textvariable=var).pack(side='left', fill='x', expand=True)
        if folder:
            ttk.Button(row, text='Escolher…', command=lambda: self.choose(var)).pack(
                side='right', padx=(5, 0)
            )

    def choose(self, var):
        p = filedialog.askdirectory(
            parent=self.w, initialdir=var.get() if Path(var.get()).is_dir() else str(Path.home())
        )
        if p:
            var.set(p)

    def diagram(self, steps):
        # Native vector illustration: illustrative, not a screenshot of a changing website.
        app = self.app
        line = app.bodyfont.metrics('linespace')
        height = max(68, line * 4 + 12)
        cv = tk.Canvas(self.body, height=height, highlightthickness=0, bg=app.palette[0], takefocus=0)
        cv.pack(fill='x', pady=(0, 8))

        def draw(e):
            cv.delete('all')
            width = e.width
            n = len(steps)
            cell = (width - 12) / n
            for i, step in enumerate(steps):
                x = 6 + i * cell
                cv.create_rectangle(
                    x + 2, 5, x + cell - 9, height - 7, fill=app.palette[4], outline=app.border
                )
                cv.create_text(
                    x + cell / 2 - 3, line / 2 + 9, text=str(i + 1), fill=app.palette[3], font=app.headingfont
                )
                cv.create_text(
                    x + cell / 2 - 3,
                    (height + line) / 2,
                    text=step,
                    fill=app.palette[1],
                    font=app.bodyfont,
                    width=max(45, cell - 18),
                )
                if i < n - 1:
                    cv.create_text(
                        x + cell - 3, height / 2, text='›', fill=app.palette[3], font=app.headingfont
                    )

        cv.bind('<Configure>', draw)
        self.text('Ilustração dos passos — a aparência dos sites pode mudar.', 'Sub.TLabel')

    def refresh_social(self):
        handle = self.social['social_handle'].get().strip()
        self.social_preview.set(
            self.social['social_text'].get().replace('$SocialHandle$', handle)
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
            'Chave alterada. Teste novamente.' if self.keys[k].get().strip() else 'Ainda não configurada.'
        )

    def key_page(self, k):
        google = k == KEY_NAMES[0]
        if google:
            self.text(
                'A chave do YouTube permite ler títulos e descrições públicas dos vídeos. Não é a sua senha do Google.'
            )
            self.diagram(['Projeto', 'Ativar API', 'Criar chave', 'Colar'])
            self.text(
                '1. Entre com sua conta Google. Crie um projeto chamado Receitas ou selecione um projeto existente.'
            )
            self.link('Abrir Google Cloud — criar projeto', 'project')
            self.text('2. No mesmo projeto, abra a biblioteca e clique em Ativar na YouTube Data API v3.')
            self.link('Abrir YouTube Data API v3', 'youtube')
            self.text(
                '3. Abra Credenciais → Criar credenciais → Chave de API. Copie a chave. Em Restrições de API, limite a chave à YouTube Data API v3. Restrições de site ou aplicativo móvel não servem para este programa desktop.'
            )
            self.link('Abrir Credenciais do Google', 'credentials')
            self.link('Instruções oficiais do Google', 'google_help')
        else:
            self.text(
                'A Groq é o serviço de inteligência artificial que lê e revisa os ingredientes. Você não precisa de uma assinatura do ChatGPT.'
            )
            self.diagram(['Entrar', 'Criar chave', 'Copiar', 'Colar'])
            self.text(
                '1. Entre ou crie sua conta na Groq. Se necessário, selecione o projeto.\n2. Na página API Keys, clique em Create API Key (Criar chave). Dê o nome Receitas.\n3. Copie a chave imediatamente e volte a esta janela. Ela pode não ser exibida novamente.'
            )
            self.link('Abrir Groq — API Keys', 'groq')
            self.link('Instruções oficiais da Groq', 'groq_help')
        self.text('4. Cole a chave abaixo (Ctrl+V) e clique em Testar conexão.', 'Section.TLabel')
        row = ttk.Frame(self.body)
        row.pack(fill='x', pady=(0, 5))
        entry = ttk.Entry(row, textvariable=self.keys[k], show='•')
        entry.pack(side='left', fill='x', expand=True)
        show = tk.BooleanVar(self.w)
        ttk.Checkbutton(
            row,
            text='Mostrar',
            variable=show,
            command=lambda: entry.configure(show='' if show.get() else '•'),
        ).pack(side='right', padx=6)
        if os.environ.get(k):
            entry.configure(state='readonly')
            self.text(
                'Esta chave vem de uma variável de ambiente. Ela tem prioridade; altere-a fora do aplicativo.',
                'Sub.TLabel',
            )
        self.testbtn = ttk.Button(self.body, text='Testar conexão', command=lambda: self.test(k))
        self.testbtn.pack(anchor='w', pady=5)
        label = ttk.Label(
            self.body,
            textvariable=self.messages[k],
            wraplength=max(280, self.canvas.winfo_width() - 30),
            style='Section.TLabel',
        )
        label.pack(anchor='w', fill='x', pady=5)
        self.labels.append(label)
        self.text(
            'Não compartilhe chaves. O aplicativo guarda as chaves no computador (arquivo local não criptografado). Os serviços têm cotas e podem oferecer planos pagos; confira as condições antes de ativar cobranças.',
            'Sub.TLabel',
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
        if self.app.settings['cleanup_pass']:
            models.append(self.app.settings['cleanup_model'])
        self.pending = True
        self.testbtn.configure(state='disabled')
        self.messages[k].set('Testando conexão… você pode cancelar o guia.')

        def run():
            try:
                result = probe_key(k, key, models)
            except Exception:
                result = (False, 'Não foi possível concluir o teste. Tente novamente.')
            self.results.put((k, key, result))

        threading.Thread(target=run, daemon=True).start()
        self.poll_id = self.w.after(100, self.poll)

    def poll(self):
        self.poll_id = None
        if self.closed:
            return
        try:
            k, key, (ok, msg) = self.results.get_nowait()
        except queue.Empty:
            self.poll_id = self.w.after(100, self.poll)
            return
        self.pending = False
        if key == self.keys[k].get().strip():
            self.messages[k].set(msg)
            if ok:
                self.tested[k] = key
            else:
                self.tested.pop(k, None)
        if self.index in (2, 3):
            self.testbtn.configure(state='normal')

    def show(self):
        for child in self.body.winfo_children():
            child.destroy()
        self.labels = []
        i = self.index
        self.title.configure(text=TITLES[i])
        self.progress.set(f'Passo {i + 1} de {len(TITLES)}')
        self.bar['value'] = i + 1
        self.prev.configure(state='normal' if i else 'disabled')
        self.next.configure(text='Salvar e concluir' if i == len(TITLES) - 1 else 'Continuar ›')
        if i == 0:
            self.text('Boas-vindas ao seu companheiro de receitas ♡', 'Section.TLabel')
            self.text(
                'Vamos configurar o aplicativo juntos. Você precisará de uma conta Google, uma conta Groq e uma pasta para guardar seus documentos. As duas chaves permitem que o aplicativo trabalhe sem você precisar abrir esses serviços todos os dias.'
            )
            self.diagram(['Seu nome', 'Chaves', 'Sua rotina'])
            self.text(
                'Você pode voltar, sair ou abrir este guia novamente em Como usar → Introdução guiada. Nenhuma receita existente será apagada. Os ajustes só serão aplicados ao concluir.'
            )
        elif i == 1:
            if not self.first and self.app.migrated:
                self.text(
                    'Esta versão não traz mais nomes nem perfis prontos. Confira abaixo como eles devem aparecer nos seus documentos.',
                    'Section.TLabel',
                )
            self.text(
                'Como seu nome deve aparecer no final das receitas? Não é o nome do canal do YouTube. Deixe em branco se não quiser crédito.'
            )
            self.field('Nome de quem escreve', self.author)
            self.text('Exemplo de crédito:', 'Section.TLabel')
            preview = ttk.Label(
                self.body,
                textvariable=self.author,
                style='Section.TLabel',
                wraplength=max(280, self.canvas.winfo_width() - 30),
            )
            preview.pack(anchor='w')
            self.labels.append(preview)
            self.text('Receita escrita por [seu nome] em [data].')
            self.text('Divulgação nas redes sociais (opcional)', 'Section.TLabel')
            self.text(
                'Se quiser convidar os leitores a seguir seu perfil, preencha abaixo. Deixe o perfil em branco para não incluir a frase.',
                'Sub.TLabel',
            )
            self.field('Perfil (ex.: @seu_perfil)', self.social['social_handle'])
            self.field('Endereço do perfil (opcional, começa com https://)', self.social['social_url'])
            self.field('Frase de divulgação ($SocialHandle$ vira o seu perfil)', self.social['social_text'])
            self.text('Prévia da frase:', 'Section.TLabel')
            label = ttk.Label(
                self.body,
                textvariable=self.social_preview,
                wraplength=max(280, self.canvas.winfo_width() - 30),
            )
            label.pack(anchor='w', fill='x')
            self.labels.append(label)
        elif i in (2, 3):
            self.key_page(KEY_NAMES[i - 2])
            self.testbtn.configure(state='disabled' if self.pending else 'normal')
        elif i == 4:
            self.field('Pasta para os documentos', self.output, True)
            self.text('O aplicativo cria uma subpasta por dia. Os documentos existentes são preservados.')
            ttk.Checkbutton(self.body, text='Gerar documentos automaticamente', variable=self.auto).pack(
                anchor='w', pady=4
            )
            self.text(
                'No modo automático, listas duvidosas recebem CONFERIR LISTA:. Sem essa opção, você confere e aprova antes de gerar.'
            )
            self.text('Google Drive (opcional)', 'Section.TLabel')
            ttk.Radiobutton(self.body, text='Somente arquivos locais', variable=self.drive, value='off').pack(
                anchor='w'
            )
            ttk.Radiobutton(
                self.body, text='Pasta sincronizada do Google Drive', variable=self.drive, value='sync'
            ).pack(anchor='w')
            if self.app.settings['drive_mode'] == 'api':
                ttk.Radiobutton(
                    self.body, text='Manter conexão direta já configurada', variable=self.drive, value='api'
                ).pack(anchor='w')
            self.field('Pasta sincronizada (se escolhida)', self.sync, True)
            self.link('Como instalar Google Drive para computador', 'drive')
        elif i == 5:
            self.diagram(['Colar e-mail', 'Buscar / gerar', 'Conferir'])
            self.text(
                '1. Escolha a data no topo. Copie o e-mail com os links e clique em Colar e-mail.\n2. Clique em Buscar ingredientes ou Gerar receitas. A lista à esquerda mostra o andamento.\n3. Selecione uma receita. Compare a fonte e os ingredientes. Abra o vídeo se tiver dúvidas.\n4. Use Conferi e aprovo ou Atualizar documento. A atualização cria uma cópia de segurança e preserva o restante do documento.\n5. Use Limpar lista para começar novamente; os arquivos não são apagados.'
            )
            self.text('O guia Como usar está sempre disponível.', 'Sub.TLabel')
        else:
            self.text('Revise os dados antes de salvar.', 'Section.TLabel')
            self.text(
                'Nome: '
                + (self.author.get().strip() or 'Sem crédito')
                + '\nPerfil: '
                + (self.social['social_handle'].get().strip() or 'Sem divulgação')
                + '\nPasta: '
                + self.output.get()
            )
            for k, label in zip(KEY_NAMES, ('YouTube', 'Groq'), strict=True):
                self.text(
                    label
                    + ': '
                    + (
                        'Conexão testada'
                        if self.tested.get(k) == self.keys[k].get().strip() and self.keys[k].get().strip()
                        else 'Não testada / pendente'
                    )
                )
            if sys.platform == 'win32':
                ttk.Checkbutton(
                    self.body, text='Criar atalho na Área de Trabalho (sem CMD)', variable=self.shortcut
                ).pack(anchor='w', pady=8)
                self.text(
                    'O atalho usa a instalação atual. Se mover a pasta do programa, será preciso criá-lo novamente.',
                    'Sub.TLabel',
                )
            self.text(
                'Clique em Salvar e concluir. Se ainda não tiver as chaves, poderá terminar a configuração mais tarde pelo guia.'
            )
        self.canvas.yview_moveto(0)
        self.bind_wheel(self.body)

    def bind_wheel(self, widget, recursive=True):
        def wheel(e):
            self.canvas.yview_scroll(
                -1 if getattr(e, 'num', 0) == 4 or getattr(e, 'delta', 0) > 0 else 1, 'units'
            )
            return 'break'

        for event in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            widget.bind(event, wheel)
        if isinstance(widget, (ttk.Entry, ttk.Button, ttk.Checkbutton, ttk.Radiobutton)):
            widget.bind('<FocusIn>', lambda e: self.reveal(e.widget))
        if recursive:
            for child in widget.winfo_children():
                self.bind_wheel(child)

    def reveal(self, widget):
        self.canvas.update_idletasks()
        total = max(1, self.body.winfo_height())
        top = widget.winfo_rooty() - self.body.winfo_rooty()
        bottom = top + widget.winfo_height()
        start, end = self.canvas.yview()
        if top < start * total:
            self.canvas.yview_moveto(max(0, (top - 8) / total))
        elif bottom > end * total:
            self.canvas.yview_moveto(max(0, (bottom - self.canvas.winfo_height() + 8) / total))

    def move(self, d):
        if self.index == len(TITLES) - 1 and d > 0:
            self.finish()
            return
        if self.index == 1 and d > 0:
            try:
                editorial_name(self.author.get())
                self.brand_settings()
            except SetupError as e:
                messagebox.showwarning('Confira os dados', str(e), parent=self.w)
                return
        self.index = max(0, self.index + d)
        self.show()

    def finish(self):
        if self.pending:
            messagebox.showinfo(
                'Teste em andamento', 'Aguarde o teste terminar ou saia do guia.', parent=self.w
            )
            return
        try:
            name = editorial_name(self.author.get())
            brand = self.brand_settings()
            keys = {k: normalized_key(v.get()) for k, v in self.keys.items()}
            output = self.output.get().strip()
            sync = self.sync.get().strip()
            if not output:
                raise SetupError('Escolha uma pasta para os documentos.')
            if self.drive.get() == 'sync' and (not sync or not Path(sync).is_dir()):
                raise SetupError(
                    'Escolha uma pasta sincronizada existente ou selecione somente arquivos locais.'
                )
            Path(output).expanduser().mkdir(parents=True, exist_ok=True)
        except (SetupError, OSError) as e:
            messagebox.showwarning(
                'Confira os ajustes',
                str(e)
                if isinstance(e, SetupError)
                else 'Não foi possível criar a pasta de documentos. Confira as permissões e escolha outra pasta.',
                parent=self.w,
            )
            return
        if any(not keys[k] or self.tested.get(k) != keys[k] for k in KEY_NAMES):
            if not messagebox.askyesno(
                'Conexões pendentes',
                'Uma ou mais chaves não foram testadas com sucesso. Você poderá corrigir isso mais tarde; a busca pode não funcionar até lá. Salvar assim mesmo?',
                default='no',
                parent=self.w,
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
            messagebox.showerror(
                'Não foi possível salvar',
                str(exc)
                if isinstance(exc, SetupError)
                else 'Confira espaço em disco e permissões. Seus ajustes continuam nesta janela; tente novamente.',
                parent=self.w,
            )
            return
        self.app.update_mode()
        self.app.status.set('Configuração salva. Cole o e-mail para começar.')
        try:
            atomic_json(self.app.home / 'onboarding.json', {'offered': True, 'completed': True})
        except OSError:
            self.app.status.set('Ajustes salvos; não foi possível registrar o guia concluído.')
        if self.shortcut.get() and sys.platform == 'win32':
            self.pending = True
            self.shortcut_running = True
            self.next.configure(state='disabled')
            self.prev.configure(state='disabled')
            self.skip.configure(state='disabled')
            self.title.configure(text='Criando o atalho…')

            def run():
                try:
                    create_desktop_shortcut()
                    msg = 'Atalho criado na Área de Trabalho!'
                except SetupError as exc:
                    msg = str(exc)
                except Exception:
                    msg = 'Não foi possível criar o atalho. Use Criar atalho.bat.'
                self.shortcut_results.put(msg)

            threading.Thread(target=run, daemon=True).start()
            self.poll_id = self.w.after(100, self.poll_shortcut)
        else:
            self.w.destroy()

    def poll_shortcut(self):
        self.poll_id = None
        if self.closed:
            return
        try:
            msg = self.shortcut_results.get_nowait()
        except queue.Empty:
            self.poll_id = self.w.after(100, self.poll_shortcut)
            return
        self.pending = False
        messagebox.showinfo('Configuração concluída', msg, parent=self.w)
        self.w.destroy()

    def cancel(self):
        if getattr(self, 'shortcut_running', False):
            messagebox.showinfo(
                'Criando atalho',
                'Os ajustes já foram salvos. Aguarde a tentativa de criar o atalho terminar.',
                parent=self.w,
            )
            return
        if messagebox.askyesno(
            'Sair do guia',
            'Sair sem aplicar os ajustes ainda não salvos? Você pode voltar pelo botão Como usar.',
            default='no',
            parent=self.w,
        ):
            self.w.destroy()

    def destroyed(self, e):
        if e.widget is not self.w:
            return
        self.closed = True
        if self.poll_id:
            try:
                self.w.after_cancel(self.poll_id)
            except tk.TclError:
                pass
