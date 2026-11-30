"""Regression tests for the fixes from the 3.2 audit (see the 3.3 roadmap)."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from receitas.documents.formatting import recipe_title
from receitas.documents.template import render_text
from receitas.documents.templates import default_template, section
from receitas.documents.writer import MAX_NAME, save_document, short_name
from receitas.domain.parsing import parse_email
from receitas.services import http
from receitas.update.installer import NATIVE_ASSETS, prune_downloads


def response(status, body):
    r = MagicMock()
    r.ok = False
    r.status_code = status
    r.headers = {}
    r.json.return_value = body
    return r


class ServiceReasons(unittest.TestCase):
    """A refusal is explained by its reason, not just by its number."""

    def kind(self, url, status, body):
        with patch.object(http.requests, 'request', return_value=response(status, body)):
            with self.assertRaises(http.ServiceError) as caught:
                http.request('GET', url)
        return caught.exception.kind

    YT = 'https://www.googleapis.com/youtube/v3/videos'
    GROQ = 'https://api.groq.com/openai/v1/chat/completions'

    def test_youtube_quota_is_quota(self):
        body = {'error': {'errors': [{'reason': 'quotaExceeded'}]}}
        self.assertEqual(self.kind(self.YT, 403, body), 'quota')

    def test_youtube_restricted_or_disabled_key_is_a_key_problem(self):
        for reason in ('forbidden', 'accessNotConfigured', 'ipRefererBlocked'):
            body = {'error': {'errors': [{'reason': reason}], 'status': 'PERMISSION_DENIED'}}
            with self.subTest(reason=reason):
                self.assertEqual(self.kind(self.YT, 403, body), 'youtube_key_invalid')

    def test_youtube_403_without_details_keeps_the_old_answer(self):
        self.assertEqual(self.kind(self.YT, 403, None), 'quota')

    def test_groq_codes(self):
        cases = {
            'json_validate_failed': 'bad_response',
            'context_length_exceeded': 'too_large',
            'model_not_found': 'model_unavailable',
        }
        for code, kind in cases.items():
            with self.subTest(code=code):
                self.assertEqual(self.kind(self.GROQ, 400, {'error': {'code': code}}), kind)
        self.assertEqual(self.kind(self.GROQ, 400, {'error': {'message': 'x'}}), 'model_unavailable')

    def test_reasons_never_include_the_message_text(self):
        body = {'error': {'message': 'chave AIza-secreta', 'errors': [{'reason': 'forbidden'}]}}
        with patch.object(http.requests, 'request', return_value=response(403, body)):
            with self.assertRaises(http.ServiceError) as caught:
                http.request('GET', self.YT)
        self.assertNotIn('secreta', caught.exception.detail)


class LinksWithoutHttps(unittest.TestCase):
    def test_plain_text_links(self):
        text = (
            'Oi! youtu.be/Abc123xyz_0 (Bolo)\n'
            'www.youtube.com/watch?v=Abc123xyz_1&t=3 - Torta\n'
            'veja m.youtube.com/shorts/Abc123xyz_2\n'
            'youtube.com/watch?v=Abc123xyz_3\n'
            'https://youtu.be/Abc123xyz_0 repetido\n'
        )
        rows, duplicates = parse_email(text)
        self.assertEqual([r['id'] for r in rows], [f'Abc123xyz_{i}' for i in range(4)])
        self.assertEqual((rows[0]['name'], rows[1]['name'], duplicates), ('Bolo', 'Torta', 1))

    def test_lookalike_hosts_are_ignored(self):
        rows, _ = parse_email(
            'notyoutube.com/watch?v=Abc123xyz_3 e email@youtube.com/x e exemplo.com/youtu.be/x'
        )
        self.assertEqual(rows, [])


class Titles(unittest.TestCase):
    def test_first_letter_after_emoji_or_quote(self):
        self.assertEqual(recipe_title('🍰 BOLO de Cenoura'), '🍰 Bolo de cenoura')
        self.assertEqual(recipe_title('"pudim" da vovó!'), '"Pudim" da vovó')
        self.assertEqual(recipe_title('3 INGREDIENTES: pão'), '3 ingredientes: pão')
        self.assertEqual(recipe_title('BOLO_DE_LIMÃO'), 'Bolo de limão')
        self.assertEqual(recipe_title('🍰🍰'), '🍰🍰')


class LongNames(unittest.TestCase):
    def test_short_name_cuts_at_a_word(self):
        name = short_name('Bolo ' * 40)
        self.assertLessEqual(len(name), MAX_NAME)
        self.assertTrue(name.endswith('Bolo'))
        self.assertEqual(short_name('x' * 200), 'x' * MAX_NAME)
        self.assertEqual(short_name('Bolo de fubá'), 'Bolo de fubá')

    def test_saved_file_name_is_short(self):
        r = {
            'id': 'abcdefghijk',
            'name': 'Bolo de chocolate ' * 12,
            'channel': 'C',
            'ingredients': '2 ovos',
            'approved': True,
        }
        with tempfile.TemporaryDirectory() as d:
            path = Path(save_document(r, None, '2026-11-25', d))
        self.assertLessEqual(len(path.stem), MAX_NAME)


class EmptySections(unittest.TestCase):
    def test_empty_free_text_adds_nothing(self):
        r = {'id': 'abcdefghijk', 'name': 'Bolo', 'channel': 'C', 'ingredients': '2 ovos'}
        base = render_text(r, default_template(), '2026-11-25')
        data = default_template()
        data['sections'].insert(2, section('text'))
        data['sections'].insert(3, dict(section('text'), text='   \n  '))
        self.assertEqual(render_text(r, data, '2026-11-25'), base)


class UpdateLeftovers(unittest.TestCase):
    def test_old_installers_and_partial_downloads_are_removed(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            for name in [*NATIVE_ASSETS.values(), 'x.exe.part', 'atualizar.sh', 'anotacao.txt']:
                (folder / name).write_bytes(b'x')
            (folder / 'montagem').mkdir()
            removed = prune_downloads(folder)
            self.assertEqual(removed, len(NATIVE_ASSETS) + 2)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ['anotacao.txt', 'montagem'])
            self.assertEqual(prune_downloads(folder / 'nao-existe'), 0)

    def test_file_in_use_is_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / NATIVE_ASSETS['windows']
            target.write_bytes(b'x')
            with patch.object(Path, 'unlink', side_effect=PermissionError):
                self.assertEqual(prune_downloads(d), 0)
            self.assertTrue(target.exists())


class SamplesAndActiveTemplate(unittest.TestCase):
    def test_old_samples_are_pruned(self):
        from receitas.ui.template_editor import prune_samples

        with tempfile.TemporaryDirectory() as d:
            old, new, other = (Path(d) / n for n in ('Amostra - A.docx', 'Amostra - B.docx', 'Receita.docx'))
            for p in (old, new, other):
                p.write_bytes(b'x')
            past = time.time() - 3 * 86400
            os.utime(old, (past, past))
            os.utime(other, (past, past))
            prune_samples(d)
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ['Amostra - B.docx', 'Receita.docx'])

    def test_missing_active_template_is_reported_as_the_builtin(self):
        from receitas.documents.templates import BUILTIN_NAME
        from receitas.ui.template_editor import TemplatesMixin

        with tempfile.TemporaryDirectory() as d:
            app = TemplatesMixin()
            app.home = Path(d)
            app.settings = {'active_template': 'Apagado por fora'}
            self.assertEqual(app.active_template()['name'], BUILTIN_NAME)
            self.assertEqual(app.settings['active_template'], BUILTIN_NAME)


if __name__ == '__main__':
    unittest.main()
