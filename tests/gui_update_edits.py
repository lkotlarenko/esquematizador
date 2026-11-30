"""Atualizar documento never replaces a list she edited in Word without asking."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from docx import Document

from receitas.documents.updater import snapshot
from receitas.documents.writer import save_document
from receitas.domain.parsing import parse_email
from receitas.ui import feedback
from receitas.ui.app import App
from tests import QUESTIONS


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d) / 'dados'
        root = tk.Tk()
        a = App(root, home)
        row = parse_email('https://youtu.be/abcdefghijk (Bolo)')[0][0]
        row.update(channel='Canal', ingredients='2 ovos\n1 xícara de leite', approved=True, status='saved')
        path = Path(save_document(row, None, a.iso, Path(d) / 'docs'))
        row.update(file=str(path), extraction_status='grounded')
        row.update(snapshot(row, bullets=True))
        a.rows = [row]
        a.refresh()
        a.select_row(row['id'])
        root.update()

        # She fixes a quantity and writes her method in Word.
        doc = Document(path)
        next(p for p in doc.paragraphs if p.text == '2 ovos').runs[0].text = '3 ovos'
        prep = [p.text for p in doc.paragraphs].index('Modo de preparo')
        doc.paragraphs[prep + 1].text = 'Bata tudo.'
        doc.save(path)
        before = path.read_bytes()

        # A new list in the program, then "Atualizar documento".
        a.ingredients.delete('1.0', 'end')
        a.ingredients.insert('1.0', '4 ovos\n1 xícara de leite')
        root.update()
        QUESTIONS.clear()
        a.update_document()  # the test answers "Manter o que está no Word"
        root.update()
        assert QUESTIONS == ['Você mudou a lista no Word'], QUESTIONS
        assert not a.busy and path.read_bytes() == before

        # The comparison itself: her changed line is highlighted.
        dialog = feedback.CompareDialog(
            a,
            'Você mudou a lista no Word',
            'texto',
            ('Agora no Word', ['3 ovos', '1 xícara de leite']),
            ('Lista nova do programa', ['4 ovos', '1 xícara de leite']),
            [('Manter o que está no Word', False, 'primary'), ('Usar a lista nova', True, 'ghost')],
            changed=[0],
            escape=False,
        )
        root.update()
        left = dialog.boxes[0]
        assert left.tag_ranges('changed') and left.get('1.0', '1.end') == '3 ovos'
        dialog.buttons[0].invoke()
        assert dialog.result is False

        # Choosing "Usar a lista nova": only the list changes; her method stays; a backup is kept.
        with patch.object(feedback, 'compare', return_value=True):
            a.update_document()
        deadline = time.time() + 15
        while a.busy and time.time() < deadline:
            root.update()
            time.sleep(0.02)
        texts = [p.text for p in Document(path).paragraphs]
        assert '4 ovos' in texts and '3 ovos' not in texts, texts
        assert 'Bata tudo.' in texts
        assert list((home / 'document-backups').rglob('*.docx'))
        assert '_replace_edits' not in a.get(row['id'])
        a.close()
    print('Update with edits: asks first, shows both lists, keeps her method, replaces only on request OK')


if __name__ == '__main__':
    main()
