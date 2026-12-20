"""v3.21: plain words, one-click fixes in the explanations, the access code box and "Como usar".

Everything here runs without a window; the same features are exercised through the real window
in ``gui_fixes.py``.
"""

import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from receitas import errors
from receitas.errors import CATALOG, FIXES, RETRY
from receitas.services.drive import connect_drive
from receitas.ui.access_code import GROQ, YOUTUBE, found_code, gentle_hint, looks_short
from receitas.ui.feedback import ACTION_LABELS
from receitas.ui.guide import GUIDE, Topic, as_text, topic

# Shaped like real codes, but made up (built in pieces so no scanner mistakes them for real ones).
YT = 'AIza' + 'Sy' + 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q'
GQ = 'gsk' + '_' + 'Ab12Cd34Ef56Gh78Ij90Kl12Mn34Op56Qr78St90Uv12Wx34Yz56'


class FixRightThere(unittest.TestCase):
    """The explanation offers the button that repairs the problem, not a trip through Configurações."""

    def test_every_action_has_a_label(self):
        for kind, friendly in CATALOG.items():
            for action in friendly.actions:
                with self.subTest(kind=kind, action=action):
                    self.assertIn(action, ACTION_LABELS)

    def test_drive_disconnected_offers_reconnect_first(self):
        friendly = CATALOG['drive_not_connected']
        self.assertEqual(friendly.actions[0], errors.RECONNECT_DRIVE)
        self.assertEqual(ACTION_LABELS[errors.RECONNECT_DRIVE], 'Reconectar Google Drive agora')
        self.assertIn('Reconectar Google Drive agora', friendly.steps[0])

    def test_codes_offer_to_fix_them_here(self):
        for kind, fix in (
            ('youtube_key_missing', errors.FIX_YOUTUBE),
            ('youtube_key_invalid', errors.FIX_YOUTUBE),
            ('groq_key_missing', errors.FIX_GROQ),
            ('groq_key_invalid', errors.FIX_GROQ),
        ):
            with self.subTest(kind=kind):
                self.assertEqual(CATALOG[kind].actions[0], fix)
                self.assertEqual(ACTION_LABELS[fix], 'Corrigir código agora')
                self.assertNotIn(
                    'chave', ' '.join([CATALOG[kind].title, CATALOG[kind].what, *CATALOG[kind].steps])
                )

    def test_folders_and_word_offer_the_way_out(self):
        self.assertEqual(CATALOG['folder_unavailable'].actions, (errors.CHOOSE_FOLDER, RETRY))
        self.assertIn(errors.CHOOSE_FOLDER, CATALOG['disk'].actions)
        self.assertIn(errors.CHOOSE_DRIVE_FOLDER, CATALOG['drive_folder'].actions)
        self.assertEqual(CATALOG['document_open'].actions, (RETRY,))
        self.assertEqual(ACTION_LABELS[errors.CHOOSE_FOLDER], 'Escolher pasta agora')

    def test_fixes_are_marked(self):
        self.assertEqual(
            FIXES,
            {
                errors.RECONNECT_DRIVE,
                errors.FIX_YOUTUBE,
                errors.FIX_GROQ,
                errors.CHOOSE_FOLDER,
                errors.CHOOSE_DRIVE_FOLDER,
            },
        )


class ReconnectSignsInAgain(unittest.TestCase):
    """ "Reconectar" asks Google again even when the saved permission still looks valid."""

    def fake_google(self, valid=True):
        calls = {'loaded': 0, 'flow': 0}

        class Creds:
            def __init__(self, ok):
                self.valid, self.expired, self.refresh_token = ok, False, 'r'

            def to_json(self):
                return '{"fresh": true}'

        class Credentials:
            @staticmethod
            def from_authorized_user_file(path, scope):
                calls['loaded'] += 1
                return Creds(valid)

        class Flow:
            @staticmethod
            def from_client_secrets_file(path, scope):
                class Running:
                    def run_local_server(self, port, timeout_seconds):
                        calls['flow'] += 1
                        return Creds(True)

                return Running()

        modules = {
            'google': types.ModuleType('google'),
            'google.auth': types.ModuleType('google.auth'),
            'google.auth.transport': types.ModuleType('google.auth.transport'),
            'google.auth.transport.requests': types.SimpleNamespace(Request=object),
            'google.oauth2': types.ModuleType('google.oauth2'),
            'google.oauth2.credentials': types.SimpleNamespace(Credentials=Credentials),
            'google_auth_oauthlib': types.ModuleType('google_auth_oauthlib'),
            'google_auth_oauthlib.flow': types.SimpleNamespace(InstalledAppFlow=Flow),
            'googleapiclient': types.ModuleType('googleapiclient'),
            'googleapiclient.discovery': types.SimpleNamespace(build=lambda *a, **k: 'drive'),
        }
        return calls, patch.dict(sys.modules, modules)

    def test_renew_ignores_a_token_that_looks_fine(self):
        with tempfile.TemporaryDirectory() as d:
            token = Path(d) / 'drive-token.json'
            token.write_text('{"old": true}', encoding='utf-8')
            secrets = Path(d) / 'client.json'
            secrets.write_text('{}', encoding='utf-8')
            calls, modules = self.fake_google(valid=True)
            with modules:
                self.assertEqual(
                    connect_drive({'oauth_file': str(secrets)}, token, interactive=True), 'drive'
                )
                self.assertEqual(calls, {'loaded': 1, 'flow': 0}, 'a valid permission is reused')
                connect_drive({'oauth_file': str(secrets)}, token, interactive=True, renew=True)
                self.assertEqual(calls, {'loaded': 1, 'flow': 1}, 'renew signs in again')
            self.assertEqual(token.read_text(encoding='utf-8'), '{"fresh": true}')


