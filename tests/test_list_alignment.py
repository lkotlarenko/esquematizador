"""Every part of a list sits at the same place, in Word and in Google Docs (3.18.2).

Google Docs moved the bullets of the second part of a recipe ("Para o recheio:") to the right: the
indentation was only implied (old one-level numbering, reached through the style). These checks read
the Word XML, as Google Docs does: each item must say its list, level and indentation, and the style
and the numbering definition must say the same.
"""

import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree

from docx import Document

from receitas.documents.lists import LEVELS
from receitas.documents.templates import classic_template, default_template
from receitas.documents.updater import snapshot, update_ingredient_section
from receitas.documents.writer import save_document
from tests import test_clean_documents

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
PARTS = (
    'Para a massa:\n2 ovos\n1 xícara de leite\n\nPara o recheio:\n200 g de queijo\nsal\n\n'
    'Para a cobertura:\n1 colher de mel\nnozes'
)
ITEMS = ['2 ovos', '1 xícara de leite', '200 g de queijo', 'sal', '1 colher de mel', 'nozes']


def xml(path, name):
    with zipfile.ZipFile(path) as package:
        return ElementTree.fromstring(package.read(f'word/{name}.xml'))


def val(element, path):
    found = element.find('/'.join(W + p for p in path.split('/'))) if element is not None else None
    return found.get(W + 'val') if found is not None else None


def indent(props):
    ind = props.find(W + 'ind') if props is not None else None
    return {k.removeprefix(W): v for k, v in ind.attrib.items()} if ind is not None else None


def listed(path, style='ListBullet'):
    """``[(text, ilvl, numId, indentation)]`` of every item, straight from document.xml."""
    out = []
    for p in xml(path, 'document').iter(W + 'p'):
        props = p.find(W + 'pPr')
        if val(props, 'pStyle') == style:
            text = ''.join(t.text or '' for t in p.iter(W + 't'))
            out.append((text, val(props, 'numPr/ilvl'), val(props, 'numPr/numId'), indent(props)))
    return out


def definition(path, num_id):
    """The numbering definition (``w:abstractNum``) behind a list."""
    numbering = xml(path, 'numbering')
    num = next(n for n in numbering.findall(W + 'num') if n.get(W + 'numId') == num_id)
    abstract = val(num, 'abstractNumId')
    return next(a for a in numbering.findall(W + 'abstractNum') if a.get(W + 'abstractNumId') == abstract)


