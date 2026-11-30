"""Calendar, guide, about/credits and onboarding dialogs, plus the activity animation."""

import calendar
import tkinter as tk
from datetime import date, timedelta
from tkinter import messagebox, ttk

from receitas.storage.files import atomic_json, day_name
from receitas.storage.recovery import diagnostic
from receitas.ui.wizard import SetupWizard

MONTHS = 'Janeiro Fevereiro Março Abril Maio Junho Julho Agosto Setembro Outubro Novembro Dezembro'.split()


GUIDE = [
    (
        '1. Escolha o dia',
        'Abra a data no topo da janela. Use as setas para mudar de mês e clique no dia desejado. O botão Hoje volta à data atual. Os dias com receitas salvas são marcados com um ponto.\n\nA pasta dos documentos terá o formato DD-MM-AA. Cada dia tem sua própria lista de receitas.',
    ),
    (
        '2. Cole o e-mail',
        'Abra o e-mail que recebeu com os links. Selecione o texto e copie (Ctrl+C). No aplicativo, clique em Colar e-mail. Você também pode colar diretamente no campo (Ctrl+V).\n\nNão é necessário separar os links: o aplicativo identifica os vídeos e ignora links repetidos. Para limpar a lista, use Limpar lista. Os documentos existentes não são apagados.',
    ),
    (
        '3. Busque os ingredientes',
        'Clique no botão principal: Buscar ingredientes ou Gerar receitas, conforme o modo escolhido. Vários vídeos são processados ao mesmo tempo. Você pode selecionar receitas e ler os resultados que já chegaram.\n\nSe precisar interromper, clique em Pausar. As solicitações já iniciadas terminam; depois, clique no botão principal para retomar.',
    ),
    (
        '4. Confira lado a lado',
        'Escolha uma receita na lista à esquerda. No painel central está a descrição original; as linhas selecionadas pela IA ficam destacadas. No painel direito estão os ingredientes editáveis.\n\nCompare as quantidades e os nomes. A lista fica em letras minúsculas. A ordem pode estar embaralhada; partes distintas exigem conferência. Use Abrir vídeo no YouTube, abaixo da lista, se a descrição estiver incompleta. Se necessário, corrija a lista e clique em Conferi e aprovo. O aplicativo avança para a próxima pendência.\n\nO modelo revisor compara a primeira lista com a descrição original. Correções, traduções por glossário e dúvidas exigem conferência. Mesmo duas leituras podem errar. Se não houver lista na descrição, o aplicativo tenta usar a transcrição em português do vídeo. Essa fonte sempre exige conferência.',
    ),
    (
        '5. Gere e abra os documentos',
        'No modo de revisão, clique em Gerar aprovadas depois de conferir as receitas. No modo automático, o aplicativo gera os documentos assim que termina a busca.\n\nSe houver dúvida, o documento automático contém CONFERIR LISTA: antes dos ingredientes. Para corrigir pelo aplicativo, selecione a receita, edite os ingredientes e clique em Atualizar documento. Confirme a ação e feche o Word. Somente a lista de ingredientes será substituída e uma cópia de segurança será criada. Se a lista já mudou no Word, o aplicativo não substitui o arquivo: copie a correção manualmente. A versão online do Drive API precisa ser atualizada manualmente.\n\nUse Abrir documento ou dê dois cliques na receita para abrir o Word. Mais opções → Abrir pasta de documentos mostra todos os arquivos do dia.',
    ),
    (
        '6. Google Drive e histórico',
        'Se o Drive estiver configurado, o aplicativo envia os arquivos automaticamente, ou você pode usar Mais opções → Enviar ao Drive. No modo de pasta sincronizada, o programa copia os arquivos; o Google Drive para computador é responsável pelo envio à nuvem.\n\nPara recuperar um dia anterior, clique na data do topo. Se limpou a lista por engano, use Mais opções → Restaurar última lista limpa. O histórico é salvo no computador.',
    ),
    (
        '7. Ajustes e problemas',
        'Em Configurações → Aparência, ajuste o tema claro ou escuro, o tamanho do texto, o alto contraste e a redução de movimento. Em Configurações → IA e revisão, uma pessoa responsável pode ajustar modelos, velocidade e verificação. As chaves ficam em Avançado. O nome de quem escreve as receitas fica em Rotina; o perfil de divulgação fica em Documentos.\n\nSe uma receita falhar, selecione-a e use Mais opções → Refazer extração. Se muitas falharem por limite da API, reduza o número de receitas simultâneas.\n\nAtalhos: Ctrl+Enter inicia a busca; Ctrl+S salva alterações; F1 abre este guia. O botão Diagnostico.bat, na pasta do programa, ajuda a investigar erros de abertura.',
    ),
]


