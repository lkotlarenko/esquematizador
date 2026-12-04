"""Templates carry the custom variables they use (``variaveis``): saved, exported and imported with
them, added to Minhas variáveis when missing (hers always win; a deleted one never comes back), and
the built-in Modelo Padrão brings its own intro."""

import json
import tempfile
import unittest
from pathlib import Path

from receitas.documents.templates import BUILTIN_NAME, TemplateLibrary, default_template, plain
from receitas.documents.variables import VariableLibrary


def template_with(name, *lines):
    data = default_template()
    data.pop('variaveis', None)
    data['name'] = name
    data['sections'] = [plain('text', line) for line in lines] + [plain('ingredients', '{ingredientes}')]
    return data


class BundleTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.home = self.root / 'casa'
        VariableLibrary(self.home).save(
            [
                {'name': 'intro', 'options': ['Olá! {saudacao}'], 'mode': 'bag'},
                {'name': 'saudacao', 'options': ['Bom dia!', 'Boa tarde!'], 'mode': 'order'},
                {'name': 'outra', 'options': ['não usada'], 'mode': 'bag'},
            ]
        )
        self.library = TemplateLibrary(self.home)

    def test_saved_with_the_variables_it_uses_nested_too(self):
        saved = self.library.save(template_with('Meu', '{intro} {titulo}'))
        self.assertEqual([v['name'] for v in saved['variaveis']], ['intro', 'saudacao'])
        file = next(self.library.folder.glob('*.json'))
        on_disk = json.loads(file.read_text(encoding='utf-8'))
        self.assertEqual(on_disk['variaveis'][1]['options'], ['Bom dia!', 'Boa tarde!'])

    def test_a_shared_template_brings_its_variables_to_another_computer(self):
        self.library.save(template_with('Meu', '{intro}'))
        shared = self.library.export_to('Meu', self.root / 'modelo.json')
        other = TemplateLibrary(self.root / 'outra-casa')
        other.import_from(shared)
        names = [v['name'] for v in VariableLibrary(self.root / 'outra-casa').load()]
        self.assertEqual(sorted(names), ['intro', 'saudacao'])
        self.assertEqual(other.last_conflicts, [])

    def test_hers_win_and_the_difference_is_reported(self):
        self.library.save(template_with('Meu', '{intro}'))
        shared = self.library.export_to('Meu', self.root / 'modelo.json')
        other_home = self.root / 'outra-casa'
        VariableLibrary(other_home).save([{'name': 'intro', 'options': ['Oi!'], 'mode': 'bag'}])
        other = TemplateLibrary(other_home)
        other.import_from(shared)
        self.assertEqual([v['name'] for v in other.last_conflicts], ['intro'])
        mine = {v['name']: v for v in VariableLibrary(other_home).load()}
        self.assertEqual(mine['intro']['options'], ['Oi!'])  # never overwritten by itself
        self.assertIn('saudacao', mine)

    def test_builtin_seeds_its_intro_once_and_respects_a_deletion(self):
        fresh = self.root / 'nova'
        library = TemplateLibrary(fresh)
        library.get(BUILTIN_NAME)
        names = [v['name'] for v in VariableLibrary(fresh).load()]
        self.assertEqual(names, ['intro_do_como_fazer', 'adverbio', 'verbo_usar'])
        VariableLibrary(fresh).save([])  # she deleted them on purpose
        library.get(BUILTIN_NAME)
        self.assertEqual(VariableLibrary(fresh).load(), [])

    def test_builtin_intro_fills_in_with_its_nested_words(self):
        from receitas.documents.template import SAMPLE_RECIPE, pieces_for, values_for

        fresh = self.root / 'nova'
        template = TemplateLibrary(fresh).get(BUILTIN_NAME)
        values = {**VariableLibrary(fresh).sample(), **values_for(SAMPLE_RECIPE, '2026-12-04')}
        intro = next(s for s in template['sections'] if s['text'] == '{intro_do_como_fazer}')
        text = ''.join(t for t, _ in pieces_for(intro['text'], values, ''))
        self.assertIn(values['{receita}'], text)
        self.assertTrue(any(word in text for word in ('corretamente', 'direitinho')), text)
        self.assertTrue(any(word in text for word in ('utilizando', 'usando')), text)
        self.assertNotIn('{', text)

    def test_her_own_words_are_never_replaced_by_the_builtin(self):
        fresh = self.root / 'nova'
        VariableLibrary(fresh).save([{'name': 'adverbio', 'options': ['com carinho'], 'mode': 'bag'}])
        TemplateLibrary(fresh).get(BUILTIN_NAME)
        mine = {v['name']: v['options'] for v in VariableLibrary(fresh).load()}
        self.assertEqual(mine['adverbio'], ['com carinho'])
        self.assertIn('verbo_usar', mine)

    def test_templates_from_before_still_open(self):
        self.library.folder.mkdir(parents=True, exist_ok=True)
        old = template_with('Antigo', '{titulo}')
        (self.library.folder / 'Antigo.json').write_text(json.dumps(old), encoding='utf-8')
        self.assertNotIn('variaveis', self.library.get('Antigo'))
        self.assertEqual(default_template()['sections'][3]['text'], '{intro_do_como_fazer}')


if __name__ == '__main__':
    unittest.main()