class ListAlignment(unittest.TestCase):
    EXPECTED = {'left': '360', 'hanging': '360'}  # the bullet at the margin

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def recipe(self, ingredients=PARTS):
        row = test_clean_documents.CleanDocuments.saved_recipe(self)
        row.update(name='Torta', ingredients=ingredients)
        return row

    def make(self, template=None, row=None):
        row = row or self.recipe()
        path = Path(save_document(row, template or default_template(), '2026-12-10', self.root))
        return row, path

    def check(self, path, style='ListBullet', items=ITEMS):
        found = listed(path, style)
        self.assertEqual([x[0] for x in found], items)
        self.assertEqual({x[1] for x in found}, {'0'}, 'every item is at the first level')
        self.assertEqual(len({x[2] for x in found}), 1, 'every part belongs to the same list')
        for text, _, num_id, ind in found:
            self.assertIsNotNone(num_id, text)
            self.assertEqual(ind, self.EXPECTED, text)
        abstract = definition(path, found[0][2])
        levels = abstract.findall(W + 'lvl')
        self.assertEqual([x.get(W + 'ilvl') for x in levels], [str(n) for n in range(LEVELS)])
        self.assertEqual(indent(levels[0].find(W + 'pPr')), self.EXPECTED)
        self.assertFalse(list(abstract.iter(W + 'tabs')), 'no tab stop from Word 97')
        self.assertEqual(val(abstract, 'multiLevelType'), 'hybridMultilevel')
        kept = next(s for s in xml(path, 'styles').iter(W + 'style') if s.get(W + 'styleId') == style)
        self.assertEqual(indent(kept.find(W + 'pPr')), self.EXPECTED)
        self.assertEqual(val(kept, 'pPr/numPr/ilvl'), '0')

    def test_bullets_of_every_part_have_the_same_alignment(self):
        self.check(self.make()[1])

    def test_headings_between_the_parts_are_not_list_items(self):
        _, path = self.make()
        for p in xml(path, 'document').iter(W + 'p'):
            if ''.join(t.text or '' for t in p.iter(W + 't')).lower().startswith('para '):
                props = p.find(W + 'pPr')
                if val(props, 'pStyle') != 'ListBullet':
                    self.assertTrue(props is None or props.find(W + 'numPr') is None)
                    self.assertIsNone(indent(props))

    def test_numbered_parts_have_the_same_alignment(self):
        template = classic_template()
        template['sections'][4]['style']['list'] = 'number'
        self.check(self.make(template)[1], 'ListNumber')

    def test_numbered_steps_in_two_sections_have_the_same_alignment(self):
        template = classic_template()
        for text in ('Misture tudo\nAsse', 'Bata o creme\nCubra'):
            section = dict(template['sections'][0], text=text)
            section['style'] = dict(section['style'], list='number')
            template['sections'].append(section)
        found = listed(self.make(template)[1], 'ListNumber')
        self.assertEqual(len(found), 4)
        self.assertEqual({x[1] for x in found}, {'0'})
        self.assertEqual([x[3] for x in found], [self.EXPECTED] * 4)
        self.assertNotEqual(found[0][2], found[2][2], 'each section still counts from 1')

    def test_the_paragraph_properties_are_in_the_order_word_requires(self):
        order = ['pStyle', 'numPr', 'tabs', 'spacing', 'ind', 'contextualSpacing', 'jc', 'rPr']
        template = default_template()
        for section in template['sections']:
            section['style']['align'] = 'justify'
        _, path = self.make(template)
        for name in ('document', 'styles', 'numbering'):
            for props in xml(path, name).iter(W + 'pPr'):
                tags = [c.tag.removeprefix(W) for c in props if c.tag.removeprefix(W) in order]
                self.assertEqual(tags, sorted(tags, key=order.index), name)

    def test_updating_a_document_keeps_the_alignment_in_every_part(self):
        row, path = self.make()
        row.update(file=str(path), export_warning=False)
        row.update(snapshot(row, bullets=True))
        row['ingredients'] = PARTS.replace('nozes', 'castanhas')
        update_ingredient_section(path, row, self.root / 'b')
        self.check(path, items=[*ITEMS[:-1], 'castanhas'])

    def old_document(self):
        """A document as 3.18.1 wrote it: the alignment is only implied."""
        with (
            mock.patch('receitas.documents.writer.prepare_lists'),
            mock.patch('receitas.documents.writer.place_item'),
        ):
            row, path = self.make()
        self.assertEqual([x[3] for x in listed(path)], [None] * len(ITEMS))
        row.update(file=str(path), export_warning=False)
        row.update(snapshot(row, bullets=True))
        return row, path

    def test_updating_a_document_from_an_earlier_version_fixes_its_alignment(self):
        row, path = self.old_document()
        row['ingredients'] = PARTS.replace('nozes', 'castanhas')
        update_ingredient_section(path, row, self.root / 'b')
        self.check(path, items=[*ITEMS[:-1], 'castanhas'])

    def test_an_alignment_chosen_in_word_is_kept(self):
        row, path = self.old_document()
        doc = Document(path)
        for p in doc.paragraphs:
            if p.style.name == 'List Bullet':
                p.paragraph_format.left_indent = 900000
        doc.save(path)
        mine = listed(path)[0][3]
        row['ingredients'] = PARTS.replace('nozes', 'castanhas')
        update_ingredient_section(path, row, self.root / 'b')
        self.assertEqual([x[3] for x in listed(path)], [mine] * len(ITEMS))


class NoFalseAlarm(unittest.TestCase):
    """The app never says "Você mudou a lista no Word" about a list nobody changed."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_a_list_typed_with_double_spaces_or_hidden_characters_updates_normally(self):
        from receitas.documents.updater import block_lines, list_changes

        for bullets in (True, False):
            template = classic_template()
            template['sections'][4]['style']['list'] = 'bullet' if bullets else 'none'
            row = test_clean_documents.CleanDocuments.saved_recipe(self)
            row.update(name=f'Bolo {bullets}', ingredients='2  ovos\n1 xícara ​de leite')
            path = Path(save_document(row, template, '2026-12-10', self.root))
            row.update(file=str(path), export_warning=False)
            row.update(snapshot(row, bullets=bullets))
            with self.subTest(bullets=bullets):
                self.assertIsNone(list_changes(path, row))
                # A note made by 3.18.1 still held the list as typed.
                row['document_block'] = block_lines(row['ingredients'], False, bullets=bullets)
                self.assertIsNone(list_changes(path, row))
                doc = Document(path)
                next(p for p in doc.paragraphs if p.text == '2 ovos').runs[0].text = '3 ovos'
                doc.save(path)
                self.assertIsNotNone(list_changes(path, row), 'a real change is still noticed')


if __name__ == '__main__':
    unittest.main()
