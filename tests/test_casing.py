"""Letter case per section and wrapping tags: same result in preview, Word and updates."""

import tempfile
import unittest
from pathlib import Path

from docx import Document

from receitas.documents.casing import apply_case, apply_to_pieces, problems, spans, strip_tags
from receitas.documents.template import render, render_text
from receitas.documents.templates import classic_template, clean_template, ingredient_case
from receitas.documents.updater import snapshot, update_ingredient_section
from receitas.documents.writer import build_document, save_document

ISO = '2026-11-25'


BRAND = {
    'social_handle': '@Perfil_Exemplo',
    'social_url': 'https://exemplo.com/p',
    'social_text': 'Siga {perfil}!',
}


def recipe(**extra):
    r = {
        'id': 'AbCdEfGhIjK',
        'name': 'pão de açúcar da vó',
        'channel': 'Cozinha Ágil',
        'ingredients': 'Para a massa:\n2 OVOS\nAçúcar a gosto\n1 xícara de óleo',
        'approved': True,
    }
    r.update(extra)
    return r


class Modes(unittest.TestCase):
    def test_each_mode_with_accents(self):
        text = 'ação Única de Maçã'
        self.assertEqual(apply_case(text, 'original'), text)
        self.assertEqual(apply_case(text, 'upper'), 'AÇÃO ÚNICA DE MAÇÃ')
        self.assertEqual(apply_case(text, 'lower'), 'ação única de maçã')
        self.assertEqual(apply_case(text, 'sentence'), 'Ação única de maçã')
        self.assertEqual(apply_case(text, 'first'), 'Ação Única de Maçã')

    def test_first_letter_rules(self):
        self.assertEqual(apply_case('2 ovos', 'sentence'), '2 ovos')  # starts with a number: unchanged
        self.assertEqual(apply_case('🍰 bolo FOFO', 'sentence'), '🍰 Bolo fofo')
        self.assertEqual(apply_case('"é hoje"', 'first'), '"É hoje"')
        self.assertEqual(apply_case('', 'upper'), '')

    def test_protected_pieces_never_change(self):
        pieces = [('veja ', False), ('https://youtu.be/AbC', True), (' agora', False)]
        self.assertEqual(apply_to_pieces(pieces, 'upper'), ['VEJA ', 'https://youtu.be/AbC', ' AGORA'])
        self.assertEqual(
            apply_to_pieces([('https://x', True), (' Texto', False)], 'sentence'), ['https://x', ' texto']
        )


class Tags(unittest.TestCase):
    def test_spans_and_accent_insensitive_names(self):
        line = 'Receita {MAIÚSCULAS}de {titulo}{/maiusculas} e {Primeira Maiúscula}fim'
        self.assertEqual(
            spans(line), [(None, 'Receita '), ('upper', 'de {titulo}'), (None, ' e '), ('sentence', 'fim')]
        )
        self.assertEqual(strip_tags(line), 'Receita de {titulo} e fim')
        self.assertEqual(strip_tags('{não é tag} {x}'), '{não é tag} {x}')

    def test_problems(self):
        self.assertEqual(problems('{MAIÚSCULAS}oi{/MAIÚSCULAS}'), [])
        self.assertIn('Faltou fechar', problems('{minúsculas}oi')[0])
        self.assertIn('não foi aberto', problems('oi{/MAIÚSCULAS}')[0])


class Rendering(unittest.TestCase):
    def template(self, changes):
        data = classic_template()  # these checks address sections by their place in the classic layout
        for index, (text, case) in changes.items():
            if text is not None:
                data['sections'][index]['text'] = text
            data['sections'][index]['style']['case'] = case
        return clean_template(dict(data, name='Teste'))

    def test_section_case_on_title_and_list_items(self):
        data = self.template({1: (None, 'upper'), 4: (None, 'upper')})
        lines = render_text(recipe(), data, ISO, warning=True).split('\n')
        self.assertIn('PÃO DE AÇÚCAR DA VÓ', lines)
        self.assertIn('2 OVOS', lines)
        self.assertIn('AÇÚCAR A GOSTO', lines)
        self.assertIn('CONFERIR LISTA:', lines)  # the program's own warning stays as it is
        self.assertIn('INGREDIENTES DA RECEITA DE PÃO DE AÇÚCAR DA VÓ', lines)

    def test_links_and_profile_keep_their_letters(self):
        data = self.template({0: (None, 'upper'), 6: ('{divulgacao} — {perfil}', 'upper')})
        paragraphs = render(recipe(), data, ISO, brand=BRAND)
        self.assertEqual(paragraphs[0].text, 'https://www.youtube.com/watch?v=AbCdEfGhIjK')
        self.assertEqual(paragraphs[1].text, 'COZINHA ÁGIL')
        promo = next(p for p in paragraphs if '@Perfil_Exemplo' in p.text)
        self.assertEqual(promo.text, 'SIGA @Perfil_Exemplo! — @Perfil_Exemplo')
        doc = build_document(paragraphs)
        self.assertTrue(doc.paragraphs[0].hyperlinks)  # the link label still matches its address

    def test_wrapping_tags_override_the_section(self):
        data = self.template(
            {
                2: (
                    'Como fazer {MAIÚSCULAS}{receita}{/MAIÚSCULAS} do canal {minúsculas}{canal}{/minúsculas}',
                    'sentence',
                )
            }
        )
        lines = render_text(recipe(), data, ISO).split('\n')
        self.assertIn('Como fazer PÃO DE AÇÚCAR DA VÓ do canal cozinha ágil', lines)

    def test_tag_around_the_ingredient_list(self):
        data = self.template({4: ('Ingredientes\n{MAIÚSCULAS}{ingredientes}{/MAIÚSCULAS}', 'original')})
        self.assertEqual(ingredient_case(data), 'upper')
        lines = render_text(recipe(), data, ISO).split('\n')
        self.assertIn('Ingredientes', lines)
        self.assertIn('1 XÍCARA DE ÓLEO', lines)

    def test_preview_and_word_have_the_same_text(self):
        data = self.template({1: (None, 'first'), 4: (None, 'sentence')})
        with tempfile.TemporaryDirectory() as d:
            path = save_document(recipe(), data, ISO, d, brand=BRAND)
            word = [p.text for p in Document(path).paragraphs]
        self.assertEqual(word, render_text(recipe(), data, ISO, brand=BRAND).split('\n'))

    def test_default_template_is_untouched(self):
        self.assertTrue(all(s['style']['case'] == 'original' for s in classic_template()['sections']))


class UpdateWithCase(unittest.TestCase):
    def test_capitalised_list_updates_and_stays_capitalised(self):
        data = classic_template()
        data['sections'][4]['style']['case'] = 'upper'
        with tempfile.TemporaryDirectory() as d:
            row = recipe()
            path = Path(save_document(row, data, ISO, d))
            row.update(file=str(path), export_warning=False)
            row.update(snapshot(row, bullets=True, case=ingredient_case(data)))
            self.assertIn('2 OVOS', row['document_block'])
            row['ingredients'] = '3 ovos\nfermento'
            update_ingredient_section(path, row, Path(d) / 'b')
            items = [p.text for p in Document(path).paragraphs if p.style.name == 'List Bullet']
            self.assertEqual(items, ['3 OVOS', 'FERMENTO'])
            # A second update compares against what the first one wrote.
            row.update(snapshot(row))
            row['ingredients'] = 'sal'
            update_ingredient_section(path, row, Path(d) / 'b')
            self.assertEqual(
                [p.text for p in Document(path).paragraphs if p.style.name == 'List Bullet'], ['SAL']
            )


if __name__ == '__main__':
    unittest.main()