class Extras:
    def offer_onboarding(self, first):
        marker = self.home / 'onboarding.json'
        if marker.exists():
            return
        try:
            atomic_json(marker, {'offered': bool(first)})
        except OSError as exc:
            diagnostic(self.home, exc, 'introdução')
            self.status.set('Não foi possível registrar a introdução. Confira a pasta de dados.')
            return
        if first:
            self.root.after(250, lambda: self.onboarding(first=True))

    def onboarding(self, first=False, start=0):
        if self.busy:
            messagebox.showinfo('Introdução', 'Aguarde a etapa atual terminar para configurar o aplicativo.')
            return
        if getattr(self, 'intro_dialog', None) and self.intro_dialog.winfo_exists():
            self.intro_dialog.lift()
            return
        if getattr(self, 'settings_dialog', None) and self.settings_dialog.winfo_exists():
            self.settings_dialog.lift()
            return

        SetupWizard(self, first=first, start=start)

    def calendar_window(self):
        if self.busy:
            return
        if getattr(self, 'calendar_dialog', None) and self.calendar_dialog.winfo_exists():
            self.calendar_dialog.lift()
            return
        w = tk.Toplevel(self.root)
        self.calendar_dialog = w
        w.title('Escolher data')
        w.transient(self.root)
        w.resizable(False, False)
        w.grab_set()
        frame = ttk.Frame(w, padding=16)
        frame.pack(fill='both', expand=True)
        current = date.fromisoformat(self.iso)
        month = [current.replace(day=1)]
        header = ttk.Frame(frame)
        header.pack(fill='x', pady=(0, 8))
        label = ttk.Label(header, style='Section.TLabel')
        label.pack(side='left', expand=True)
        grid = ttk.Frame(frame)
        grid.pack(fill='x')
        saved = {p.stem for p in (self.home / 'days').glob('*.json')}

        def choose(d):
            w.destroy()
            self.dayvar.set(day_name(d.isoformat()))
            self.change_day(d.isoformat())

        def move(offset):
            d = month[0]
            month[0] = (
                (d.replace(day=28) + timedelta(days=4)).replace(day=1)
                if offset > 0
                else (d - timedelta(days=1)).replace(day=1)
            )
            render()

        ttk.Button(header, text='‹', width=3, command=lambda: move(-1)).pack(side='left')
        ttk.Button(header, text='›', width=3, command=lambda: move(1)).pack(side='right')

        def render():
            for child in grid.winfo_children():
                child.destroy()
            d = month[0]
            label.configure(text=f'{MONTHS[d.month - 1]} de {d.year}')
            for i, day in enumerate(('Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom')):
                ttk.Label(grid, text=day, anchor='center', style='Sub.TLabel').grid(
                    row=0, column=i, sticky='ew', pady=4
                )
                grid.columnconfigure(i, weight=1)
            for r, week in enumerate(calendar.Calendar().monthdatescalendar(d.year, d.month), 1):
                for c, day in enumerate(week):
                    if day.month != d.month:
                        continue
                    text = str(day.day) + (' •' if day.isoformat() in saved else '')
                    ttk.Button(
                        grid,
                        text=text,
                        width=4,
                        style='Primary.TButton' if day == current else 'TButton',
                        command=lambda day=day: choose(day),
                    ).grid(row=r, column=c, padx=2, pady=2, sticky='ew')

        render()
        ttk.Label(frame, text='• Dia com histórico salvo', style='Sub.TLabel').pack(anchor='w', pady=8)
        ttk.Button(frame, text='Hoje', style='Primary.TButton', command=lambda: choose(date.today())).pack(
            fill='x'
        )
        w.bind('<Escape>', lambda e: w.destroy())

    def help(self):
        if getattr(self, 'guide_dialog', None) and self.guide_dialog.winfo_exists():
            self.guide_dialog.lift()
            return
        w = tk.Toplevel(self.root)
        self.guide_dialog = w
        w.title('Como usar o Esquematizador')
        w.transient(self.root)
        w.geometry(
            f'{min(740, self.root.winfo_screenwidth() - 60)}x{min(540, self.root.winfo_screenheight() - 80)}'
        )
        w.minsize(450, 330)
        frame = ttk.Frame(w, padding=20)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Seu guia de receitas', style='Title.TLabel').pack(anchor='w')
        position = [0]
        progress = tk.StringVar()
        title = tk.StringVar()
        ttk.Label(frame, textvariable=progress, style='Sub.TLabel').pack(anchor='w', pady=4)
        ttk.Label(frame, textvariable=title, style='Section.TLabel').pack(anchor='w', pady=(6, 10))
        bottom = ttk.Frame(frame)
        bottom.pack(side='bottom', fill='x', pady=(12, 0))
        body = ttk.Frame(frame)
        body.pack(fill='both', expand=True)
        text = self.textbox(body)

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
            nxt.configure(text='Concluir' if i == len(GUIDE) - 1 else 'Próximo passo ›')

        def move(d):
            if position[0] + d == len(GUIDE):
                w.destroy()
                return
            position[0] = max(0, position[0] + d)
            show()

        prev = ttk.Button(bottom, text='‹ Voltar', command=lambda: move(-1))
        prev.pack(side='left')
        ttk.Button(bottom, text='Introdução guiada', command=self.onboarding).pack(side='left', padx=6)
        ttk.Button(bottom, text='Sobre', command=self.about).pack(side='left')
        nxt = ttk.Button(bottom, text='Próximo passo ›', style='Primary.TButton', command=lambda: move(1))
        nxt.pack(side='right')
        show()
        w.bind('<Escape>', lambda e: w.destroy())

    def about(self):
        """A calm credits window: what the app is, its version, and who made it."""
        if getattr(self, 'about_dialog', None) and self.about_dialog.winfo_exists():
            self.about_dialog.lift()
            return
        from receitas import __version__

        w = tk.Toplevel(self.root)
        self.about_dialog = w
        w.title('Sobre o Esquematizador')
        w.transient(self.root)
        w.resizable(False, False)
        frame = ttk.Frame(w, padding=(36, 28))
        frame.pack(fill='both', expand=True)
        if getattr(self, 'app_icon', None):
            self.about_icon = self.app_icon.subsample(3, 3)
            ttk.Label(frame, image=self.about_icon).pack(pady=(0, 10))
        ttk.Label(frame, text='Esquematizador de Receitas', style='Title.TLabel').pack()
        ttk.Label(frame, text=f'Versão {__version__}', style='Sub.TLabel').pack(pady=(2, 16))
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
        ).pack(pady=(8, 20))
        ttk.Separator(frame).pack(fill='x', pady=(0, 16))
        ttk.Label(frame, text='Criado com ❤ por Elly', style='Credit.TLabel').pack()
        ttk.Button(frame, text='Fechar', style='Primary.TButton', command=w.destroy).pack(pady=(22, 0))
        w.bind('<Escape>', lambda e: w.destroy())
        w.bind('<Return>', lambda e: w.destroy())
        w.focus_set()

    def animate(self):
        # Small progress interpolation plus an activity indicator; no expensive redraws.
        if self.busy:
            self.animation_phase = (self.animation_phase + 1) % 20
            reduced = self.settings.get('reduce_motion', False)
            text = 'Em andamento' if reduced else 'Em andamento' + '.' * (self.animation_phase // 5)
            if self.activity.get() != text:
                self.activity.set(text)
            current = float(self.progress['value'])
            target = self.completed_count
            if current < target:
                self.progress['value'] = (
                    target if reduced or target - current < 0.04 else current + (target - current) * 0.34
                )
        elif self.activity.get():
            self.activity.set('')
        self.anim_id = self.root.after(60 if self.busy else 250, self.animate)
