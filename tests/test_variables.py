"""Minhas variáveis: names, the three ways of choosing, previews, deleted variables and documents."""

import random
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from receitas.documents.template import SAMPLE_RECIPE, render_text
from receitas.documents.templates import default_template, plain
from receitas.documents.variables import (
    VariableError,
    VariableLibrary,
    check_name,
    clean_variables,
    make_name,
    missing,
    pick,
    rename_in_text,
)


def template_with(*lines):
    data = default_template()
    data['sections'] = [plain('text', line) for line in lines]
    return data


class NameTests(unittest.TestCase):
    def test_names_are_made_plain(self):
        self.assertEqual(make_name('Introdução do Vídeo'), 'introducao_do_video')
        self.assertEqual(make_name('  2 dicas!  '), 'dicas')
        self.assertEqual(check_name('Despedida'), 'despedida')

    def test_bad_names_are_explained(self):
        for text, taken in (
            ('', ()),
            ('!!!', ()),
            ('título', ()),
            ('intro', ('intro',)),
            ('minúsculas', ()),  # already a case tag ({minúsculas}…{/minúsculas})
            ('Maiusculas', ()),
        ):
            with self.subTest(text=text), self.assertRaises(VariableError) as caught:
                check_name(text, taken)
            self.assertNotIn('Error', str(caught.exception))

    def test_damaged_file_contents_are_cleaned(self):
        data = {
            'variables': [
                {'name': 'intro', 'options': ['Oi', 3, None], 'mode': 'qualquer'},
                {'name': 'intro', 'options': ['repetida']},
                {'name': 'autor', 'options': ['reservado']},
                'lixo',
            ]
        }
        self.assertEqual(clean_variables(data), [{'name': 'intro', 'options': ['Oi'], 'mode': 'bag'}])
        self.assertEqual(clean_variables('lixo'), [])


class PickTests(unittest.TestCase):
    def var(self, mode, options=('A', 'B', 'C')):
        return {'name': 'intro', 'options': list(options), 'mode': mode}

    def run_many(self, var, n, seed=1):
        rng, state, out = random.Random(seed), None, []
        for _ in range(n):
            value, state = pick(var, state, rng)
            out.append(value)
        return out

    def test_bag_uses_every_option_before_repeating_and_never_twice_in_a_row(self):
        for seed in range(30):
            out = self.run_many(self.var('bag'), 30, seed)
            for start in range(0, 30, 3):
                self.assertEqual(sorted(out[start : start + 3]), ['A', 'B', 'C'])
            self.assertFalse(any(a == b for a, b in zip(out, out[1:], strict=False)), out)

    def test_order_goes_round(self):
        self.assertEqual(self.run_many(self.var('order'), 7), ['A', 'B', 'C', 'A', 'B', 'C', 'A'])

    def test_random_uses_all_options(self):
        self.assertEqual(set(Counter(self.run_many(self.var('random'), 200))), {'A', 'B', 'C'})

    def test_single_option_is_a_snippet_and_empty_is_empty(self):
        self.assertEqual(self.run_many(self.var('bag', ['Sempre']), 3), ['Sempre'] * 3)
        self.assertEqual(self.run_many(self.var('order', ['', '  ']), 2), ['', ''])

    def test_options_changed_since_last_time(self):
        var = self.var('bag')
        _, state = pick(var, None, random.Random(2))
        var['options'] = ['X', 'Y']
        value, state = pick(var, state, random.Random(2))
        self.assertIn(value, ('X', 'Y'))


class LibraryTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        self.lib = VariableLibrary(self.home)
        self.lib.save([{'name': 'intro', 'options': ['Oi!', 'Olá!'], 'mode': 'order'}])

    def test_documents_move_forward_previews_do_not(self):
        for _ in range(5):
            self.lib.sample()
        self.assertEqual(self.lib.resolve()['{intro}'], 'Oi!')
        self.lib.sample()
        self.assertEqual(VariableLibrary(self.home).resolve()['{intro}'], 'Olá!')

    def test_a_document_that_failed_uses_up_nothing(self):
        values, _rotation = self.lib.draw()  # the document then failed: nothing committed
        self.assertEqual(values['{intro}'], 'Oi!')
        values, rotation = self.lib.draw()
        self.assertEqual(values['{intro}'], 'Oi!')  # the same option again
        self.lib.commit(rotation)
        self.assertEqual(self.lib.draw()[0]['{intro}'], 'Olá!')

    def test_deleted_and_renamed_names_are_remembered(self):
        self.lib.save([{'name': 'saudacao', 'options': ['Oi!'], 'mode': 'bag'}])
        self.assertEqual(self.lib.retired(), ['intro'])
        self.assertEqual(self.lib.resolve()['{intro}'], '')
        self.lib.save([{'name': 'intro', 'options': ['De volta'], 'mode': 'bag'}])
        self.assertNotIn('intro', self.lib.retired())

    def test_the_file_is_read_again_only_when_it_changed(self):
        from unittest.mock import patch

        from receitas.documents import variables as module

        self.lib.load()
        with patch.object(module, 'read_json', wraps=module.read_json) as reads:
            for _ in range(20):  # the editor asks on every keystroke
                self.lib.load()
                self.lib.retired()
            self.assertEqual(reads.call_count, 0)
            VariableLibrary(self.home).save([{'name': 'intro', 'options': ['Mudou'], 'mode': 'bag'}])
            self.assertEqual(self.lib.load()[0]['options'], ['Mudou'])  # another window saved: read again
            self.assertGreaterEqual(reads.call_count, 1)

    def test_unreadable_file_means_no_variables(self):
        self.lib.path.write_text('{quebrado', encoding='utf-8')
        self.assertEqual(self.lib.load(), [])
        self.assertEqual(self.lib.resolve(), {})


