import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from docx import Document

from receitas.config.defaults import DEFAULTS
from receitas.config.schema import clean_settings, legacy_template
from receitas.documents.templates import LEGACY_TEMPLATE, default_template, from_legacy
from receitas.documents.updater import TRANSCRIPT_LABEL, snapshot, update_ingredient_section
from receitas.documents.writer import save_document
from receitas.domain.parsing import parse_email
from receitas.domain.review import keyword_name, needs_warning, warning_summary
from receitas.services.http import ServiceError
from receitas.services.transcript import TranscriptUnavailable, fallback, fetch_transcript


class EditorialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.row = parse_email('https://youtu.be/abcdefghijk (Bolo de Limão!)')[0][0]
        self.row.update(
            channel='Canal', ingredients='2 ovos\n1 limão', status='review', extraction_status='review'
        )

    def export(self):
        self.row['file'] = save_document(
            self.row, default_template(), '2026-11-25', self.root, automatic=True, author='Maria da Silva'
        )
        self.row['export_warning'] = needs_warning(self.row)
        self.row.update(snapshot(self.row))
        return Path(self.row['file'])

    def test_name_author(self):
        p = self.export()
        self.assertEqual(p.name, 'Bolo de limão.docx')
        self.assertIn(
            'Receita escrita por Maria da Silva em 25/11/2026.', [p.text for p in Document(p).paragraphs]
        )
        self.assertEqual(keyword_name('CON'), '_con')
        self.assertEqual(keyword_name('  Bolo  -  FÁCIL  '), 'bolo_fácil')

    def test_migration(self):
        data = {'template': LEGACY_TEMPLATE.replace('$Author$', 'Maria Exemplo')}
        old = clean_settings(data)
        self.assertEqual(old['author'], 'Maria Exemplo')
        self.assertIsNone(from_legacy(*legacy_template(data)))  # the name moved out; template untouched
        kept = clean_settings(
            {'author': 'Outra Pessoa', 'template': LEGACY_TEMPLATE.replace('$Author$', 'Maria Exemplo')}
        )
        self.assertEqual(kept['author'], 'Outra Pessoa')

    def test_empty_author_omits_credit(self):
        self.row['file'] = save_document(
            self.row, default_template(), '2026-11-25', self.root, automatic=True, author=''
        )
        text = [x.text for x in Document(self.row['file']).paragraphs]
        self.assertFalse(any('Receita escrita por' in x for x in text))

    def test_update_keeps_manual_preparation_and_backup(self):
        p = self.export()
        doc = Document(p)
        idx = next(i for i, x in enumerate(doc.paragraphs) if x.text == 'Modo de preparo')
        doc.paragraphs[idx + 1].text = 'Misture e asse por 30 minutos.'
        doc.save(p)
        old = p.read_bytes()
        self.row['ingredients'] = '3 ovos\n1 LIMÃO\n100 g de açúcar'
        backup = update_ingredient_section(p, self.row, self.root / 'backup')
        self.assertEqual(Path(backup).read_bytes(), old)
        text = [x.text for x in Document(p).paragraphs]
        self.assertNotIn('CONFERIR LISTA:', text)
        self.assertIn('Misture e asse por 30 minutos.', text)
        self.assertIn('3 ovos', text)
        self.assertIn('1 limão', text)
        self.assertNotIn('2 ovos', text)
        self.assertIn('Receita escrita por Maria da Silva em 25/11/2026.', text)

    def test_refuse_external_ingredient_edit(self):
        p = self.export()
        doc = Document(p)
        next(x for x in doc.paragraphs if x.text == '2 ovos').text = '4 ovos'
        doc.save(p)
        original = p.read_bytes()
        self.row['ingredients'] = '3 ovos'
        self.assertRaisesRegex(
            ValueError, 'mudou', update_ingredient_section, p, self.row, self.root / 'backup'
        )
        self.assertEqual(p.read_bytes(), original)

    def test_refuse_open_document(self):
        p = self.export()
        (p.parent / ('~$' + p.name[2:])).touch()
        self.assertRaisesRegex(
            ValueError, 'aberto', update_ingredient_section, p, self.row, self.root / 'backup'
        )

    def test_empty_list_can_be_corrected(self):
        self.row['ingredients'] = ''
        p = self.export()
        self.row['ingredients'] = '2 ovos'
        update_ingredient_section(p, self.row, self.root / 'backup')
        self.assertIn('2 ovos', [x.text for x in Document(p).paragraphs])

    def test_transcript_marker_and_removal(self):
        self.row['source_kind'] = 'transcript'
        p = self.export()
        self.assertIn(TRANSCRIPT_LABEL, [x.text for x in Document(p).paragraphs])
        update_ingredient_section(p, self.row, self.root / 'backup')
        self.assertNotIn(TRANSCRIPT_LABEL, [x.text for x in Document(p).paragraphs])
        self.assertIn('legendas', warning_summary(self.row))

    def test_failed_replace_keeps_original(self):
        p = self.export()
        old = p.read_bytes()
        self.row['ingredients'] = '3 ovos'
        with patch('receitas.documents.updater.os.replace', side_effect=PermissionError):
            self.assertRaises(PermissionError, update_ingredient_section, p, self.row, self.root / 'backup')
        self.assertEqual(p.read_bytes(), old)
        self.assertEqual(len(list((self.root / 'backup').glob('*.docx'))), 1)

    def test_warning_reason(self):
        self.row['issues'] = ['audit_corrected']
        self.assertIn('segunda leitura ajustou', warning_summary(self.row))
        self.row['ingredients'] = ''
        self.assertIn('Não achei a lista', warning_summary(self.row))

    def test_caption_fallback_only_when_empty(self):
        with patch('receitas.services.transcript.fetch_transcript') as fetch:
            self.assertIs(fallback(self.row, self.row, DEFAULTS, 'key', None), self.row)
            fetch.assert_not_called()

    def test_caption_fallback_preserves_source_and_flags(self):
        initial = dict(ingredients='', evidence=[], status='review', note='sem lista')
        self.row['description'] = 'Inscreva-se!'
        with patch('receitas.services.transcript.fetch_transcript', return_value='eu vou usar dois ovos'):

            def ex(local, settings, key):
                self.assertEqual(local['description'], 'eu vou usar dois ovos')
                self.assertIn('transcrição de fala', settings['prompt'])
                return dict(
                    ingredients='dois ovos',
                    evidence=[{'line': 1, 'quote': 'dois ovos'}],
                    status='grounded',
                    note='',
                )

            result = fallback(self.row, initial, DEFAULTS, 'key', ex)
        self.assertEqual(result['status'], 'review')
        self.assertEqual(result['source_kind'], 'transcript')
        self.assertEqual(self.row['description'], 'Inscreva-se!')
        self.assertEqual(result['transcript'], 'eu vou usar dois ovos')

    def test_caption_failure_preserves_empty_result(self):
        initial = dict(ingredients='', evidence=[], status='review', note='sem lista')
        with patch(
            'receitas.services.transcript.fetch_transcript', side_effect=TranscriptUnavailable('sem legenda')
        ):
            result = fallback(self.row, initial, DEFAULTS, 'key', None)
        self.assertEqual(result['ingredients'], '')
        self.assertIn('sem legenda', result['note'])

    def test_caption_api_error_keeps_initial(self):
        initial = dict(ingredients='', evidence=[], status='review', note='sem lista')
        with patch('receitas.services.transcript.fetch_transcript', return_value='dois ovos'):

            def ex(*args):
                raise ServiceError('busy')

            result = fallback(self.row, initial, DEFAULTS, 'key', ex)
        self.assertEqual(result['ingredients'], '')
        self.assertIn('pausa', result['note'])

    def test_caption_client_adapter(self):
        import sys
        from unittest.mock import MagicMock

        client = MagicMock()
        track = client.return_value.list.return_value.find_transcript.return_value
        track.fetch.return_value = [
            SimpleNamespace(text='dois ovos'),
            SimpleNamespace(text='dois ovos'),
            SimpleNamespace(text='e um limão.'),
        ]
        with patch.dict(
            sys.modules, {'youtube_transcript_api': SimpleNamespace(YouTubeTranscriptApi=client)}
        ):
            result = fetch_transcript('abcdefghijk')
        self.assertEqual(result, 'dois ovos e um limão.')
        client.return_value.list.return_value.find_transcript.assert_called_once_with(
            ['pt-BR', 'pt', 'pt-PT']
        )
