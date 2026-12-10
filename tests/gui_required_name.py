"""One required name in the real window: the welcome guide and Configurações → Aparência refuse an
empty name with a plain reason, the saved name greets her and signs the documents, and documents
are never made while it is missing."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

from receitas.domain.parsing import parse_email
from receitas.ui.app import App
from receitas.ui.settings.window import TABS
from receitas.ui.wizard import SetupWizard
from tests import QUESTIONS
from tests.helpers import button, descendants, labels


def settle(root, n=20):
    for _ in range(n):
        root.update()
        time.sleep(0.01)


def name_entry(window):
    label = next(x for x in descendants(window) if isinstance(x, ttk.Label) and x.cget('text') == 'Seu nome')
    siblings = label.master.winfo_children()
    row = siblings[siblings.index(label) + 1]
    return next(e for e in descendants(row) if isinstance(e, ttk.Entry))


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        root.geometry('1100x760')
        settle(root)

        # 1. Welcome guide: the name step can't be passed with an empty name.
        wz = SetupWizard(a, first=True, start=1)
        settle(root)
        assert wz.author.get() == '' and 'Seu nome' in labels(wz.w)
        assert not any('chamada' in t for t in labels(wz.w)), 'only one name field'
        del QUESTIONS[:]
        wz.move(1)
        assert wz.index == 1 and QUESTIONS == ['Falta o seu nome'], (wz.index, QUESTIONS)
        wz.author.set('   ')
        wz.move(1)
        assert wz.index == 1
        wz.author.set('Ana Souza')
        wz.move(1)
        assert wz.index == 2
        wz.w.destroy()
        settle(root)

        # 2. Configurações: the name lives in Aparência (not in Rotina) and can't be saved empty.
        a.settings['author'] = 'Pessoa Exemplo'
        a.settings_window('routine')
        settle(root)
        w = a.settings_dialog
        tabs = a.settings_tabs
        routine = tabs.pages[[k for k, _ in TABS].index('routine')]
        assert not any(
            isinstance(x, ttk.Label) and 'nome' in str(x.cget('text')) for x in descendants(routine)
        )
        tabs.select([k for k, _ in TABS].index('appearance'))  # built the first time it is shown
        entry = name_entry(w)
        tabs.select([k for k, _ in TABS].index('routine'))
        entry.delete(0, 'end')
        del QUESTIONS[:]
        button(w, 'Salvar configurações').invoke()
        settle(root)
        assert QUESTIONS == ['Falta o seu nome'], QUESTIONS
        assert w.winfo_exists() and a.settings['author'] == 'Pessoa Exemplo', 'nothing was saved'
        assert tabs.select() == [k for k, _ in TABS].index('appearance'), 'shows where the name goes'
        entry.insert(0, 'ana souza')
        button(w, 'Salvar configurações').invoke()
        settle(root)
        assert a.settings['author'] == 'ana souza' and not w.winfo_exists()

        # 3. The same name greets her (first name) and signs the documents.
        a.update_view()
        assert ', Ana!' in a.compose_title.cget('text'), a.compose_title.cget('text')
        rows = parse_email('https://youtu.be/Abc123xyz_0 (Bolo)')[0]
        rows[0].update(ingredients='2 ovos', status='grounded', approved=True, channel='Canal')
        a.rows = rows
        a.settings['output'] = str(Path(d) / 'docs')
        a.refresh()

        # 4. No name, no documents: a calm explanation instead.
        shown = []
        a.settings['author'] = ''
        with patch(
            'receitas.ui.workers.documents.feedback.show_error', lambda app, kind, **k: shown.append(kind)
        ):
            a.export()
            a.export_one(rows[0]['id'])
        assert shown == ['name_missing', 'name_missing'] and not a.busy and not a.rows[0].get('file')
        a.settings['author'] = 'ana souza'
        a.export()
        deadline = time.monotonic() + 20
        while (a.busy or not a.rows[0].get('file')) and time.monotonic() < deadline:
            settle(root, 2)
        from docx import Document

        text = '\n'.join(p.text for p in Document(a.rows[0]['file']).paragraphs)
        assert 'Receita escrita por ana souza' in text, text[-200:]
        a.close()
    print('Required name: welcome guide, Aparência, greeting, document author and export guard OK')


if __name__ == '__main__':
    main()
