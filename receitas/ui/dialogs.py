"""Calendar, guide, about/credits and onboarding dialogs, plus the progress animation."""

import calendar
import tkinter as tk
from datetime import date, timedelta
from tkinter import ttk

from PIL import Image, ImageTk

from receitas.documents.formatting import recipe_title
from receitas.storage.files import atomic_json
from receitas.storage.recovery import diagnostic
from receitas.storage.search import search_days
from receitas.texts import AI_NOTICE, CREDIT
from receitas.ui import assets
from receitas.ui.background import run_in_background
from receitas.ui.motion import fade_in
from receitas.ui.theme import safe_grab
from receitas.ui.wizard import SetupWizard

MONTHS = 'Janeiro Fevereiro Março Abril Maio Junho Julho Agosto Setembro Outubro Novembro Dezembro'.split()


GUIDE = [
    (
        'Cole o e-mail',
        'Abra o e-mail que chegou com os links das receitas. Selecione todo o texto e copie (Ctrl+C).\n\n'
        'No programa, clique em "Colar do e-mail" — ou clique no quadro grande e aperte Ctrl+V.\n\n'
        'Pode colar o e-mail inteiro, com saudação e tudo: o programa encontra os vídeos sozinho e ignora os links '
        'repetidos. O texto entre parênteses depois de cada link vira o nome da receita.',
    ),
    (
        'Busque as receitas',
        'Clique no botão grande, "Buscar receitas". Um quadro mostra o andamento e quanto falta (por exemplo, '
        '"faltam uns 2 minutos"), e as receitas aparecem na lista conforme ficam prontas. Você já pode olhar as '
        'primeiras enquanto as outras chegam.\n\n'
        'Foi fazer outra coisa? Quando terminar, o ícone do programa pisca na barra de tarefas.\n\n'
        'Precisa parar? Clique em Pausar. Para continuar depois, é só clicar de novo no botão grande.',
    ),
    (
        'Entenda as etiquetas',
        'Cada receita ganha uma etiqueta colorida, com uma frase explicando o motivo logo abaixo:\n\n'
        '• Pronta (verde): a lista foi encontrada direitinho.\n'
        '• Dê uma olhadinha (amarela): está quase tudo certo, mas vale conferir algum detalhe.\n'
        '• Precisa de você (rosa): faltou alguma coisa. Clique na receita para ver o que fazer.',
    ),
    (
        'Confira lado a lado',
        'Clique numa receita para abrir o quadro de conferência. À esquerda fica a descrição do vídeo, com as linhas '
        'usadas pintadas de verde. À direita ficam os ingredientes, que você pode corrigir à vontade (um por linha).\n\n'
        'Na dúvida, clique em "Abrir vídeo". Quando estiver tudo certo, clique em "Conferi e aprovo": o programa já pula '
        'para a próxima receita que precisa de você. Foi sem querer? Clique em "Desfazer" no aviso.\n\n'
        'Muitas receitas prontas? No menu ⋯, "Aprovar todas as prontas…" mostra quais são e aprova todas de uma vez.\n\n'
        'Se aparecer "Você já fez esta receita", dá para abrir o documento daquele dia ou fazer de novo hoje. '
        'O documento de antes nunca é trocado.',
    ),
    (
        'Crie os documentos',
        'Quando terminar de conferir, clique em "Criar documentos", no canto de baixo. Os arquivos do Word ficam na sua '
        'pasta de receitas, separados por dia.\n\n'
        'Dê dois cliques numa receita para abrir o documento e terminar de escrever o modo de preparo. '
        'Para imprimir, clique em "Imprimir".\n\n'
        'Se o aviso CONFERIR LISTA aparecer no documento, é só um lembrete: corrija a lista no programa e clique em '
        '"Atualizar documento". Somente os ingredientes mudam no Word, e uma cópia de segurança é guardada antes.',
    ),
    (
        'A inteligência artificial',
        AI_NOTICE + '\n\n'
        'Por isso toda lista mostra de onde veio cada ingrediente (as linhas pintadas de verde), e a conferência final é '
        'sempre sua.',
    ),
    (
        'Mudar o dia',
        'Cada dia tem a sua lista de receitas e a sua pasta de documentos.\n\n'
        'Para organizar hoje as receitas de amanhã (ou terminar as de ontem), clique na data embaixo do título '
        '"Receitas de hoje" e escolha o dia no calendário. Os dias que já têm receitas aparecem marcados.\n\n'
        'Se o programa ficar aberto depois da meia-noite, ele passa sozinho para o dia novo e avisa; as receitas de '
        'ontem continuam guardadas em ontem.\n\n'
        'Tudo o que você buscar e criar fica guardado naquele dia. Para voltar, clique em "Voltar para hoje", '
        'ao lado da data.',
    ),
    (
        'Seus modelos de documento',
        'Os documentos saem no Modelo Padrão: letra Calibri, títulos em azul-escuro, ingredientes em lista com '
        'marcadores e, no final, "Receita escrita por" com o seu nome.\n\n'
        'Para mudar a letra, as cores ou a ordem das partes, abra Configurações → Documentos → Abrir modelos e '
        'clique em "Duplicar" para criar o seu (o Modelo Padrão vem com o programa e não muda). '
        'Na janela dos modelos, "Como funciona?" mostra um passo a passo, com calma. '
        'Os documentos que já existem não mudam.\n\n'
        'Em "Minhas variáveis…" você cria palavras suas, como {intro}, com uma frase fixa ou várias opções: '
        'o programa escolhe uma para cada receita, e "Sortear outro exemplo" mostra outra na prévia.',
    ),
    (
        'Estatísticas',
        'No fim de cada busca, o quadro de resumo mostra quanto tempo você economizou (uma conta feita para menos).\n\n'
        'No menu ⋯ (canto de cima), escolha "Estatísticas" para ver a semana, o mês, o ano ou todo o período: '
        'quantas receitas, o tempo economizado, os canais e as palavras que mais aparecem. Clique numa barra para ver '
        'aquelas receitas.\n\nEsses números ficam só neste computador.',
    ),
    (
        'Desfazer e recuperar',
        'Tirou uma receita da lista ou limpou a lista sem querer? Clique em "Desfazer" no aviso que aparece no canto de '
        'baixo.\n\nPassou o tempo do aviso? No menu ⋯ (canto de cima), escolha "Trazer de volta a lista apagada". '
        'Os documentos do Word nunca são apagados.\n\nPara ver outro dia, veja a página "Mudar o dia".\n\n'
        'Toda semana o programa guarda uma cópia de segurança dos seus dias, modelos e ajustes (sem as chaves). '
        'Num computador novo, "Trazer minhas coisas de volta" fica no guia de boas-vindas e em Configurações → Rotina.',
    ),
    (
        'Ajustes e ajuda',
        'Seu nome fica em Configurações → Aparência. Ele é obrigatório, porque aparece no final de cada receita '
        '("Receita escrita por…") e, com o primeiro nome, na saudação da tela inicial.\n\n'
        'Também em Configurações: o tamanho das letras e o tema claro ou escuro (Aparência), a pasta dos documentos '
        '(Rotina) e o Google Drive.\n\n'
        'Quando sai uma versão nova, o programa avisa. Em "Atualizar agora", ele baixa e confere a versão nova e abre '
        'o instalador, que fecha o programa, atualiza e abre de novo. Seus ajustes e receitas continuam do mesmo jeito.\n\n'
        'Se algo der errado, o programa explica o que aconteceu e o que tentar, com um botão para tentar de novo.\n\n'
        'Atalhos: Ctrl+Enter começa a busca · Ctrl+S salva a correção · F1 abre este guia.',
    ),
]