class RenderTests(unittest.TestCase):
    def test_variables_fill_in_and_snippets_can_have_several_words(self):
        text = render_text(
            SAMPLE_RECIPE,
            template_with('{intro} {titulo}', '{ingredientes}', '{assinatura}'),
            '2026-05-10',
            variables={'{intro}': 'Olha só:', '{assinatura}': 'Com carinho, da cozinha'},
        )
        self.assertTrue(text.startswith('Olha só: Bolo de cenoura'))
        self.assertTrue(text.endswith('Com carinho, da cozinha'))

    def test_deleted_or_empty_variable_leaves_its_line_out(self):
        text = render_text(
            SAMPLE_RECIPE,
            template_with('{titulo}', 'Hoje: {dica}', '{ingredientes}'),
            '2026-05-10',
            variables={'{dica}': ''},
        )
        self.assertNotIn('Hoje', text)
        self.assertNotIn('{dica}', text)

    def test_words_that_were_never_variables_stay_as_typed(self):
        text = render_text(SAMPLE_RECIPE, template_with('{titulo}', '{nada}', '{ingredientes}'), '2026-05-10')
        self.assertIn('{nada}', text)

    def test_existing_templates_render_exactly_as_before(self):
        before = render_text(SAMPLE_RECIPE, default_template(), '2026-05-10', author='Pessoa Exemplo')
        after = render_text(
            SAMPLE_RECIPE,
            default_template(),
            '2026-05-10',
            author='Pessoa Exemplo',
            variables={'{intro}': 'x'},
        )
        self.assertEqual(before, after)

    def test_a_variable_cannot_replace_a_built_in_word(self):
        text = render_text(
            SAMPLE_RECIPE,
            template_with('{titulo}', '{ingredientes}'),
            '2026-05-10',
            variables={'{titulo}': 'X'},
        )
        self.assertTrue(text.startswith('Bolo de cenoura'))

    def test_built_in_words_inside_her_options_are_filled_in(self):
        text = render_text(
            SAMPLE_RECIPE,
            template_with('{intro}', '{ingredientes}', '{fim}'),
            '2026-05-10',
            author='Pessoa Exemplo',
            variables={'{intro}': 'Hoje tem {receita} do {canal}!', '{fim}': 'Por {autor}, {data}. {outra}'},
        )
        self.assertTrue(
            text.startswith('Hoje tem bolo de cenoura com cobertura de chocolate do Cozinha'), text
        )
        self.assertIn('Por Pessoa Exemplo, 10/05/2026. {outra}', text)  # never another variable
        self.assertNotIn('{receita}', text)

    def test_option_with_an_empty_name_leaves_its_line_out(self):
        text = render_text(
            SAMPLE_RECIPE,
            template_with('{titulo}', '{ingredientes}', '{fim}'),
            '2026-05-10',
            author='',
            variables={'{fim}': 'Receita de {autor}'},
        )
        self.assertNotIn('Receita de', text)

    def test_link_inside_an_option_is_a_real_link(self):
        from receitas.documents.template import render

        paragraphs = render(
            SAMPLE_RECIPE,
            template_with('{titulo}', '{ingredientes}', '{fonte}'),
            '2026-05-10',
            variables={'{fonte}': 'Vídeo: {link}'},
        )
        last = paragraphs[-1]
        self.assertIn('youtube.com/watch?v=AbCdEfGhIjK', last.text)
        self.assertTrue(last.links)

    def test_her_variables_inside_her_variables(self):
        text = render_text(
            SAMPLE_RECIPE,
            template_with('{intro}', '{ingredientes}'),
            '2026-05-10',
            variables={
                '{intro}': 'Olá! {saudacao} Vamos fazer {receita}.',
                '{saudacao}': 'Bom dia, {apelido}!',
                '{apelido}': 'gente',
            },
        )
        self.assertTrue(text.startswith('Olá! Bom dia, gente! Vamos fazer bolo de cenoura'), text)

    def test_a_circle_never_hangs_and_is_left_blank(self):
        import time

        started = time.monotonic()
        text = render_text(
            SAMPLE_RECIPE,
            template_with('Antes {a} depois', '{ingredientes}', '{eu}'),
            '2026-05-10',
            variables={'{a}': 'A[{b}]', '{b}': 'B[{a}]', '{eu}': 'eu mesmo: {eu}.'},
        )
        self.assertLess(time.monotonic() - started, 2)
        self.assertIn('Antes A[B[]] depois', text)  # back at {a}: blank there
        self.assertIn('eu mesmo: .', text)
        self.assertNotIn('{a}', text)

    def test_nesting_stops_after_four_levels(self):
        values = {
            '{n1}': '1{n2}',
            '{n2}': '2{n3}',
            '{n3}': '3{n4}',
            '{n4}': '4{n5}',
            '{n5}': '5{n6}',
            '{n6}': '6',
        }
        text = render_text(
            SAMPLE_RECIPE, template_with('{n1}', '{ingredientes}'), '2026-05-10', variables=values
        )
        self.assertTrue(text.startswith('1234'), text)
        self.assertNotIn('5', text.split('\n')[0])

    def test_a_line_whose_nested_variable_is_empty_is_left_out(self):
        text = render_text(
            SAMPLE_RECIPE,
            template_with('{titulo}', 'Dica: {dica}', '{ingredientes}'),
            '2026-05-10',
            variables={'{dica}': '{vazia}', '{vazia}': ''},
        )
        self.assertNotIn('Dica', text)

    def test_the_list_never_comes_in_through_a_variable(self):
        text = render_text(
            SAMPLE_RECIPE,
            template_with('{titulo}', '{ingredientes}', '{fim}'),
            '2026-05-10',
            variables={'{fim}': 'Veja {ingredientes} e {preparo}'},
        )
        self.assertIn('Veja {ingredientes} e {preparo}', text)

    def test_notes_about_nesting(self):
        from receitas.documents.variables import nesting_notes

        variables = [
            {'name': 'a', 'options': ['{b}'], 'mode': 'bag'},
            {'name': 'b', 'options': ['{a} e {sumiu}'], 'mode': 'bag'},
            {'name': 'c', 'options': ['{minusculas}x{/minusculas} {velha}'], 'mode': 'bag'},
        ]
        notes = nesting_notes(variables, retired=['velha'])
        self.assertTrue(any('{b} usa {sumiu}' in n for n in notes), notes)
        self.assertTrue(any('usam uma à outra' in n for n in notes), notes)
        self.assertEqual(sum('usam uma à outra' in n for n in notes), 1)  # one circle, said once
        self.assertFalse(any('minusculas' in n or 'velha' in n for n in notes), notes)

    def test_editor_notes_and_rename(self):
        data = template_with('{intro}', '{ingredientes}', '{velha}', '{nada}')
        self.assertEqual(missing(data, ['velha']), ['{velha}'])
        self.assertEqual(rename_in_text('{intro} e {intro_2}', 'intro', 'oi'), '{oi} e {intro_2}')


class DocumentTests(unittest.TestCase):
    def test_word_document_gets_the_chosen_value(self):
        from docx import Document

        from receitas.documents.writer import save_document

        with tempfile.TemporaryDirectory() as d:
            recipe = dict(SAMPLE_RECIPE, approved=True, status='approved', evidence=[])
            path = save_document(
                recipe,
                template_with('{intro}', '{titulo}', '{ingredientes}'),
                '2026-05-10',
                d,
                author='Pessoa Exemplo',
                variables={'{intro}': 'Oi, gente!'},
            )
            texts = [p.text for p in Document(path).paragraphs]
        self.assertEqual(texts[0], 'Oi, gente!')


if __name__ == '__main__':
    unittest.main()
