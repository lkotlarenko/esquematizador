"""Como montar e editar seus modelos: a calm, five-step tour inside the template editor.

Each step outlines the real control it talks about and shows a small card next to it with
"Voltar" / "Próximo". It never blocks the editor: she can click around while it is open.
The first time the editor opens, the tour is offered by itself, with "Não mostrar novamente".
"""

import tkinter as tk
from tkinter import ttk
from typing import Any

TITLE = 'Como montar e editar seus modelos'

STEPS = (
    (
        'templates',
        'Escolha ou duplique um modelo',
        'Aqui você escolhe o modelo. O Modelo Padrão vem com o programa e não muda: clique em '
        '"Duplicar" para fazer uma cópia sua e mexer à vontade.\n\n'
        'Quando gostar do resultado, clique em "Usar este modelo". Os próximos documentos saem com ele.',
    ),
    (
        'sections',
        'As partes do documento',
        'Cada linha é uma parte do documento, de cima para baixo, como vai sair no Word.\n\n'
        'Para mudar a ordem, clique numa parte e use "Subir" ou "Descer" (ou arraste pelos pontinhos ⋮⋮). '
        '"+ Adicionar" cria uma parte nova e "Remover" tira a parte escolhida.',
    ),
    (
        'text',
        'O texto e as informações automáticas',
        'Na aba "Texto" você escreve o que vai em cada parte. Os botões como "Nome da receita", "Canal" e '
        '"Ingredientes" colocam a informação certa sozinhos, em cada receita. "Seu nome" usa o nome que está em '
        'Configurações → Aparência.\n\n'
        'Para mudar as letras de um pedaço, selecione o pedaço e clique em "MAIÚSCULAS" ou "minúsculas".',
    ),
    (
        'look',
        'Letra, tamanho e cores',
        'Na aba "Aparência" você escolhe a letra, o tamanho, a cor, o negrito e o alinhamento da parte '
        'escolhida à esquerda. Cada parte pode ter o seu jeito.',
    ),
    (
        'preview',
        'Confira o resultado',
        'A prévia mostra uma receita de exemplo com as suas mudanças, na hora.\n\n'
        'Quer ver como fica de verdade? Clique em "Ver no Word" para abrir uma amostra. '
        'As mudanças são guardadas sozinhas.',
    ),
)