class AccessCodes(unittest.TestCase):
    def test_the_code_is_found_inside_extra_text(self):
        self.assertEqual(found_code(YOUTUBE, f'Sua chave: "{YT}"\n'), YT)
        self.assertEqual(found_code(GROQ, f'  {GQ}  copiado!'), GQ)
        self.assertEqual(found_code(YOUTUBE, '  abc  '), 'abc', 'nothing shaped like a code: as pasted')

    def test_gentle_hints(self):
        self.assertIn('código da Groq', gentle_hint(YOUTUBE, GQ))
        self.assertIn('código do YouTube', gentle_hint(GROQ, YT))
        self.assertIn('pedacinho a mais', gentle_hint(YOUTUBE, YT + ' obrigado'))
        self.assertEqual(gentle_hint(YOUTUBE, YT), '')
        self.assertEqual(gentle_hint(GROQ, GQ), '')
        self.assertEqual(gentle_hint(GROQ, ''), '')
        self.assertTrue(looks_short('AIza123'))
        self.assertFalse(looks_short(YT))

    def test_hints_are_plain(self):
        from tests.test_plain_language import JARGON

        for text in (gentle_hint(YOUTUBE, GQ), gentle_hint(GROQ, YT), gentle_hint(YOUTUBE, YT + ' x')):
            for pattern in JARGON:
                self.assertIsNone(pattern.search(text), (pattern.pattern, text))


class ComoUsar(unittest.TestCase):
    """Short, scannable topics that cover what the app does today."""

    def test_topics_are_short_and_scannable(self):
        for t in GUIDE:
            with self.subTest(topic=t.title):
                self.assertIsInstance(t, Topic)
                self.assertTrue(t.summary.endswith(('.', '!')))
                self.assertLessEqual(len(t.summary), 120)
                self.assertTrue(1 <= len(t.parts) <= 4)
                for heading, lines in t.parts:
                    self.assertLessEqual(len(heading), 45)
                    self.assertTrue(1 <= len(lines) <= 4, heading)
                    for line in lines:
                        self.assertLessEqual(len(line), 420, line)

    def test_covers_the_whole_app(self):
        text = as_text()
        for words in (
            'comentário do próprio canal',
            'Tentar ouvir de novo',
            '{ingredientes_linha}',
            'Minhas variáveis',
            'Envio direto',
            'Reconectar Google Drive agora',
            'Corrigir código agora',
            'Escolher pasta agora',
            'cópia de segurança',
            'códigos de acesso',
            'Desfazer',
            'Estatísticas',
        ):
            with self.subTest(words=words):
                self.assertIn(words, text)

    def test_icons_exist_and_topics_are_found_by_title(self):
        from receitas.ui.assets import ICONS

        for i, t in enumerate(GUIDE):
            self.assertIn(t.icon, ICONS)
            self.assertEqual(topic(t.title), i)

    def test_button_names_are_quoted_whole(self):
        # The window shows quoted names in bold: an odd number of quotes would make half a line bold.
        for t in GUIDE:
            for _, lines in t.parts:
                for line in lines:
                    self.assertEqual(line.count('"') % 2, 0, line)
                    for name in re.findall(r'"([^"]+)"', line):
                        self.assertEqual(name, name.strip(), line)


if __name__ == '__main__':
    unittest.main()
