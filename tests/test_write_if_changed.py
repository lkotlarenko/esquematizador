"""Saving the same day again doesn't rewrite the file, but a file someone else changed always is."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from receitas.storage import files


class WriteIfChanged(unittest.TestCase):
    def test_same_content_is_not_written_again(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'dia.json'
            rows = [{'id': 'abc', 'name': 'Bolo'}]
            self.assertTrue(files.atomic_json_if_changed(path, rows))
            with patch.object(files, 'atomic_json') as write:
                self.assertFalse(files.atomic_json_if_changed(path, rows))
            write.assert_not_called()

    def test_changed_or_overwritten_elsewhere_is_written(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'dia.json'
            rows = [{'id': 'abc'}]
            files.atomic_json_if_changed(path, rows)
            files.atomic_json(path, [])  # e.g. "Limpar lista" wrote the file directly
            self.assertTrue(files.atomic_json_if_changed(path, rows))  # Desfazer: written back
            self.assertEqual(files.read_json(path, None), rows)
            path.unlink()
            self.assertTrue(files.atomic_json_if_changed(path, rows))


if __name__ == '__main__':
    unittest.main()