class Tutorial:
    """The step-by-step tour of the template editor (highlights one area at a time)."""

    def __init__(self, editor: Any, first: Any = False) -> None:
        self.editor = editor
        self.app = editor.app
        self.window = editor.window
        self.first = first
        self.index = 0
        self.closed = False
        c, px = self.app.colors, self.app.px
        self.ring = [tk.Frame(self.window, bg=c['accent']) for _ in range(4)]
        self.card = self.app.card(self.window, 'Card.TFrame', padding=16)
        self.card.configure(style='CardSelected.TFrame')
        self.counter = ttk.Label(self.card, style='CardSmall.TLabel', justify='left')
        self.counter.pack(anchor='w', fill='x')
        self.title = ttk.Label(self.card, style='CardTitle.TLabel', justify='left')
        self.title.pack(anchor='w', pady=(px(6), px(4)))
        self.text = ttk.Label(self.card, style='Card.TLabel', justify='left')
        self.text.pack(anchor='w', fill='x')
        self.never = tk.BooleanVar(master=self.window, value=False)
        self.never_box = ttk.Checkbutton(
            self.card, text='Não mostrar novamente', variable=self.never, style='Card.TCheckbutton'
        )
        if first:
            self.never_box.pack(anchor='w', pady=(px(10), 0))
        buttons = ttk.Frame(self.card, style='Surface.TFrame')
        buttons.pack(fill='x', pady=(px(12), 0))
        self.next_button = ttk.Button(buttons, style='CardPrimary.TButton', command=self.next)
        self.next_button.pack(side='right')
        self.back_button = ttk.Button(buttons, text='Voltar', style='CardGhost.TButton', command=self.back)
        self.back_button.pack(side='right', padx=(0, px(8)))
        self.close_button = ttk.Button(buttons, text='Fechar', style='CardChip.TButton', command=self.close)
        self.close_button.pack(side='left')
        self.window.bind('<Configure>', self._moved, add='+')
        self.show()

    # --- steps ------------------------------------------------------------------------
    def target(self, key: Any) -> Any:
        e = self.editor
        if key == 'templates':
            return e.templates_card
        if key == 'sections':
            return e.sections_card
        if key == 'text':
            e.tabs.select(e.text_page)
            return e.tabs_card
        if key == 'look':
            e.tabs.select(e.look_page)
            return e.tabs_card
        e.show_preview()
        return e.preview_side if e.wide else e.tabs_card

    def show(self) -> None:
        if self.closed:
            return
        key, title, text = STEPS[self.index]
        self.widget = self.target(key)
        self.counter.configure(text=f'{TITLE} · passo {self.index + 1} de {len(STEPS)}')
        self.title.configure(text=title)
        self.text.configure(text=text)
        last = self.index == len(STEPS) - 1
        self.next_button.configure(text='Concluir' if last else 'Próximo')
        self.back_button.configure(state='normal' if self.index else 'disabled')
        self.window.update_idletasks()
        self.place()
        self.next_button.focus_set()

    def place(self) -> None:
        """Outline the control and put the card beside it, inside the window."""
        if self.closed or not self.widget.winfo_exists():
            return
        px = self.app.px
        win_x, win_y = self.window.winfo_rootx(), self.window.winfo_rooty()
        x = self.widget.winfo_rootx() - win_x
        y = self.widget.winfo_rooty() - win_y
        w, h = self.widget.winfo_width(), self.widget.winfo_height()
        t = px(3)
        for frame, (fx, fy, fw, fh) in zip(
            self.ring,
            ((x - t, y - t, w + 2 * t, t), (x - t, y + h, w + 2 * t, t), (x - t, y, t, h), (x + w, y, t, h)),
            strict=True,
        ):
            frame.place(x=fx, y=fy, width=fw, height=fh)
            frame.lift()
        win_w, win_h = self.window.winfo_width(), self.window.winfo_height()
        card_w = min(px(400), win_w - px(32))
        self.text.configure(wraplength=card_w - px(36))
        self.title.configure(wraplength=card_w - px(36))
        self.counter.configure(wraplength=card_w - px(36))
        self.card.place(x=0, y=0, width=card_w)
        self.card.lift()
        self.window.update_idletasks()
        card_h = self.card.winfo_reqheight()
        gap = px(14)
        # Right of the control, else left of it, else below/above; always inside the window.
        if x + w + gap + card_w <= win_w - px(8):
            cx, cy = x + w + gap, y
        elif x - gap - card_w >= px(8):
            cx, cy = x - gap - card_w, y
        elif y + h + gap + card_h <= win_h - px(8):
            cx, cy = x, y + h + gap
        else:
            cx, cy = x, y - gap - card_h
        cx = max(px(8), min(cx, win_w - card_w - px(8)))
        cy = max(px(8), min(cy, win_h - card_h - px(8)))
        self.card.place(x=cx, y=cy, width=card_w)

    def restyle(self) -> None:
        for frame in self.ring:
            frame.configure(bg=self.app.colors['accent'])

    def _moved(self, event: Any) -> None:
        if event.widget is self.window and not self.closed:
            self.window.after_idle(self.place)

    def next(self) -> None:
        if self.index >= len(STEPS) - 1:
            self.close(finished=True)
            return
        self.index += 1
        self.show()

    def back(self) -> None:
        if self.index:
            self.index -= 1
            self.show()

    def close(self, finished: Any = False) -> None:
        if self.closed:
            return
        self.closed = True
        for widget in (*self.ring, self.card):
            if widget.winfo_exists():
                widget.destroy()
        if self.editor.window.winfo_exists():
            self.editor.tabs.select(self.editor.text_page)
        if finished or self.never.get():
            self.app.settings['template_tutorial_seen'] = True
            try:
                self.app.store.save(self.app.settings, self.app.local_keys)
            except OSError:
                pass
        self.editor.tutorial = None
