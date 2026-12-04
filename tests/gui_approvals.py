"""'Aprovar todas as prontas' (with its summary first) and 'Desfazer' after approving."""

import json
import tempfile
import tkinter as tk
from datetime import date
from pathlib import Path
from unittest.mock import patch

from receitas.ui.app import App


def row(vid, name, **extra):
    base = {
        'id': vid,
        'name': name,
        'channel': 'Canal',
        'status': 'grounded',
        'extraction_status': 'grounded',
        'ingredients': '2 ovos\n1 xícara de leite',
        'evidence': [],
        'description': '2 ovos\n1 xícara de leite',
        'note': '',
        'approved': False,
        'file': '',
        'uploaded': '',
    }
    return dict(base, **extra)


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        (home / 'days').mkdir()
        rows = [
            row('aaaaaaaaaaa', 'Pudim'),
            row('bbbbbbbbbbb', 'Bolo'),
            row('ccccccccccc', 'Torta', extraction_status='review', status='review'),  # waits for her
            row('ddddddddddd', 'Pão'),
        ]
        (home / 'days' / f'{date.today().isoformat()}.json').write_text(json.dumps(rows), encoding='utf-8')
        root = tk.Tk()
        a = App(root, home)
        root.update()
        toasts = []
        original = a.toast
        a.toast = lambda text, *args, **kw: (toasts.append((text, kw)), original(text, *args, **kw))
        assert [r['id'] for r in a.ready_rows()] == ['aaaaaaaaaaa', 'bbbbbbbbbbb', 'ddddddddddd']
        a.update_controls()
        assert str(a.menu.entrycget(a.menu_actions['approveall'], 'state')) == 'normal'

        # She says "Agora não": nothing changes.
        with patch('receitas.ui.approvals.feedback.ask', return_value=False) as ask:
            a.approve_ready()
        title, message = ask.call_args.args[1], ask.call_args.args[2]
        assert title == 'Aprovar 3 receitas prontas?', title
        assert 'Pudim' in message and 'Torta' not in message and '1 outra continua' in message
        assert not any(r['approved'] for r in a.rows)

        with patch('receitas.ui.approvals.feedback.ask', return_value=True):
            a.approve_ready()
        root.update()
        assert [r['id'] for r in a.rows if r['approved']] == ['aaaaaaaaaaa', 'bbbbbbbbbbb', 'ddddddddddd']
        assert len(a.exportable()) == 3
        text, kw = toasts[-1]
        assert '3 receitas aprovadas' in text and kw['action_label'] == 'Desfazer'
        saved = json.loads((home / 'days' / f'{a.iso}.json').read_text(encoding='utf-8'))
        assert sum(r['approved'] for r in saved) == 3
        kw['action']()  # Desfazer
        root.update()
        assert not any(r['approved'] for r in a.rows)
        assert a.get('aaaaaaaaaaa')['status'] == 'grounded'

        # One recipe: "Conferi e aprovo", then Desfazer.
        a.recipes.selection_set('ccccccccccc')
        root.update()
        a.approve()
        root.update()
        assert a.get('ccccccccccc')['approved']
        text, kw = toasts[-1]
        assert text.startswith('Aprovada') and kw['action_label'] == 'Desfazer', text
        kw['action']()
        root.update()
        assert not a.get('ccccccccccc')['approved']
        assert a.get('ccccccccccc')['status'] == 'review'

        # A recipe whose document was already made keeps its approval.
        a.recipes.selection_set('ddddddddddd')
        a.approve()
        text, kw = toasts[-1]
        a.get('ddddddddddd')['file'] = str(home / 'Pão.docx')
        kw['action']()
        assert a.get('ddddddddddd')['approved']
        assert 'já foi criado' in toasts[-1][0]
        a.close()
    print('gui_approvals ok')


if __name__ == '__main__':
    main()
