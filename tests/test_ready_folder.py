"""The quick check behind 'abrir no navegador': Google Drive answers, or the folder opens here."""

import socket
import unittest
from unittest.mock import MagicMock, patch

from receitas.config.defaults import DEFAULTS
from receitas.services.drive import drive_reachable


class ReachableTests(unittest.TestCase):
    def test_answers(self):
        with patch.object(socket, 'create_connection', return_value=MagicMock()) as connect:
            self.assertTrue(drive_reachable())
        self.assertEqual(connect.call_args[0][0], ('drive.google.com', 443))

    def test_offline(self):
        with patch.object(socket, 'create_connection', side_effect=OSError('sem internet')):
            self.assertFalse(drive_reachable())

    def test_starts_off_and_unasked(self):
        self.assertIs(DEFAULTS['open_folder_when_ready'], False)
        self.assertIs(DEFAULTS['open_folder_asked'], False)


if __name__ == '__main__':
    unittest.main()
