"""Templates: wildcards, per-section looks, the library, migration from 3.1 and updates."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn

from receitas.config.defaults import DEFAULTS
from receitas.config.store import CONFIG_VERSION, ConfigStore
from receitas.documents.formatting import options
from receitas.documents.template import SAMPLE_RECIPE, render, render_text
from receitas.documents.templates import (
    BUILTIN_NAME,
    LEGACY_TEMPLATE,
    MIGRATED_NAME,
    TemplateError,
    TemplateLibrary,
    classic_template,
    clean_template,
    default_template,
    from_legacy,
    problems,
    section,
)
from receitas.documents.updater import ListEdited, list_changes, snapshot, update_ingredient_section
from receitas.documents.writer import build_document, save_document
from tests import legacy_engine

ISO = '2026-11-25'


BRAND = {
    'social_handle': '@perfil_exemplo',
    'social_url': 'https://exemplo.com/perfil_exemplo',
    'social_text': 'Gostou? Siga $SocialHandle$ para mais receitas!',
}


def recipe(**extra):
    r = {
        'id': 'abcDEF12345',
        'name': 'bolo de cenoura!',
        'channel': 'Canal Exemplo',
        'ingredients': 'Para a massa:\n- 3 OVOS\n• 1 xícara de óleo\n2 cenouras',
        'source_kind': 'transcript',
        'approved': True,
    }
    r.update(extra)
    return r


def xml(doc):
    """Each paragraph's XML, ignoring relationship ids, the new bookmark and whitespace."""
    out = []
    for p in doc.paragraphs:
        x = re.sub(r'r:id="[^"]+"', '', p._p.xml)
        x = re.sub(r'<w:bookmark(Start|End)[^>]*/>', '', x)
        out.append(re.sub(r'>\s+<', '><', x))
    return out


def custom(**style):
    data = default_template()
    data['name'] = 'Meu modelo de teste'
    for s in data['sections']:
        s['style'].update(style)
    return data


