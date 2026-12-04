"""Approving recipes: 'Aprovar todas as prontas' (after a short summary) and undoing an approval.

Only recipes the app found clearly in the description ("Pronta") can be approved together; the
ones marked "Dê uma olhadinha" or "Precisa de você" always wait for her. Every approval, one or
many, can be undone from the message that confirms it, as long as no document was made yet.
"""

from __future__ import annotations

import copy

from receitas.domain.review import READY, card_state
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback
from receitas.ui.state import AppBase, Row, window

APPROVAL_FIELDS = ('approved', 'status', 'note', 'extraction_status', 'export_warning')
SHOWN_NAMES = 8


class ApprovalsMixin(AppBase):
    """Approve all the ready recipes at once, and undo approvals."""

    def ready_rows(self) -> list[Row]:
        """Recipes 'Pronta' that still wait for her approval (no document yet)."""
        return [
            r
            for r in self.rows
            if not r.get('approved')
            and not r.get('file')
            and card_state(r).kind == READY
            and r.get('channel')
        ]

    def approve_ready(self) -> None:
        """⋯ → Aprovar todas as prontas: list them, ask once, approve, offer to undo."""
        if self.busy or not self.check_edits():
            return
        rows = self.ready_rows()
        if not rows:
            self.toast('Nenhuma receita pronta esperando aprovação agora.', 'info')
            return
        n = len(rows)
        names = [f'• {r["name"] or r["id"]}' for r in rows[:SHOWN_NAMES]]
        if n > SHOWN_NAMES:
            names.append(f'… e mais {n - SHOWN_NAMES}')
        waiting = sum(1 for r in self.rows if not r.get('approved') and not r.get('file')) - n
        message = (
            f'{"Estas receitas tiveram" if n != 1 else "Esta receita teve"} a lista encontrada direitinho '
            'na descrição do vídeo:\n\n' + '\n'.join(names)
        )
        if waiting > 0:
            message += (
                f'\n\n{waiting} outra{"s" if waiting != 1 else ""} continua{"m" if waiting != 1 else ""} '
                'esperando a sua conferência.'
            )
        message += '\n\nOs documentos só são criados quando você clicar em Criar documentos.'
        if not feedback.ask(
            window(self),
            f'Aprovar {n} receita{"s" if n != 1 else ""} pronta{"s" if n != 1 else ""}?',
            message,
            confirm=f'Aprovar {n}',
        ):
            return
        before = {r['id']: copy.deepcopy(r) for r in rows}
        for r in rows:
            r['approved'] = True
            r['status'] = 'approved'
        if not self.save_approvals(before):
            return
        self.toast(
            f'{n} receita{"s" if n != 1 else ""} aprovada{"s" if n != 1 else ""} ✓ '
            f'Clique em Criar documentos ({len(self.exportable())}).',
            'success',
            action=lambda: self.undo_approvals(before),
            action_label='Desfazer',
            duration=10000,
        )

    def save_approvals(self, before: dict[str, Row]) -> bool:
        """Save after approving; on a disk problem put everything back and explain."""
        try:
            self.persist()
        except OSError as exc:
            for vid, old in before.items():
                row = self.get(vid)
                if row is not None:
                    row.clear()
                    row.update(old)
            diagnostic(self.home, exc, 'aprovar')
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
            return False
        self.refresh(list(before))
        self.update_controls()
        self.update_view()
        if self.current in before:
            self.update_notebox(self.get())
        return True

    def undo_approvals(self, before: dict[str, Row]) -> None:
        """Desfazer: the recipes go back to waiting for her (not those that already have a document)."""
        if self.busy:
            self.toast('Espere a busca terminar para desfazer.', 'info')
            return
        undone: dict[str, Row] = {}
        kept = 0
        for vid, old in before.items():
            row = self.get(vid)
            if row is None:
                continue
            if row.get('file'):
                kept += 1
                continue
            if not row.get('approved'):
                continue
            undone[vid] = copy.deepcopy(row)
            for key in APPROVAL_FIELDS:
                if key in old:
                    row[key] = old[key]
                else:
                    row.pop(key, None)
        if not undone:
            if kept:
                self.toast('O documento já foi criado, então a aprovação fica como está.', 'info')
            return
        if not self.save_approvals(undone):
            return
        n = len(undone)
        self.toast(
            f'Pronto: {"as receitas voltaram" if n != 1 else "a receita voltou"} a esperar a sua conferência.'
            + (' (As que já têm documento ficaram como estavam.)' if kept else ''),
            'info',
        )
        if n == 1:
            vid = next(iter(undone))
            self.recipes.selection_set(vid)
            self.recipes.see(vid)
