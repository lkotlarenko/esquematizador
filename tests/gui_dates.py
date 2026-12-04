"""Preparing tomorrow's recipes today: the document's {data} says tomorrow, and the recipe remembers
it was made today (for Estatísticas)."""

import tempfile
import time
import tkinter as tk
from datetime import date, timedelta
from pathlib import Path

from docx import Document

from receitas.documents.templates import TemplateLibrary, default_template, plain
from receitas.domain.parsing import parse_email
from receitas.ui.app import App


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        root = tk.Tk()
        a = App(root, home)
        a.settings['output'] = str(home / 'Receitas')
        data = default_template()
        data['name'] = 'Com data'
        data['sections'].append(plain('text', 'Receita do dia {data}'))
        TemplateLibrary(home).save(data)
        a.set_active_template('Com data')
        tomorrow = date.today() + timedelta(days=1)
        a.change_day(tomorrow.isoformat())
        root.update()
        row = parse_email('https://youtu.be/abcdefghijk')[0][0]
        row.update(name='Bolo', channel='Canal', ingredients='2 ovos', approved=True, status='approved')
        a.rows.append(row)
        a.persist()
        a.start(a.exportable(), a.export_worker)
        end = time.monotonic() + 20
        while a.busy and time.monotonic() < end:
            root.update()
            time.sleep(0.02)
        made = a.get('abcdefghijk')
        texts = [p.text for p in Document(made['file']).paragraphs]
        assert f'Receita do dia {tomorrow:%d/%m/%Y}' in texts, texts
        assert made['created'][:10] == date.today().isoformat(), made['created']
        a.close()
    print('gui_dates ok')


if __name__ == '__main__':
    main()