class Extras:
    """Smaller windows: first-run guide, calendar, search, Como usar, Sobre; mixed into ``App``."""

    def offer_onboarding(self, first):
        marker = self.home / 'onboarding.json'
        if marker.exists():
            return
        try:
            atomic_json(marker, {'offered': bool(first)})
        except OSError as exc:
            diagnostic(self.home, exc, 'introdução')
            return
        if first:
            self.root.after(250, lambda: self.onboarding(first=True))

    def onboarding(self, first=False, start=0):
        if self.busy:
            self.toast('Espere a busca terminar para abrir o guia.', 'info')
            return
        if getattr(self, 'intro_dialog', None) and self.intro_dialog.winfo_exists():
            self.intro_dialog.lift()
            return
        if getattr(self, 'settings_dialog', None) and self.settings_dialog.winfo_exists():
            self.settings_dialog.lift()
            return
        SetupWizard(self, first=first, start=start)

    def _forward_icon(self):
        key = ('forward', self.px(18), self.colors['ink'])
        if key not in self._icon_cache:
            img = assets.icon('back', self.px(18), self.colors['ink']).transpose(
                Image.Transpose.FLIP_LEFT_RIGHT
            )
            self._icon_cache[key] = ImageTk.PhotoImage(img, master=self.root)
        return self._icon_cache[key]

    def calendar_window(self):
        if self.busy:
            return
        if getattr(self, 'calendar_dialog', None) and self.calendar_dialog.winfo_exists():
            self.calendar_dialog.lift()
            return
        px = self.px
        w = tk.Toplevel(self.root)
        self.calendar_dialog = w
        fade_in(self, w)
        w.title('Escolher o dia')
        w.transient(self.root)
        w.resizable(False, False)
        w.configure(bg=self.colors['bg'])
        frame = ttk.Frame(w, padding=self.space('xl'))
        frame.pack(fill='both', expand=True)
        current = date.fromisoformat(self.iso)
        month = [current.replace(day=1)]
        header = ttk.Frame(frame)
        header.pack(fill='x', pady=(0, px(12)))
        grid = ttk.Frame(frame)
        grid.pack(fill='x')
        saved = {p.stem for p in (self.home / 'days').glob('*.json')}

        def choose(d):
            w.destroy()
            self.change_day(d.isoformat())

        def move(offset):
            d = month[0]
            month[0] = (
                (d.replace(day=28) + timedelta(days=4)).replace(day=1)
                if offset > 0
                else (d - timedelta(days=1)).replace(day=1)
            )
            render()

        ink = self.colors['ink']
        ttk.Button(
            header, image=self.icon('back', 18, ink), style='Icon.TButton', command=lambda: move(-1)
        ).pack(side='left')
        ttk.Button(header, image=self._forward_icon(), style='Icon.TButton', command=lambda: move(1)).pack(
            side='right'
        )
        label = ttk.Label(header, style='Section.TLabel', anchor='center')
        label.pack(side='left', expand=True, fill='x')

        def render():
            for child in grid.winfo_children():
                child.destroy()
            d = month[0]
            label.configure(text=f'{MONTHS[d.month - 1]} de {d.year}')
            for i, day in enumerate(('seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom')):
                ttk.Label(grid, text=day, anchor='center', style='Small.TLabel').grid(
                    row=0, column=i, sticky='ew', pady=px(4)
                )
                grid.columnconfigure(i, weight=1, uniform='day')
            for r, week in enumerate(calendar.Calendar().monthdatescalendar(d.year, d.month), 1):
                for c, day in enumerate(week):
                    if day.month != d.month:
                        continue
                    has_history = day.isoformat() in saved
                    style = (
                        'Primary.TButton' if day == current else 'TButton' if has_history else 'Ghost.TButton'
                    )
                    ttk.Button(
                        grid, text=str(day.day), width=3, style=style, command=lambda day=day: choose(day)
                    ).grid(row=r, column=c, padx=px(2), pady=px(2), sticky='ew')

        render()
        ttk.Label(frame, text='Dias com fundo rosado têm receitas salvas.', style='Small.TLabel').pack(
            anchor='w', pady=(px(12), px(10))
        )
        ttk.Button(frame, text='Hoje', style='Primary.TButton', command=lambda: choose(date.today())).pack(
            fill='x'
        )
        w.bind('<Escape>', lambda e: w.destroy())
        safe_grab(w)

    def search_window(self):
        """Procurar receitas: this week's recipes, or any day's by name, channel or ingredient."""
        if self.busy:
            return
        if getattr(self, 'search_dialog', None) and self.search_dialog.winfo_exists():
            self.search_dialog.lift()
            return
        px = self.px
        w = tk.Toplevel(self.root)
        self.search_dialog = w
        fade_in(self, w)
        w.title('Procurar receitas')
        w.transient(self.root)
        w.configure(bg=self.colors['bg'])
        w.geometry(f'{px(620)}x{px(520)}')
        frame = ttk.Frame(w, padding=self.space('xl'))
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Procurar receitas', style='Title.TLabel').pack(anchor='w')
        ttk.Label(
            frame,
            text='Escreva parte do nome, do canal ou de um ingrediente. Em branco, mostra as receitas desta semana.',
            style='Sub.TLabel',
            wraplength=px(560),
            justify='left',
        ).pack(anchor='w', pady=(0, px(10)))
        query = tk.StringVar(master=w)
        entry = ttk.Entry(frame, textvariable=query)
        entry.pack(fill='x')
        # A hint inside the empty box (ttk entries have no placeholder of their own).
        hint = tk.Label(
            entry,
            text='Ex.: frango, chocolate',
            bg=self.colors['field'],
            fg=self.colors['muted'],
            font=self.bodyfont,
            cursor='xterm',
        )
        hint.bind('<Button-1>', lambda e: entry.focus_set())

        def show_hint(*_):
            if query.get():
                hint.place_forget()
            else:
                hint.place(x=px(10), rely=0.5, anchor='w')

        query.trace_add('write', show_hint)
        show_hint()
        self.search_hint = hint
        info = tk.StringVar(master=w)
        ttk.Label(frame, textvariable=info, style='Small.TLabel').pack(anchor='w', pady=(px(8), px(4)))
        box = self.card(frame, 'Field.TFrame', padding=4)
        box.pack(fill='both', expand=True)
        c = self.colors
        results = tk.Listbox(
            box,
            activestyle='none',
            font=self.bodyfont,
            bg=c['field'],
            fg=c['ink'],
            selectbackground=c['select'],
            selectforeground=c['ink'],
            highlightthickness=0,
            borderwidth=0,
        )
        bar = ttk.Scrollbar(box, command=results.yview, style='Field.Vertical.TScrollbar')
        bar.pack(side='right', fill='y')
        results.configure(yscrollcommand=bar.set)
        results.pack(side='left', fill='both', expand=True)
        found = []
        job = [None]
        token = [0]

        def refresh(initial=False):
            job[0] = None
            text = query.get()
            if initial:  # this week only: a few small summaries, shown at once
                show(text, search_days(self.home, text), None)
                return
            token[0] += 1
            mine = token[0]
            info.set('Procurando…')
            # Searching years of history happens away from the window, so typing never stutters.
            run_in_background(
                self,
                lambda: search_days(self.home, text),
                lambda result, error: show(text, result or [], error) if mine == token[0] else None,
            )

        def show(text, result, error):
            if not w.winfo_exists():
                return
            found[:] = result
            results.delete(0, 'end')
            for iso, row in found:
                day = date.fromisoformat(iso).strftime('%d/%m')
                name = recipe_title(row.get('name') or row.get('video_title') or '') or 'Receita sem nome'
                channel = f' · {row["channel"]}' if row.get('channel') else ''
                done = '  ✓ documento criado' if row.get('file') else ''
                results.insert('end', f'{day}   {name}{channel}{done}')
            n = len(found)
            if text.strip():
                info.set(
                    f'{n} receita{"s" if n != 1 else ""} encontrada{"s" if n != 1 else ""}'
                    if n
                    else 'Nada encontrado.'
                )
            else:
                info.set(f'Receitas desta semana: {n}' if n else 'Nenhuma receita nesta semana ainda.')
            if found:
                results.selection_set(0)

        def changed(*_):
            if job[0] is not None:
                w.after_cancel(job[0])
            job[0] = w.after(250, refresh)

        def open_selected(_event=None):
            sel = results.curselection()
            if not sel:
                return
            iso, row = found[sel[0]]
            w.destroy()
            if iso != self.iso:
                self.change_day(iso)
            if self.get(row['id']):
                self.select_row(row['id'])

        query.trace_add('write', changed)
        results.bind('<Double-Button-1>', open_selected)
        results.bind('<Return>', open_selected)
        entry.bind('<Return>', open_selected)
        entry.bind('<Down>', lambda e: (results.focus_set(), 'break')[1])
        buttons = ttk.Frame(frame)
        buttons.pack(fill='x', pady=(px(12), 0))
        ttk.Button(buttons, text='Abrir receita', style='Primary.TButton', command=open_selected).pack(
            side='right'
        )
        ttk.Button(buttons, text='Fechar', style='Ghost.TButton', command=w.destroy).pack(
            side='right', padx=(0, px(8))
        )
        w.bind('<Escape>', lambda e: w.destroy())
        self.search_results = results
        self.search_query = query
        self.search_open = open_selected
        refresh(initial=True)
        entry.focus_set()

    def help(self):
        if getattr(self, 'guide_dialog', None) and self.guide_dialog.winfo_exists():
            self.guide_dialog.lift()
            return
        px = self.px
        w = tk.Toplevel(self.root)
        self.guide_dialog = w
        fade_in(self, w)
        w.title('Como usar o Esquematizador')
        w.transient(self.root)
        w.configure(bg=self.colors['bg'])
        w.geometry(
            f'{min(px(720), self.root.winfo_screenwidth() - 60)}x{min(px(560), self.root.winfo_screenheight() - 80)}'
        )
        w.minsize(px(460), px(360))
        frame = ttk.Frame(w, padding=self.space('xl'))
        frame.pack(fill='both', expand=True)
        position = [0]
        progress = tk.StringVar()
        title = tk.StringVar()
        ttk.Label(frame, textvariable=progress, style='Small.TLabel').pack(anchor='w')
        ttk.Label(frame, textvariable=title, style='Title.TLabel').pack(anchor='w', pady=(px(2), px(14)))
        bottom = ttk.Frame(frame)
        bottom.pack(side='bottom', fill='x', pady=(px(16), 0))
        body = self.card(frame, 'Card.TFrame')
        body.pack(fill='both', expand=True)
        text = self.textbox(body, readonly=True)

        def show():
            i = position[0]
            progress.set(f'Passo {i + 1} de {len(GUIDE)}')
            title.set(GUIDE[i][0])
            text.configure(state='normal')
            text.delete('1.0', 'end')
            text.insert('1.0', GUIDE[i][1])
            text.configure(state='disabled')
            text.yview_moveto(0)
            prev.configure(state='normal' if i else 'disabled')
            nxt.configure(text='Concluir' if i == len(GUIDE) - 1 else 'Próximo')

        def move(d):
            if position[0] + d == len(GUIDE):
                w.destroy()
                return
            position[0] = max(0, position[0] + d)
            show()

        prev = ttk.Button(bottom, text='Voltar', style='Ghost.TButton', command=lambda: move(-1))
        prev.pack(side='left')
        ttk.Button(
            bottom, text='Rever o guia de boas-vindas', style='Ghost.TButton', command=self.onboarding
        ).pack(side='left')
        ttk.Button(bottom, text='Sobre', style='Ghost.TButton', command=self.about).pack(side='left')
        nxt = ttk.Button(bottom, text='Próximo', style='Primary.TButton', command=lambda: move(1))
        nxt.pack(side='right')
        show()
        w.bind('<Escape>', lambda e: w.destroy())
        w.bind('<Right>', lambda e: move(1))
        w.bind('<Left>', lambda e: move(-1))

    def about(self):
        """A calm credits window: what the app is, its version, and who made it."""
        if getattr(self, 'about_dialog', None) and self.about_dialog.winfo_exists():
            self.about_dialog.lift()
            return
        from receitas import __version__

        px = self.px
        w = tk.Toplevel(self.root)
        self.about_dialog = w
        fade_in(self, w)
        w.title('Sobre o Esquematizador')
        w.transient(self.root)
        w.resizable(False, False)
        w.configure(bg=self.colors['bg'])
        frame = ttk.Frame(w, padding=(self.space('xxl'), self.space('xl')))
        frame.pack(fill='both', expand=True)
        if getattr(self, 'app_icon', None):
            self.about_icon = self.app_icon.subsample(3, 3)
            ttk.Label(frame, image=self.about_icon).pack(pady=(0, px(10)))
        ttk.Label(frame, text='Esquematizador de Receitas', style='Title.TLabel').pack()
        ttk.Label(frame, text=f'Versão {__version__}', style='Sub.TLabel').pack(pady=(px(2), px(16)))
        ttk.Label(
            frame,
            text='Do e-mail com os links ao documento pronto para editar,\ncom a sua conferência em cada passo.',
            justify='center',
        ).pack()
        ttk.Label(
            frame,
            text='Seus ajustes e chaves ficam somente neste computador.',
            style='Sub.TLabel',
            justify='center',
        ).pack(pady=(px(8), px(12)))
        ttk.Label(frame, text=AI_NOTICE, style='Sub.TLabel', justify='center', wraplength=px(420)).pack(
            pady=(0, px(20))
        )
        ttk.Separator(frame).pack(fill='x', pady=(0, px(16)))
        ttk.Label(frame, text=CREDIT, style='Credit.TLabel').pack()
        ttk.Button(frame, text='Fechar', style='Primary.TButton', command=w.destroy).pack(pady=(px(22), 0))
        w.bind('<Escape>', lambda e: w.destroy())
        w.bind('<Return>', lambda e: w.destroy())
        w.focus_set()

    def animate(self):
        # Smooth progress and a turning spinner while busy; cheap when idle.
        if getattr(self, 'closed', False):
            return
        if self.busy:
            self.animation_phase = (self.animation_phase + 1) % 12
            reduced = self.settings.get('reduce_motion', False)
            self.progress_icon.turn(still=reduced)
            if self.completed_count or reduced:
                self.progress.stop_shimmer()
            else:
                self.progress.shimmer()  # a soft light on the empty bar until the first recipe is done
            current = float(self.progress['value'])
            target = self.completed_count
            if current < target:
                self.progress['value'] = (
                    target if reduced or target - current < 0.04 else current + (target - current) * 0.34
                )
        # Nothing to animate while idle: stop the timer (start() wakes it up again).
        self.anim_id = self.root.after(70, self.animate) if self.busy else None

    def kick_animation(self):
        if getattr(self, 'anim_id', None) is None and not getattr(self, 'closed', False):
            self.anim_id = self.root.after(70, self.animate)
