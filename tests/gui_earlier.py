"""'Você já fez esta receita': a link made into a document on an earlier day is marked; she can
open the earlier document or make it again today, and the earlier file is never touched."""

import json
import tempfile
import time
import tkinter as tk
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from receitas.ui.app import App


def pump(root, until, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        if until():
            return True
        time.sleep(0.02)
    return False


def wait(root, until, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not until():
        root.update()
        time.sleep(0.02)


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        before = (date.today() - timedelta(days=20)).isoformat()
        doc = home / 'Receitas' / before / 'Bolo de cenoura.docx'
        doc.parent.mkdir(parents=True)
        doc.write_bytes(b'documento de antes')
        (home / 'days').mkdir()
        (home / 'days' / f'{before}.json').write_text(
            json.dumps(
                [
                    {
                        'id': 'abcdefghijk',
                        'name': 'Bolo de cenoura',
                        'status': 'saved',
                        'approved': True,
                        'file': str(doc),
                        'ingredients': '3 cenouras',
                        'evidence': [],
                        'description': '',
                        'channel': 'Canal',
                    }
                ]
            ),
            encoding='utf-8',
        )
        root = tk.Tk()
        a = App(root, home)
        root.update()
        toasts = []
        original_toast = a.toast
        a.toast = lambda text, *args, **kw: (toasts.append(text), original_toast(text, *args, **kw))
        a.input.insert('1.0', 'https://youtu.be/abcdefghijk\nhttps://youtu.be/ABCDEFGHIJK')
        assert a.add()
        assert pump(root, lambda: a.get('abcdefghijk').get('earlier')), 'earlier recipe not found'
        assert not a.get('ABCDEFGHIJK').get('earlier')
        assert any('já fez antes' in t for t in toasts), toasts
        card = a.recipes.cards['abcdefghijk']
        assert 'Você já fez esta receita' in str(card.reason.cget('text'))

        a.recipes.selection_set('abcdefghijk')
        root.update()
        assert a.earlierbox.winfo_manager(), 'the box shows in the review panel'
        with patch('receitas.ui.earlier.open_path') as opened:
            a.open_earlier()  # the file is looked for in the background
            wait(root, lambda: opened.called)
        opened.assert_called_once_with(doc)

        # Document moved away: the Drive copy, then the folder, then that day.
        doc.rename(doc.with_suffix('.bak'))
        with patch('receitas.ui.earlier.open_path') as opened:
            a.open_earlier()
            wait(root, lambda: opened.called)
        opened.assert_called_once_with(doc.parent)

        a.ignore_earlier()
        root.update()
        assert not a.earlierbox.winfo_manager()
        assert 'Você já fez' not in str(card.reason.cget('text'))
        assert a.get('abcdefghijk')['earlier']['ignored'] is True
        assert doc.with_suffix('.bak').read_bytes() == b'documento de antes'  # never touched
        saved = json.loads((home / 'days' / f'{a.iso}.json').read_text(encoding='utf-8'))
        assert next(r for r in saved if r['id'] == 'abcdefghijk')['earlier']['ignored'] is True
        a.close()
    print('gui_earlier ok')


if __name__ == '__main__':
    main()