class MigrationKeepsDocumentsIdentical(unittest.TestCase):
    """3.1 users must keep getting exactly the same Word files after updating."""

    HAND_EDITED = (
        'Link: $Link$ ($ChannelName$)\n$RecipeNameCapitalized$\nLista $IngredientsList$\n'
        '$IngredientsList$\nfim {date} $Author$\n$SocialHandle$\n\n$SocialText$'
    )

    def test_every_combination_paragraph_by_paragraph(self):
        switches = [
            {},
            {'ingredient_bullets': False},
            {'channel_on_next_line': False},
            {'video_hyperlinks': False, 'social_hyperlink': False},
        ]
        count = 0
        for source in (LEGACY_TEMPLATE, self.HAND_EDITED):
            for flags in switches:
                for author in ('', 'Ana'):
                    for brand in ({}, BRAND):
                        for warning in (False, True):
                            with self.subTest(
                                source=source[:12], flags=flags, author=author, warning=warning
                            ):
                                r = recipe()
                                old = legacy_engine.build(
                                    r, source, ISO, warning, author, dict(brand, **flags)
                                )
                                template = from_legacy(source, flags) or classic_template()
                                new = build_document(
                                    render(r, template, ISO, warning, author, options(brand))
                                )
                                self.assertEqual(xml(old), xml(new))
                                count += 1
        self.assertEqual(count, 64)

    def test_untouched_default_becomes_builtin(self):
        self.assertIsNone(from_legacy(LEGACY_TEMPLATE))
        self.assertIsNone(from_legacy(None, {}))
        self.assertIsNone(from_legacy(LEGACY_TEMPLATE.replace('\n', '\r\n')))
        migrated = from_legacy(LEGACY_TEMPLATE, {'ingredient_bullets': False})
        self.assertEqual(migrated['name'], MIGRATED_NAME)
        self.assertEqual(migrated['sections'][4]['style']['list'], 'none')
        self.assertEqual(len(migrated['sections']), len(classic_template()['sections']))

    def test_hand_edited_template_keeps_its_lines(self):
        migrated = from_legacy(self.HAND_EDITED)
        self.assertEqual(len(migrated['sections']), 1)
        text = migrated['sections'][0]['text']
        self.assertIn('Link: {link} ({canal})', text)
        self.assertIn('fim {data} {autor}', text)
        self.assertNotIn('$', text)

    def test_config_v2_customized_template_is_saved_and_selected(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            settings = {k: v for k, v in DEFAULTS.items() if k != 'active_template'}
            settings.update(template=self.HAND_EDITED, ingredient_bullets=False, author='Ana')
            (home / 'config.json').write_text(
                json.dumps({'version': 2, 'settings': settings, 'keys': {}}), encoding='utf-8'
            )
            notices = []
            loaded, _, _ = ConfigStore(home).load(notices)
            self.assertEqual(notices, [])
            self.assertEqual(loaded['active_template'], MIGRATED_NAME)
            self.assertNotIn('template', loaded)
            self.assertNotIn('ingredient_bullets', loaded)
            self.assertEqual(json.loads((home / 'config.json').read_text())['version'], CONFIG_VERSION)
            stored = TemplateLibrary(home).get(MIGRATED_NAME)
            self.assertEqual(stored['sections'][0]['style']['list'], 'none')
            r = recipe()
            old = legacy_engine.build(r, self.HAND_EDITED, ISO, False, 'Ana', {'ingredient_bullets': False})
            new = build_document(render(r, stored, ISO, False, 'Ana', loaded))
            self.assertEqual(xml(old), xml(new))
            # Loading again does not create a second copy.
            ConfigStore(home).load([])
            self.assertEqual(TemplateLibrary(home).names(), [BUILTIN_NAME, MIGRATED_NAME])

    def test_config_v2_default_template_uses_builtin(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            settings = {k: v for k, v in DEFAULTS.items() if k != 'active_template'}
            settings['template'] = LEGACY_TEMPLATE
            (home / 'config.json').write_text(
                json.dumps({'version': 2, 'settings': settings, 'keys': {}}), encoding='utf-8'
            )
            loaded, _, _ = ConfigStore(home).load([])
            self.assertEqual(loaded['active_template'], BUILTIN_NAME)
            self.assertFalse((home / 'templates').exists())


class Wildcards(unittest.TestCase):
    def test_values_and_optional_lines(self):
        data = default_template()
        data['sections'] = [
            section('text'),
            section('ingredients'),
        ]
        data['sections'][0]['text'] = (
            '{titulo}|{receita}|{canal}|{link}|{data}\nPor {autor}\nPerfil {perfil}\n{divulgacao}\n{preparo}\n{nada}'
        )
        lines = render_text(recipe(), data, ISO, author='Ana', brand=BRAND).split('\n')
        self.assertEqual(
            lines[0],
            'Bolo de cenoura|bolo de cenoura|Canal Exemplo|https://www.youtube.com/watch?v=abcDEF12345|25/11/2026',
        )
        self.assertEqual(
            lines[1:4],
            ['Por Ana', 'Perfil @perfil_exemplo', 'Gostou? Siga @perfil_exemplo para mais receitas!'],
        )
        self.assertEqual(lines[4], '')  # {preparo}: room to write in Word
        self.assertEqual(lines[5], '{nada}')  # unknown words in braces stay as typed
        empty = render_text(recipe(), data, ISO, author='', brand={}).split('\n')
        self.assertFalse(any('Por' in x or 'Perfil' in x or 'Gostou' in x for x in empty))

    def test_braces_in_recipe_text_are_not_wildcards(self):
        out = render_text(recipe(name='{canal} especial'), default_template(), ISO)
        self.assertIn('{canal} especial', out)

    def test_promo_accepts_new_and_old_profile_word(self):
        for text in ('Siga {perfil}!', 'Siga $SocialHandle$!'):
            out = render_text(recipe(), default_template(), ISO, brand=dict(BRAND, social_text=text))
            self.assertIn('Siga @perfil_exemplo!', out)

    def test_sample_recipe_renders(self):
        self.assertIn('Bolo de cenoura com cobertura de chocolate', render_text(SAMPLE_RECIPE))


class SectionStyles(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)

    def test_font_size_marks_colors_alignment_spacing(self):
        data = classic_template()
        title = data['sections'][1]['style']
        title.update(
            font='Georgia',
            size=20,
            bold=True,
            italic=True,
            underline=True,
            align='center',
            color='7B2D26',
            highlight='FFF2CC',
            space_after=12,
        )
        doc = Document(save_document(recipe(), data, ISO, self.root))
        p = next(x for x in doc.paragraphs if x.text == 'Bolo de cenoura')
        run = p.runs[0]
        self.assertEqual((run.font.name, run.font.size.pt), ('Georgia', 20))
        self.assertTrue(run.bold and run.italic and run.underline)
        self.assertEqual(str(run.font.color.rgb), '7B2D26')
        self.assertEqual(run._r.rPr.find(qn('w:shd')).get(qn('w:fill')), 'FFF2CC')
        self.assertEqual(p.alignment, WD_ALIGN_PARAGRAPH.CENTER)
        self.assertEqual(p.paragraph_format.space_after.pt, 12)
        other = next(x for x in doc.paragraphs if x.text.startswith('Como fazer'))
        self.assertIsNone(other.runs[0].font.name)  # other sections keep the document default

    def test_numbered_list_and_listed_text_section(self):
        data = classic_template()
        data['sections'][4]['style']['list'] = 'number'
        extra = section('text')
        extra['text'] = 'Dica um\n\nDica dois'
        extra['style']['list'] = 'bullet'
        data['sections'].insert(5, extra)
        doc = Document(save_document(recipe(), data, ISO, self.root))
        numbered = [p.text for p in doc.paragraphs if p.style.name == 'List Number']
        self.assertEqual(numbered, ['3 ovos', '1 xícara de óleo', '2 cenouras'])  # heading stays plain
        self.assertEqual(
            [p.text for p in doc.paragraphs if p.style.name == 'List Bullet'], ['Dica um', 'Dica dois']
        )

    def test_warning_stays_red_and_bold_whatever_the_style(self):
        data = default_template()
        data['sections'][4]['style'].update(color='1F3864', font='Verdana')
        doc = build_document(render(recipe(), data, ISO, warning=True))
        p = next(x for x in doc.paragraphs if x.text == 'CONFERIR LISTA:')
        self.assertTrue(p.runs[0].bold)
        self.assertEqual(str(p.runs[0].font.color.rgb), 'A33D28')

    def test_links_follow_template_options(self):
        data = default_template()
        doc = build_document(render(recipe(), data, ISO, brand=BRAND))
        self.assertTrue(doc.paragraphs[0].hyperlinks)
        data['options'] = {'video_links': False, 'profile_links': False}
        doc = build_document(render(recipe(), data, ISO, brand=BRAND))
        self.assertFalse(any(p.hyperlinks for p in doc.paragraphs))

    def test_styled_link_keeps_link_look(self):
        data = default_template()
        data['sections'][0]['style'].update(font='Calibri', size=9, color='595959')
        doc = build_document(render(recipe(), data, ISO))
        link = doc.paragraphs[0].hyperlinks[0]
        props = link._hyperlink.find(qn('w:r')).find(qn('w:rPr'))
        self.assertEqual(props.find(qn('w:color')).get(qn('w:val')), '0563C1')
        self.assertEqual(props.find(qn('w:rFonts')).get(qn('w:ascii')), 'Calibri')
        self.assertEqual(props.find(qn('w:sz')).get(qn('w:val')), '18')


class BookmarkUpdates(unittest.TestCase):
    """ "Atualizar documento" finds the list by its bookmark, whatever the template says."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)

    def make(self, template, warning_row=True):
        row = recipe(approved=False, status='review', extraction_status='review')
        path = Path(save_document(row, template, ISO, self.root, automatic=True))
        row.update(file=str(path), export_warning=warning_row)
        row.update(snapshot(row, bullets=True))
        return row, path

    def test_custom_template_without_headings(self):
        data = default_template()
        data['sections'] = [section('title'), section('ingredients'), section('footer')]
        data['sections'][1]['text'] = 'O que vai na receita\n{ingredientes}\nDepois é só misturar.'
        data['sections'][1]['style'].update(font='Georgia', size=13, list='number', color='4F6228')
        row, path = self.make(data)
        doc = Document(path)
        doc.add_paragraph('Anotação feita no Word.')
        doc.save(path)
        row['ingredients'] = '4 OVOS\n- sal a gosto'
        update_ingredient_section(path, row, self.root / 'backups')
        doc = Document(path)
        texts = [p.text for p in doc.paragraphs]
        self.assertIn('Anotação feita no Word.', texts)
        self.assertNotIn('CONFERIR LISTA:', texts)
        items = [p for p in doc.paragraphs if p.style.name == 'List Number']
        self.assertEqual([p.text for p in items], ['4 ovos', 'sal a gosto'])
        for p in items:  # the new lines keep the section's look
            self.assertEqual(p.runs[0].font.name, 'Georgia')
            self.assertEqual(p.runs[0].font.size.pt, 13)
            self.assertEqual(str(p.runs[0].font.color.rgb), '4F6228')
        self.assertEqual(texts[texts.index('sal a gosto') + 1], 'Depois é só misturar.')
        # It can be updated again: the bookmark moved to the new list.
        row['export_warning'] = False
        row.update(snapshot(row, bullets=True))
        row['ingredients'] = '5 ovos'
        update_ingredient_section(path, row, self.root / 'backups')
        self.assertEqual(
            [p.text for p in Document(path).paragraphs if p.style.name == 'List Number'], ['5 ovos']
        )

    def test_list_edited_in_word_is_refused(self):
        row, path = self.make(default_template())
        doc = Document(path)
        item = next(p for p in doc.paragraphs if p.text == '3 ovos')
        item.runs[0].text = '3 ovos caipiras'
        doc.save(path)
        before = path.read_bytes()
        row['ingredients'] = '4 ovos'
        with self.assertRaises(ListEdited) as caught:
            update_ingredient_section(path, row, self.root / 'backups')
        self.assertEqual(path.read_bytes(), before)
        self.assertIn('3 ovos caipiras', caught.exception.found)
        self.assertIn('3 ovos', caught.exception.expected)
        self.assertIsInstance(list_changes(path, row), ListEdited)

    def test_edited_list_replaced_only_when_she_chooses(self):
        row, path = self.make(default_template())
        doc = Document(path)
        texts = [p.text for p in doc.paragraphs]
        prep = texts.index('Modo de preparo')
        doc.paragraphs[prep + 1].text = 'Bata tudo e asse.'
        next(p for p in doc.paragraphs if p.text == '3 ovos').runs[0].text = '3 ovos grandes'
        doc.save(path)
        row['ingredients'] = '4 ovos'
        backup = update_ingredient_section(path, row, self.root / 'backups', replace_edits=True)
        texts = [p.text for p in Document(path).paragraphs]
        self.assertIn('4 ovos', texts)
        self.assertNotIn('3 ovos grandes', texts)
        self.assertIn('Bata tudo e asse.', texts)  # her method is never touched
        self.assertIn('3 ovos grandes', [p.text for p in Document(backup).paragraphs])

    def test_formatting_she_added_counts_as_an_edit(self):
        row, path = self.make(default_template())
        doc = Document(path)
        next(p for p in doc.paragraphs if p.text == '3 ovos').runs[0].bold = True
        doc.save(path)
        edited = list_changes(path, row)
        self.assertIsInstance(edited, ListEdited)
        self.assertTrue(edited.formatting)

    def test_untouched_list_has_no_changes(self):
        row, path = self.make(default_template())
        self.assertIsNone(list_changes(path, row))

    def test_old_documents_without_bookmark_still_update(self):
        r = recipe(approved=False, status='review', extraction_status='review')
        path = self.root / 'antigo.docx'
        legacy_engine.build(r, LEGACY_TEMPLATE, ISO, True, '', {}).save(path)
        r.update(file=str(path), export_warning=True)
        r.update(snapshot(r, bullets=True))
        r['ingredients'] = '6 ovos'
        update_ingredient_section(path, r, self.root / 'backups')
        self.assertEqual(
            [p.text for p in Document(path).paragraphs if p.style.name == 'List Bullet'], ['6 ovos']
        )


class Library(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.lib = TemplateLibrary(t.name)

    def test_builtin_is_listed_and_read_only(self):
        self.assertEqual(self.lib.names(), [BUILTIN_NAME])
        self.assertEqual(self.lib.get('modelo padrão'), default_template())
        with self.assertRaises(TemplateError):
            self.lib.delete(BUILTIN_NAME)
        with self.assertRaises(TemplateError):
            self.lib.rename(BUILTIN_NAME, 'Outro')
        with self.assertRaises(TemplateError):
            self.lib.save(dict(default_template()))

    def test_duplicate_rename_delete(self):
        first = self.lib.duplicate(BUILTIN_NAME)
        self.assertEqual(first['name'], MIGRATED_NAME)
        second = self.lib.duplicate(MIGRATED_NAME)
        self.assertEqual(second['name'], 'Cópia de Meu modelo')
        self.lib.rename('Cópia de Meu modelo', 'Receitas de festa')
        self.assertEqual(self.lib.names(), [BUILTIN_NAME, MIGRATED_NAME, 'Receitas de festa'])
        with self.assertRaisesRegex(TemplateError, 'Já existe'):
            self.lib.rename('Receitas de festa', 'meu MODELO')
        self.lib.delete('Receitas de festa')
        self.assertEqual(self.lib.names(), [BUILTIN_NAME, MIGRATED_NAME])
        self.assertEqual(len(list(self.lib.folder.glob('*.json'))), 1)

    def test_save_load_round_trip_keeps_styles(self):
        data = custom(font='Garamond', size=14, italic=True, highlight='E2EFDA')
        data['options']['video_links'] = False
        self.lib.save(data)
        loaded = self.lib.get(data['name'])
        self.assertEqual(loaded, clean_template(data))
        self.assertEqual(loaded['sections'][3]['style']['font'], 'Garamond')

    def test_names_with_unsafe_characters(self):
        data = custom()
        data['name'] = 'Bolos: doces/salgados?'
        self.lib.save(data)
        self.assertIn('Bolos: doces/salgados?', self.lib.names())
        self.assertTrue(all(p.parent == self.lib.folder for p in self.lib.folder.glob('*.json')))

    def test_damaged_or_newer_files_are_skipped(self):
        self.lib.folder.mkdir()
        (self.lib.folder / 'quebrado.json').write_text('{nao é json', encoding='utf-8')
        future = dict(custom(), version=99, name='Do futuro')
        (self.lib.folder / 'futuro.json').write_text(json.dumps(future), encoding='utf-8')
        self.assertEqual(self.lib.names(), [BUILTIN_NAME])
        self.assertEqual(self.lib.resolve('Do futuro'), default_template())
        self.assertTrue((self.lib.folder / 'quebrado.json').exists())  # never deleted behind the user's back


class Validation(unittest.TestCase):
    def test_needs_ingredients(self):
        data = custom()
        data['sections'] = [section('title')]
        with self.assertRaisesRegex(TemplateError, 'ingredientes'):
            clean_template(data)
        self.assertTrue(problems(data))

    def test_unknown_values_fall_back(self):
        data = custom()
        data['sections'][0]['style'].update(font='Comic Sans', color='FF00FF', align='diagonal', bold='sim')
        data['sections'][0]['kind'] = 'misterio'
        cleaned = clean_template(data)
        style = cleaned['sections'][0]['style']
        self.assertEqual(
            (style['font'], style['color'], style['align'], style['bold']), ('Arial', '', 'left', False)
        )
        self.assertEqual(cleaned['sections'][0]['kind'], 'text')

    def test_limits_and_names(self):
        data = custom()
        for name in ('', ' ', 'x' * 61, 'a\x07b'):
            with self.subTest(name=name), self.assertRaises(TemplateError):
                clean_template(dict(data, name=name))
        bad = custom()
        bad['sections'][0]['text'] = 'a\x00b'
        with self.assertRaises(TemplateError):
            clean_template(bad)
        many = custom()
        many['sections'] = many['sections'] * 4
        with self.assertRaises(TemplateError):
            clean_template(many)

    def test_problems_point_out_inline_ingredients(self):
        data = custom()
        data['sections'][4]['text'] = 'Ingredientes: {ingredientes}'
        self.assertTrue(any('sozinho' in p for p in problems(data)))


if __name__ == '__main__':
    unittest.main()


class Polish(unittest.TestCase):
    """3.3: numbering per section, headings keep their look on update, starters."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)

    def test_each_numbered_section_starts_at_one(self):
        data = classic_template()
        data['sections'][4]['style']['list'] = 'number'
        tips = section('text')
        tips['text'] = 'Dica A\nDica B'
        tips['style']['list'] = 'number'
        data['sections'].insert(6, tips)
        doc = build_document(render(recipe(), data, ISO))
        numbered = [p for p in doc.paragraphs if p.style.name == 'List Number']
        ids = [p._p.pPr.numPr.numId.val for p in numbered]
        self.assertEqual(len(set(ids[:3])), 1)
        self.assertEqual(len(set(ids[3:])), 1)
        self.assertNotEqual(ids[0], ids[3])
        num = doc.part.numbering_part.element.num_having_numId(ids[3])
        self.assertEqual(num.lvlOverride_lst[0].startOverride.val, 1)

    def test_headings_inside_the_list_keep_the_section_look(self):
        data = classic_template()
        data['sections'][4]['style'].update(font='Verdana', color='1F3864')
        row = recipe(ingredients='Para a massa:\n2 ovos')
        path = Path(save_document(row, data, ISO, self.root))
        row.update(file=str(path), export_warning=False)
        row.update(snapshot(row, bullets=True))
        row['ingredients'] = 'Para a massa:\n3 ovos\nPara a cobertura:\nchocolate'
        update_ingredient_section(path, row, self.root / 'b')
        doc = Document(path)
        for text in ('para a massa:', 'para a cobertura:'):
            p = next(x for x in doc.paragraphs if x.text == text)
            self.assertEqual(p.style.name, 'Normal')
            self.assertEqual(p.runs[0].font.name, 'Verdana')
            self.assertEqual(str(p.runs[0].font.color.rgb), '1F3864')
        items = [p.text for p in doc.paragraphs if p.style.name == 'List Bullet']
        self.assertEqual(items, ['3 ovos', 'chocolate'])

    def test_starters_are_valid_and_become_user_templates(self):
        from receitas.documents.templates import STARTERS, starter

        lib = TemplateLibrary(self.root)
        for key, (name, *_rest) in STARTERS.items():
            with self.subTest(key=key):
                clean_template(starter(key))
                self.assertEqual(lib.create_from_starter(key)['name'], name)
                build_document(render(recipe(), lib.get(name), ISO, author='Ana', brand=BRAND))
        self.assertEqual(lib.create_from_starter('simples')['name'], 'Simples (2)')


class Sharing(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.lib = TemplateLibrary(self.root / 'a')
        self.other = TemplateLibrary(self.root / 'b')

    def test_round_trip_between_two_computers(self):
        data = custom(font='Cambria', highlight='DDEBF7')
        self.lib.save(data)
        path = self.lib.export_to(data['name'], self.root / 'modelo.json')
        self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['app'], 'esquematizador-modelo')
        imported = self.other.import_from(path)
        self.assertEqual(imported['name'], data['name'])
        self.assertEqual(imported['sections'], clean_template(data)['sections'])
        self.assertNotIn(
            'app', json.loads(next(self.other.folder.glob('*.json')).read_text(encoding='utf-8'))
        )
        # The same file again gets a number instead of replacing hers.
        self.assertEqual(self.other.import_from(path)['name'], data['name'] + ' (2)')

    def test_builtin_can_be_shared_but_comes_back_with_another_name(self):
        path = self.lib.export_to(BUILTIN_NAME, self.root / 'padrao.json')
        self.assertEqual(self.other.import_from(path)['name'], 'Modelo importado')

    def test_wrong_files_are_explained(self):
        cases = {
            'texto.json': 'isto não é um modelo',
            'lista.json': '[1, 2]',
            'outro.json': '{"nome": "x"}',
            'sem-lista.json': json.dumps({'name': 'X', 'sections': [section('title')]}),
        }
        for name, content in cases.items():
            (self.root / name).write_text(content, encoding='utf-8')
            with self.subTest(name=name), self.assertRaises(TemplateError):
                self.lib.import_from(self.root / name)
        big = self.root / 'grande.json'
        big.write_text('{"sections": []}' + ' ' * 600_000, encoding='utf-8')
        with self.assertRaisesRegex(TemplateError, 'grande'):
            self.lib.import_from(big)
        self.assertEqual(self.lib.names(), [BUILTIN_NAME])
