"""3.23: more colors (and any exact one), the new magic words, the thin line after a part, and a
variable's "Se ficar em branco" text — with the Modelo Padrão byte-for-byte the same as in 3.22."""

from __future__ import annotations

import hashlib
import io
import json
import random
import tempfile
import unittest
import zipfile
from pathlib import Path

from receitas.documents.template import SAMPLE_RECIPE, ingredient_count, render, render_text
from receitas.documents.templates import (
    COLORS,
    TemplateLibrary,
    clean_template,
    color_name,
    contrast_on_white,
    default_template,
    plain,
)
from receitas.documents.variables import (
    VariableError,
    VariableLibrary,
    check_name,
    clean_variable,
    copy_name,
    fallbacks,
)
from receitas.documents.writer import build_document

ISO = '2026-12-20'  # a Sunday
BRAND = {'social_handle': '@exemplo', 'social_url': 'https://exemplo.invalid', 'social_text': 'Siga {perfil}'}
NO_PROFILE = {'social_handle': '', 'social_url': '', 'social_text': 'Siga {perfil}'}


def template(*sections):
    return clean_template({'name': 'Teste', 'sections': [plain('ingredients', '{ingredientes}'), *sections]})


def document_xml(paragraphs) -> str:
    buffer = io.BytesIO()
    build_document(paragraphs).save(buffer)
    return zipfile.ZipFile(buffer).read('word/document.xml').decode('utf-8')


class ModeloPadraoIsUntouched(unittest.TestCase):
    """Hashes taken from v3.22.0's own code (data, filled paragraphs and the Word XML)."""

    VARIABLES = {
        '{intro_do_como_fazer}': 'Para a receita de {receita}, você vai seguir {adverbio} o passo a passo, '
        '{verbo_usar} os seguintes ingredientes:',
        '{adverbio}': 'direitinho',
        '{verbo_usar}': 'usando',
    }

    def test_its_data(self):
        data = json.dumps(default_template(), sort_keys=True, ensure_ascii=False).encode()
        self.assertEqual(
            hashlib.sha256(data).hexdigest(),
            'bae291412891846018f71399f878cae6e5cc584c02468047a23b211f8062b54b',
        )

    def test_what_it_makes(self):
        paragraphs = render(
            SAMPLE_RECIPE,
            default_template(),
            ISO,
            author='Pessoa Exemplo',
            brand=BRAND,
            variables=self.VARIABLES,
        )
        shape = repr([(p.text, sorted(p.style.items()), p.role, sorted(p.links.items())) for p in paragraphs])
        self.assertEqual(
            hashlib.sha256(shape.encode()).hexdigest(),
            '91ae44364b3aa0688f51fd42b593502b068cad34472d9ad4bcf58573f03068a6',
        )
        self.assertEqual(
            hashlib.sha256(document_xml(paragraphs).encode()).hexdigest(),
            '40d5aba5dd9ca82af295d5985e01950de77c8c1d38ac8640a78957a8d940937c',
        )


class Colors(unittest.TestCase):
    def test_every_color_reads_well_on_white_paper(self):
        self.assertGreaterEqual(len(COLORS), 16)
        for value, name in COLORS:
            with self.subTest(name=name):
                self.assertGreaterEqual(contrast_on_white(value), 4.5)
                self.assertTrue(name and name[0].isupper())
        self.assertEqual(len({v for v, _ in COLORS}), len(COLORS))
        self.assertEqual(len({n for _, n in COLORS}), len(COLORS))

    def test_the_colors_of_earlier_versions_are_all_still_there(self):
        for old in ('404040', '595959', '7B2D26', 'A0522D', '4F6228', '1F3864', '5C4033'):
            self.assertIn(old, dict(COLORS))

    def test_an_exact_color_is_kept_and_reaches_word(self):
        data = template(plain('text', 'Feito com carinho', color='14532d'))
        self.assertEqual(data['sections'][1]['style']['color'], '14532D')
        self.assertEqual(color_name('14532D'), 'Sua cor')
        self.assertEqual(color_name('7b2d26'), 'Vinho')
        xml = document_xml(render(SAMPLE_RECIPE, data, ISO, author='Pessoa'))
        self.assertIn('w:val="14532D"', xml)

    def test_a_broken_color_falls_back(self):
        for bad in ('verde', '12345', '#123456', 'GGGGGG'):
            data = template(plain('text', 'Oi', color=bad))
            self.assertEqual(data['sections'][1]['style']['color'], '')

    def test_pale_colors_are_told_apart(self):
        self.assertLess(contrast_on_white('F2E205'), 4.5)
        self.assertGreater(contrast_on_white(''), 20)


