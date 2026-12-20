"""The release script and changelog stay consistent with the code version."""

import importlib.util
import re
import tempfile
import unittest
from pathlib import Path

from receitas import __version__
from receitas.update.release import notes_from_body

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('release_script', ROOT / 'scripts' / 'release.py')
release_script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release_script)


class ReleaseScriptTests(unittest.TestCase):
    def test_current_version_is_documented(self):
        self.assertEqual(release_script.current_version(), __version__)
        notes = release_script.notes_for(__version__)
        self.assertTrue(notes, 'every version needs a CHANGELOG.md entry before it can be released')
        self.assertEqual(release_script.check(f'v{__version__}'), 0)
        self.assertEqual(release_script.check('v0.0.1'), 1)

    def test_notes_are_plain_portuguese_in_the_update_window(self):
        text = notes_from_body(release_script.notes_for(__version__))
        self.assertNotIn('**', text)
        self.assertNotIn('*', text.replace('•', ''))
        self.assertTrue(text.startswith('•'))

    def test_section_extraction_stops_at_next_version(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / 'CHANGELOG.md'
            log.write_text(
                '# Novidades\n\n## [2.0.0] — x\n\n- dois\n\n## [1.0.0] — y\n\n- um\n', encoding='utf-8'
            )
            self.assertEqual(release_script.notes_for('2.0.0', log), '- dois')
            self.assertEqual(release_script.notes_for('1.0.0', log), '- um')
            self.assertIsNone(release_script.notes_for('3.0.0', log))

    def test_link_list_at_the_bottom_stays_out_of_the_notes(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / 'CHANGELOG.md'
            log.write_text(
                '# Novidades\n\n## [1.0.0] — y\n\n- um\n\n[1.0.0]: https://example.invalid/v1.0.0\n',
                encoding='utf-8',
            )
            self.assertEqual(release_script.notes_for('1.0.0', log), '- um')

    def test_every_released_version_links_to_its_release(self):
        text = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
        for version in re.findall(r'^## \[([\d.]+)\]', text, re.M):
            with self.subTest(version=version):
                self.assertIn(f'[{version}]: https://github.com/', text)
