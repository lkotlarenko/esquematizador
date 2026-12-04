import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from docx import Document

from receitas.documents.template import render_text
from receitas.documents.templates import default_template
from receitas.documents.writer import save_document
from receitas.domain.extraction import combine, validate_selection
from receitas.domain.parsing import parse_email, video_id
from receitas.services.drive import sync_local
from receitas.services.groq import extract
from receitas.services.http import ServiceError
from receitas.services.youtube import youtube
from receitas.storage.files import atomic_json, read_json, safe_filename


class Core(unittest.TestCase):
    def test_parse(self):
        rows, dup = parse_email(
            'https://youtu.be/Abc123xyz_0?si=abc - (Bolo (fofinho))\nhttps://youtube.com/watch?v=Abc123xyz_0&x=1 (Duplicado)\nhttps://m.youtube.com/shorts/Def456uvw-1\nhttps://fake.youtube.com/watch?v=Ghi789rst_2'
        )
        self.assertEqual([r['id'] for r in rows], ['Abc123xyz_0', 'Def456uvw-1'])
        self.assertEqual(rows[0]['name'], 'Bolo (fofinho)')
        self.assertEqual(dup, 1)

    def test_formats(self):
        for u in (
            'https://www.youtube.com/watch?feature=share&v=Abc123xyz_0',
            'https://youtube.com/live/Abc123xyz_0',
            'https://youtu.be/Abc123xyz_0,',
        ):
            self.assertEqual(video_id(u), 'Abc123xyz_0')

    def test_reject_hallucination(self):
        data = {
            'status': 'encontrada',
            'items': [{'line': 2, 'quote': '2 ovos'}, {'line': 3, 'quote': '3 xícaras de farinha'}],
            'reason': '',
        }
        r = validate_selection(data, 'Ingredientes:\n2 ovos\n1 xícara de farinha')
        self.assertEqual(r['ingredients'], '2 ovos')
        self.assertEqual(r['status'], 'review')

    def test_partial_quantities(self):
        r = validate_selection(
            {'status': 'encontrada', 'items': [{'line': 1, 'quote': 'farinha'}]}, '2 xícaras de farinha'
        )
        self.assertEqual(r['status'], 'review')

    def test_repetition_order(self):
        r = validate_selection(
            {
                'status': 'encontrada',
                'items': [
                    {'line': 3, 'quote': '1 ovo'},
                    {'line': 1, 'quote': '1 ovo'},
                    {'line': 1, 'quote': '1 ovo'},
                ],
            },
            '1 ovo\nMassa\n1 ovo',
        )
        self.assertEqual(r['ingredients'], '1 ovo\nMassa\n1 ovo')  # the part heading stays in its place
        self.assertEqual(r['status'], 'grounded')

    def test_empty(self):
        self.assertEqual(
            validate_selection({'status': 'ausente', 'items': []}, 'Inscreva-se')['status'], 'review'
        )

    def test_invalid_reference(self):
        r = validate_selection(
            {'status': 'encontrada', 'items': [{'line': True, 'quote': 'ovo'}, {'line': 1, 'quote': 'ov'}]},
            'ovo',
        )
        self.assertEqual(r['ingredients'], '')
        self.assertEqual(r['status'], 'review')

    def test_disagreement(self):
        a = validate_selection(
            {'status': 'encontrada', 'items': [{'line': 1, 'quote': '2 ovos'}]}, '2 ovos\nsal'
        )
        b = validate_selection(
            {'status': 'encontrada', 'items': [{'line': 2, 'quote': 'sal'}]}, '2 ovos\nsal'
        )
        self.assertEqual(combine(a, b)['status'], 'review')

    def test_same(self):
        a = validate_selection({'status': 'encontrada', 'items': [{'line': 1, 'quote': '2 ovos'}]}, '2 ovos')
        self.assertEqual(combine(a, a)['status'], 'grounded')

    def test_docx(self):
        r = parse_email('https://youtu.be/Abc123xyz_0 (Bolo de limão)')[0][0]
        r.update(channel='Canal de teste', ingredients='2 ovos\n1 xícara de farinha', approved=True)
        with tempfile.TemporaryDirectory() as d:
            f = save_document(r, default_template(), '2026-11-25', d)
            g = save_document(r, default_template(), '2026-11-25', d)
            self.assertNotEqual(f, g)
            self.assertEqual(Path(f).parent.name, '25-11-26')
            self.assertTrue(zipfile.is_zipfile(f))
            txt = '\n'.join(p.text for p in Document(f).paragraphs)
            self.assertEqual(txt, render_text(r, default_template(), '2026-11-25'))
            self.assertNotIn('Gostou?', txt)
            self.assertNotIn('Receita escrita por', txt)
            r['approved'] = False
            with self.assertRaises(ValueError):
                save_document(r, default_template(), '2026-11-25', d)

    def test_local_sync(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            src = base / 'receita.docx'
            src.write_bytes(b'abc')
            dst = base / 'drive'
            dst.mkdir()
            a = sync_local(src, dst, '2026-11-25')
            self.assertEqual(a, sync_local(src, dst, '2026-11-25'))
            src.write_bytes(b'other')
            with self.assertRaises(ServiceError):
                sync_local(src, dst, '2026-11-25')
            self.assertEqual(Path(a).read_bytes(), b'abc')

    def test_state(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'day.json'
            atomic_json(p, {'receita': 'limão'})
            self.assertEqual(read_json(p, None), {'receita': 'limão'})

    def test_youtube_batch(self):
        with patch('receitas.services.youtube.request', return_value={'items': []}) as req:
            youtube([str(i) for i in range(51)], 'test')
            self.assertEqual(req.call_count, 2)

    def test_second_failure(self):
        r = {'description': '2 ovos'}
        a = validate_selection(
            {'status': 'encontrada', 'items': [{'line': 1, 'quote': '2 ovos'}]}, r['description']
        )
        with patch('receitas.services.groq.select', side_effect=[a, ServiceError('slow')]):
            self.assertEqual(extract(r, {'double_check': True}, 'key')['status'], 'review')

    def test_safe_names(self):
        self.assertEqual(safe_filename('CON'), '_CON')
        self.assertNotIn('/', safe_filename('a/b'))


if __name__ == '__main__':
    unittest.main()
