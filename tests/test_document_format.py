import tempfile
import unittest
from pathlib import Path

from docx import Document

from receitas.config.defaults import DEFAULTS
from receitas.config.schema import clean_settings, legacy_template
from receitas.documents.formatting import recipe_title, validate_options
from receitas.documents.templates import (
    LEGACY_TEMPLATE,
    default_template,
    from_legacy,
    list_style,
)
from receitas.documents.updater import TRANSCRIPT_LABEL, snapshot, update_ingredient_section
from receitas.documents.writer import save_document
from receitas.domain.parsing import parse_email
from receitas.storage.recovery import clean_rows

LEGACY_SOCIAL = 'Gostou? Siga o @perfil_exemplo no Instagram. Lá tem receitinhas como essa todos os dias.'
BRAND = {'social_handle': '@perfil_exemplo', 'social_url': 'https://exemplo.com/perfil_exemplo'}


class FormattingTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.row = parse_email('https://youtu.be/abcdefghijk (EMPADÃO_DE_FRANGO!)')[0][0]
        self.row.update(
            channel='Canal de receitas',
            ingredients='- 2 OVOS\n• 100 G DE FARINHA\npara o recheio:\n1 pitada de sal\n1 pitada de sal',
            status='review',
            extraction_status='review',
            source_kind='transcript',
        )

    def export(self, flags=None, **opts):
        """Export with the built-in model, or with the 3.1 switches turned into a template."""
        s = dict(DEFAULTS, **BRAND)
        s.update(opts)
        template = from_legacy(LEGACY_TEMPLATE, flags) or default_template()
        p = Path(save_document(self.row, template, '2026-11-25', self.root, automatic=True, brand=s))
        self.row.update(file=str(p), export_warning=True)
        self.row.update(snapshot(self.row, bullets=list_style(template) != 'none'))
        return p

    def test_real_bullets_and_nonbullets(self):
        p = self.export()
        self.assertEqual(p.name, 'Empadão de frango.docx')
        d = Document(p)
        items = [q.text for q in d.paragraphs if q.style.name == 'List Bullet']
        self.assertEqual(items, ['2 ovos', '100 g de farinha', '1 pitada de sal', '1 pitada de sal'])
        self.assertIsNotNone(d.styles['List Bullet']._element.xpath('.//w:numPr/w:numId')[0])
        self.assertEqual(next(q for q in d.paragraphs if q.text == 'CONFERIR LISTA:').style.name, 'Normal')
        self.assertEqual(next(q for q in d.paragraphs if q.text == TRANSCRIPT_LABEL).style.name, 'Normal')

    def test_hyperlinks_precise(self):
        d = Document(self.export())
        # Modelo Padrão: the link, an empty line, then "Canal" and the channel's name.
        self.assertEqual([q.text for q in d.paragraphs[1:3]], ['', 'Canal Canal de receitas'])
        top = d.paragraphs[0].hyperlinks[0]
        self.assertEqual(top.address, 'https://www.youtube.com/watch?v=abcdefghijk')
        self.assertEqual(top.text, top.address)
        social = next(q for q in d.paragraphs if q.text.startswith('Gostou?'))
        self.assertEqual(len(social.hyperlinks), 1)
        self.assertEqual(social.hyperlinks[0].text, '@perfil_exemplo')
        self.assertEqual(social.hyperlinks[0].address, BRAND['social_url'])
        self.assertTrue(social.text.endswith('!'))
        self.assertEqual(social.runs[0].text, 'Gostou? Siga ')

    def test_no_social_handle_omits_promo(self):
        d = Document(self.export(social_handle=''))
        self.assertFalse(any(q.text.startswith('Gostou?') for q in d.paragraphs))

    def test_settings_disable_and_custom(self):
        p = self.export(
            flags={
                'ingredient_bullets': False,
                'video_hyperlinks': False,
                'social_hyperlink': False,
                'channel_on_next_line': False,
            },
            social_handle='@teste',
            social_text='Siga {perfil}!',
        )
        d = Document(p)
        self.assertFalse(any(q.hyperlinks for q in d.paragraphs))
        self.assertFalse(any(q.style.name == 'List Bullet' for q in d.paragraphs))
        self.assertIn(' - Canal de receitas', d.paragraphs[0].text)
        self.assertIn('Siga @teste!', [q.text for q in d.paragraphs])
        self.assertIn('- 2 ovos', [q.text for q in d.paragraphs])

    def test_update_after_restart_and_backup(self):
        p = self.export()
        d = Document(p)
        i = next(i for i, q in enumerate(d.paragraphs) if q.text == 'Modo de preparo')
        d.paragraphs[i + 1].text = 'Preparo escrito à mão.'
        d.save(p)
        original = p.read_bytes()
        self.row = clean_rows([self.row])[0]
        self.row['ingredients'] = '3 OVOS\n- sal a gosto'
        backup = update_ingredient_section(p, self.row, self.root / 'backups')
        self.assertEqual(Path(backup).read_bytes(), original)
        d = Document(p)
        self.assertEqual(
            [q.text for q in d.paragraphs if q.style.name == 'List Bullet'], ['3 ovos', 'sal a gosto']
        )
        self.assertIn('Preparo escrito à mão.', [q.text for q in d.paragraphs])
        self.assertTrue(d.paragraphs[0].hyperlinks)
        self.assertNotIn('CONFERIR LISTA:', [q.text for q in d.paragraphs])
        self.row['export_warning'] = False
        self.row.update(snapshot(self.row, bullets=True))
        self.row['ingredients'] = '4 ovos'
        update_ingredient_section(p, self.row, self.root / 'backups')
        # The document keeps its own list style; the bookmark still marks the list.
        d = Document(p)
        self.assertEqual([q.text for q in d.paragraphs if q.style.name == 'List Bullet'], ['4 ovos'])
        self.assertEqual(len(d.element.body.xpath('.//w:bookmarkStart[@w:name="Ingredientes"]')), 1)

    def test_legacy_and_collision(self):
        old = LEGACY_TEMPLATE.replace('$Link$\n$ChannelName$', '$Link$- $ChannelName$').replace(
            '$SocialText$', LEGACY_SOCIAL
        )
        s = clean_settings({'template': old})
        self.assertNotIn('template', s)
        self.assertEqual(s['social_handle'], '@perfil_exemplo')
        self.assertIn('{perfil}', s['social_text'])
        text, flags = legacy_template({'template': old})
        self.assertIsNone(from_legacy(text, flags))  # the old default, written the 3.0 way
        legacy = {
            'instagram_handle': '@antigo',
            'instagram_url': 'https://exemplo.com/antigo',
            'instagram_hyperlink': False,
        }
        r = clean_settings(legacy)
        self.assertEqual((r['social_handle'], r['social_url']), ('@antigo', 'https://exemplo.com/antigo'))
        self.assertFalse(from_legacy(*legacy_template(legacy))['options']['profile_links'])
        p = self.export()
        self.row['file'] = ''
        q = self.export()
        self.assertEqual(q.name, 'Empadão de frango (2).docx')
        self.assertNotEqual(p, q)
        self.assertTrue(p.is_file())
        self.assertEqual(recipe_title('  BOLO_DE_LIMÃO  '), 'Bolo de limão')

    def test_invalid_social_url(self):
        for url in (
            'file:///C:/Windows',
            'http://exemplo.com/perfil',
            'https://user@exemplo.com/test',
            'https://exemplo.com/a b',
            'https://localhost/x',
        ):
            with self.assertRaises(ValueError):
                validate_options({'social_url': url})
        for handle in ('@com espaço', '@x\ny'):
            with self.assertRaises(ValueError):
                validate_options({'social_handle': handle})
        self.assertEqual(validate_options({'social_handle': '', 'social_url': ''})['social_handle'], '')