class NewWords(unittest.TestCase):
    def test_day_month_year_and_count(self):
        data = template(plain('text', '{dia_semana}, {mes} de {ano}: {total_ingredientes} ingredientes'))
        text = render_text(SAMPLE_RECIPE, data, ISO, author='Pessoa')
        self.assertIn('domingo, dezembro de 2026: 6 ingredientes', text)

    def test_part_titles_dont_count(self):
        self.assertEqual(
            ingredient_count('Massa:\n2 ovos\n1 xícara de leite\n\nRecheio:\n1 lata de creme'), 3
        )
        self.assertEqual(ingredient_count(''), 0)

    def test_a_variable_she_made_before_with_that_name_still_wins(self):
        data = template(plain('text', 'Hoje: {mes}'))
        text = render_text(SAMPLE_RECIPE, data, ISO, author='Pessoa', variables={'{mes}': 'mês das festas'})
        self.assertIn('Hoje: mês das festas', text)
        self.assertEqual(clean_variable({'name': 'mes', 'options': ['x']})['name'], 'mes')  # kept
        with self.assertRaises(VariableError):
            check_name('mes')  # but a new one can't take the name

    def test_a_deleted_variable_with_that_name_shows_the_new_word(self):
        with tempfile.TemporaryDirectory() as d:
            lib = VariableLibrary(d)
            lib.save([{'name': 'ano', 'options': ['x'], 'mode': 'bag'}])
            lib.save([])
            values, _ = lib.draw()
            self.assertNotIn('{ano}', values)
        data = template(plain('text', 'Em {ano}'))
        self.assertIn('Em 2026', render_text(SAMPLE_RECIPE, data, ISO, author='Pessoa', variables=values))


class Divider(unittest.TestCase):
    def test_a_line_after_the_part_in_word(self):
        data = template(plain('title', '{titulo}', divider=True), plain('text', 'Depois'))
        paragraphs = render(SAMPLE_RECIPE, data, ISO, author='Pessoa')
        roles = [p.role for p in paragraphs]
        self.assertEqual(roles.count('divider'), 1)
        self.assertEqual(paragraphs[roles.index('divider') - 1].text, SAMPLE_RECIPE['name'])
        xml = document_xml(paragraphs)
        self.assertIn(
            '<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="BFBFBF"/></w:pBdr>', xml
        )

    def test_off_means_the_template_is_saved_as_before(self):
        data = template(plain('title', '{titulo}', divider=False))
        self.assertNotIn('divider', data['sections'][1]['style'])
        self.assertNotIn('divider', [p.role for p in render(SAMPLE_RECIPE, data, ISO, author='Pessoa')])

    def test_an_empty_part_draws_no_line(self):
        data = template(plain('text', '{perfil}', divider=True))
        self.assertNotIn(
            'divider', [p.role for p in render(SAMPLE_RECIPE, data, ISO, author='P', brand=NO_PROFILE)]
        )


class IfEmpty(unittest.TestCase):
    def test_her_text_instead_of_leaving_the_line_out(self):
        data = template(plain('text', '{convite}'))
        values = {
            '{convite}': 'Siga {perfil}!',
            **fallbacks([{'name': 'convite', 'fallback': 'Bom apetite!'}]),
        }
        without = render_text(SAMPLE_RECIPE, data, ISO, author='P', brand=NO_PROFILE, variables=values)
        self.assertIn('Bom apetite!', without)
        self.assertNotIn('Siga', without)
        with_profile = render_text(SAMPLE_RECIPE, data, ISO, author='P', brand=BRAND, variables=values)
        self.assertIn('Siga @exemplo!', with_profile)
        self.assertNotIn('Bom apetite!', with_profile)

    def test_without_it_the_line_is_left_out_as_before(self):
        data = template(plain('text', 'Linha: {convite}'))
        text = render_text(
            SAMPLE_RECIPE, data, ISO, author='P', brand=NO_PROFILE, variables={'{convite}': ''}
        )
        self.assertNotIn('Linha', text)

    def test_it_is_saved_only_when_written(self):
        self.assertNotIn('fallback', clean_variable({'name': 'a', 'options': ['x'], 'fallback': '  '}))
        self.assertEqual(clean_variable({'name': 'a', 'options': [], 'fallback': ' Oi '})['fallback'], 'Oi')

    def test_testar_follows_the_way_of_choosing(self):
        with tempfile.TemporaryDirectory() as d:
            lib = VariableLibrary(d)
            var = {'name': 'a', 'options': ['um', 'dois', ''], 'mode': 'order', 'fallback': 'nada'}
            self.assertEqual(lib.upcoming(var, 3), ['um', 'dois', 'um'])
            bag = lib.upcoming(dict(var, mode='bag', options=['a', 'b', 'c']), 3, random.Random(1))
            self.assertEqual(sorted(bag), ['a', 'b', 'c'])  # every option once before any repeats
            self.assertEqual(lib.upcoming(dict(var, options=[]), 1), ['nada'])

    def test_a_copy_gets_a_free_name(self):
        self.assertEqual(copy_name('intro', ['intro']), 'intro_copia')
        self.assertEqual(copy_name('intro', ['intro', 'intro_copia']), 'intro_copia_2')
        self.assertLessEqual(len(copy_name('a' * 30, [])), 30)


class OlderFiles(unittest.TestCase):
    def test_a_template_saved_by_3_22_opens_and_saves_unchanged(self):
        old = {
            'version': 1,
            'name': 'Meu antigo',
            'options': {'video_links': True, 'profile_links': True},
            'sections': [
                {
                    'kind': 'title',
                    'text': '{titulo}',
                    'style': {**plain('title', '')['style'], 'color': '7B2D26'},
                },
                {'kind': 'ingredients', 'text': '{ingredientes}', 'style': plain('ingredients', '')['style']},
            ],
        }
        self.assertEqual(clean_template(json.loads(json.dumps(old))), old)
        with tempfile.TemporaryDirectory() as d:
            lib = TemplateLibrary(Path(d))
            lib.save(old)
            self.assertEqual(lib.get('Meu antigo'), old)


if __name__ == '__main__':
    unittest.main()
