"""Como montar e editar seus modelos: a calm, five-step tour inside the template editor.

Each step outlines the real control it talks about and shows a small card next to it with
"Voltar" / "Próximo". It never blocks the editor: she can click around while it is open.
The first time the editor opens, the tour is offered by itself, with "Não mostrar novamente".
"""

import tkinter as tk
from contextlib import nullcontext
from tkinter import ttk
from typing import Any

from receitas.ui.redraw import batched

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
        '"+ Adicionar" cria uma parte nova, "Duplicar parte" faz uma cópia logo abaixo e "Remover" tira a '
        'parte escolhida.',
    ),
    (
        'text',
        'O texto e as informações automáticas',
        'Na aba "Texto" você escreve o que vai em cada parte. Os botões como "Nome da receita", "Canal" e '
        '"Ingredientes" são as palavras mágicas: colocam a informação certa sozinhos, em cada receita. '
        '"Seu nome" usa o nome que está em Configurações → Aparência.\n\n'
        'Para mudar as letras de um pedaço, selecione o pedaço e clique em "MAIÚSCULAS" ou "minúsculas".',
    ),
    (
        'look',
        'Letra, tamanho e cores',
        'Na aba "Aparência" você escolhe a letra, o tamanho, o negrito e o alinhamento da parte escolhida '
        'à esquerda. Cada parte pode ter o seu jeito.\n\n'
        'Para a cor, clique num quadradinho (o nome da cor aparece ao lado) ou em "Outra cor…". '
        '"Linha fina depois desta parte" coloca um traço discreto embaixo dela.',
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
        self.never = tk.BooleanVar(master=self.window, value=False)
        # The outline: four straight sides and four rounded corners (small canvases), a little
        # outside the control, so it follows the rounded cards instead of cutting their corners.
        self.ring = [tk.Frame(self.window, bg=self.app.colors['accent']) for _ in range(4)]
        self.corners = [
            tk.Canvas(self.window, highlightthickness=0, borderwidth=0, bg=self.app.colors['bg'])
            for _ in range(4)
        ]
        self.card: Any = None
        self.never_box: Any = None  # "Não mostrar novamente", only when the tour offers itself
        self._job: str | None = None  # a move waiting for an idle moment (the window is being resized)
        self.window.bind('<Configure>', self._moved, add='+')
        self.show()

    def _build_card(self, width: int) -> Any:
        """The card of the step being shown: complete, and measured, before it is put anywhere."""
        px = self.app.px
        _, title, text = STEPS[self.index]
        last = self.index == len(STEPS) - 1
        wrap = width - px(36)
        card = self.app.card(self.window, 'CardSelected.TFrame', padding=16)
        self.counter = ttk.Label(
            card,
            text=f'{TITLE} · passo {self.index + 1} de {len(STEPS)}',
            style='CardSmall.TLabel',
            justify='left',
            wraplength=wrap,
        )
        self.counter.pack(anchor='w', fill='x')
        self.title = ttk.Label(card, text=title, style='CardTitle.TLabel', justify='left', wraplength=wrap)
        self.title.pack(anchor='w', pady=(px(6), px(4)))
        self.text = ttk.Label(card, text=text, style='Card.TLabel', justify='left', wraplength=wrap)
        self.text.pack(anchor='w', fill='x')
        if self.first:
            self.never_box = ttk.Checkbutton(
                card, text='Não mostrar novamente', variable=self.never, style='Card.TCheckbutton'
            )
            self.never_box.pack(anchor='w', pady=(px(10), 0))
        buttons = ttk.Frame(card, style='Surface.TFrame')
        buttons.pack(fill='x', pady=(px(12), 0))
        self.next_button = ttk.Button(
            buttons, text='Concluir' if last else 'Próximo', style='CardPrimary.TButton', command=self.next
        )
        self.next_button.pack(side='right')
        self.back_button = ttk.Button(
            buttons,
            text='Voltar',
            style='CardGhost.TButton',
            command=self.back,
            state='normal' if self.index else 'disabled',
        )
        self.back_button.pack(side='right', padx=(0, px(8)))
        self.close_button = ttk.Button(buttons, text='Fechar', style='CardChip.TButton', command=self.close)
        buttons.update_idletasks()
        needed = sum(b.winfo_reqwidth() for b in (self.next_button, self.back_button, self.close_button))
        if needed + px(24) > wrap + px(4):
            # Large text on a narrow card: "Fechar" goes on its own line instead of being cut off.
            self.close_button.destroy()
            self.close_button = ttk.Button(card, text='Fechar', style='CardChip.TButton', command=self.close)
            self.close_button.pack(anchor='w', pady=(px(8), 0))
        else:
            self.close_button.pack(side='left')
        return card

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
        """This step: its control outlined and its card beside it.

        The card used to be put in the corner of the window first, to see how tall it was, and it
        was really painted there. Now it is built and measured out of sight, and appears once, in
        its place; the card of the step before goes away at that same moment.
        """
        if self.closed:
            return
        previous, self.card = self.card, self._build_card(self._card_width())
        key = STEPS[self.index][0]
        tab = {'text': self.editor.text_page, 'look': self.editor.look_page}.get(key)
        # Another tab: it and the card change together, in one repaint on Windows.
        with batched(self.window) if tab and self.editor.tabs.select() != str(tab) else nullcontext():
            self.widget = self.target(key)
            self.window.update_idletasks()  # the tab just chosen, and how tall the new card is
            self.place()
            if previous is not None:
                previous.destroy()
        self.next_button.focus_set()

    def _card_width(self) -> int:
        px = self.app.px
        return min(px(400), self.window.winfo_width() - px(32))

    def place(self) -> None:
        """Outline the control and put the card beside it, inside the window."""
        self._job = None
        if self.closed or not self.widget.winfo_exists():
            return
        px = self.app.px
        win_x, win_y = self.window.winfo_rootx(), self.window.winfo_rooty()
        x = self.widget.winfo_rootx() - win_x
        y = self.widget.winfo_rooty() - win_y
        w, h = self.widget.winfo_width(), self.widget.winfo_height()
        self._outline(x, y, w, h)
        win_w, win_h = self.window.winfo_width(), self.window.winfo_height()
        card_w, card_h = self._card_width(), self.card.winfo_reqheight()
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
        self.card.lift()

    def _outline(self, x: int, y: int, w: int, h: int) -> None:
        """A rounded ring around the box (x, y, w, h), a few pixels outside it."""
        px = self.app.px
        t, gap = max(2, px(2.5)), px(3)
        x0, y0, x1, y1 = x - gap - t, y - gap - t, x + w + gap + t, y + h + gap + t
        r = min(px(14), (x1 - x0) // 2, (y1 - y0) // 2)
        sides = (
            (x0 + r, y0, x1 - x0 - 2 * r, t),
            (x0 + r, y1 - t, x1 - x0 - 2 * r, t),
            (x0, y0 + r, t, y1 - y0 - 2 * r),
            (x1 - t, y0 + r, t, y1 - y0 - 2 * r),
        )
        for frame, (fx, fy, fw, fh) in zip(self.ring, sides, strict=True):
            frame.place(x=fx, y=fy, width=max(1, fw), height=max(1, fh))
            frame.lift()
        accent, bg = self.app.colors['accent'], self.app.colors['bg']
        spots = ((x0, y0, 90), (x1 - r, y0, 0), (x0, y1 - r, 180), (x1 - r, y1 - r, 270))
        for corner, (cx, cy, start) in zip(self.corners, spots, strict=True):
            # Each canvas is one quarter of a circle of radius r, centred on the ring's inner corner.
            ox = r if start in (90, 180) else 0
            oy = r if start in (90, 0) else 0
            half = t / 2
            corner.configure(width=r, height=r, bg=bg)
            corner.delete('all')
            corner.create_arc(
                ox - r + half, oy - r + half, ox + r - half, oy + r - half,
                start=start, extent=90, style='arc', outline=accent, width=t,
            )  # fmt: skip
            corner.place(x=cx, y=cy, width=r, height=r)
            corner.tk.call('raise', str(corner))  # the widget (a canvas's own lift() raises its items)

    def restyle(self) -> None:
        for frame in self.ring:
            frame.configure(bg=self.app.colors['accent'])
        if not self.closed and self.card is not None:
            self.place()  # the corners are drawn in the new colours

    def _moved(self, event: Any) -> None:
        # Once per layout, however many size events a resize brings.
        if event.widget is self.window and not self.closed and self._job is None:
            self._job = self.window.after_idle(self._resized)

    def _resized(self) -> None:
        wrap = self._card_width() - self.app.px(36)
        if not self.closed and int(str(self.text.cget('wraplength'))) != wrap:  # a much narrower window
            for label in (self.counter, self.title, self.text):
                label.configure(wraplength=wrap)
            self.window.update_idletasks()
        self.place()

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
        for widget in (*self.ring, *self.corners, self.card):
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
