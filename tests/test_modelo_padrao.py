"""The built-in "Modelo Padrão" (3.16): its parts, its look, its variable, and real documents made with it."""

import tempfile
import unittest
from pathlib import Path

from docx import Document

from receitas.documents.templates import (
    BUILTIN_NAME,
    HEADING_BLUE,
    TemplateLibrary,
    clean_template,
    default_template,
    ingredient_case,
    list_style,
    section,
)
from receitas.documents.writer import save_document
from receitas.domain.parsing import parse_email

PARTS = [
    ('video', '{link}\n\nCanal {canal}'),
    ('title', '{titulo}'),
    ('text', 'Como fazer {receita}'),
    ('text', '{intro_do_como_fazer}'),
    ('text', '{ingredientes_linha}'),
    ('text', 'Ingredientes da receita de {receita}'),
    ('ingredients', '{ingredientes}'),
    ('preparation', 'Modo de preparo'),
    ('text', '{preparo}'),
    ('text', '{divulgacao}'),
    ('text', 'SUBTITULO'),
    ('footer', 'Receita escrita por {autor} em {data}.'),
    ('footer', 'Referência:\n{link}'),
]


class Shape(unittest.TestCase):
    def test_parts_in_order(self):
        data = default_template()
        self.assertEqual(data['name'], BUILTIN_NAME)
        self.assertEqual([(s['kind'], s['text']) for s in data['sections']], PARTS)
        self.assertEqual(clean_template(data), data, 'valid as saved')

    def test_look(self):
        sections = default_template()['sections']
        self.assertTrue(all(s['style']['font'] == 'Calibri' for s in sections))
        headings = [sections[i]['style'] for i in (2, 5, 7)]
        for style in headings:
            self.assertEqual((style['size'], style['bold'], style['color']), (13, True, HEADING_BLUE))
            self.assertFalse(style['blank_after'], 'the heading sits right above its content')
        self.assertEqual(sections[3]['style']['size'], 11)  # the intro
        self.assertEqual(sections[4]['style']['case'], 'lower')  # the ingredients in one line
        self.assertTrue(all(s.get('title') for s in sections), 'every part has a name in the list')
        self.assertEqual(
            [v['name'] for v in default_template()['variaveis']],
            ['intro_do_como_fazer', 'adverbio', 'verbo_usar'],
        )
        self.assertEqual(list_style(default_template()), 'bullet')
        self.assertEqual(ingredient_case(default_template()), 'lower')

    def test_a_copy_is_a_fresh_copy(self):
        a = default_template()
        a['sections'][0]['text'] = 'mudado'
        self.assertNotEqual(default_template()['sections'][0]['text'], 'mudado')


class Documents(unittest.TestCase):
    def test_a_real_document_is_signed_with_her_name(self):
        row = parse_email('https://youtu.be/Abc123xyz_0 (Bolo de Fubá)')[0][0]
        row.update(
            channel='Cozinha Exemplo',
            ingredients='2 OVOS\n1 Xícara de Açúcar',
            status='grounded',
            approved=True,
        )
        with tempfile.TemporaryDirectory() as d:
            path = save_document(row, default_template(), '2026-12-01', d, author='Pessoa Exemplo')
            doc = Document(path)
        texts = [p.text for p in doc.paragraphs]
        self.assertIn('Canal Cozinha Exemplo', texts)
        self.assertIn('Receita escrita por Pessoa Exemplo em 01/12/2026.', texts)
        self.assertIn('2 ovos', texts)  # ingredients in lowercase, as a bulleted list
        bullets = [p for p in doc.paragraphs if p.style.name == 'List Bullet']
        self.assertEqual([p.text for p in bullets], ['2 ovos', '1 xícara de açúcar'])
        heading = next(p for p in doc.paragraphs if p.text == 'Ingredientes da receita de bolo de fubá')
        run = heading.runs[0]
        self.assertTrue(run.bold)
        self.assertEqual(
            (run.font.name, run.font.size.pt, str(run.font.color.rgb)), ('Calibri', 13, HEADING_BLUE)
        )


class UserTemplates(unittest.TestCase):
    def test_her_own_templates_are_left_exactly_as_they_were(self):
        with tempfile.TemporaryDirectory() as d:
            lib = TemplateLibrary(Path(d))
            mine = lib.duplicate(BUILTIN_NAME, 'Meu modelo')
            mine['sections'][0]['style']['font'] = 'Georgia'
            lib.save(mine, old_name='Meu modelo')
            self.assertEqual(lib.get('Meu modelo')['sections'][0]['style']['font'], 'Georgia')
            self.assertEqual(lib.get(BUILTIN_NAME), default_template())

    def test_a_new_part_takes_the_templates_letter(self):
        self.assertEqual(section('text', default_template())['style']['font'], 'Calibri')
        self.assertEqual(section('text')['style']['font'], 'Arial')  # nothing to follow: the general default


if __name__ == '__main__':
    unittest.main()
