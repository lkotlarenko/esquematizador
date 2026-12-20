"""3.23: one order for every recipe — description, the channel's comment, Brazilian Portuguese
captions, the audio — and the same finishing steps whatever place the list came from."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from receitas.domain.review import card_state, list_source, source_title
from receitas.services import pipeline
from receitas.services.http import ServiceError
from receitas.services.transcript import pick_track
from receitas.storage.recovery import clean_row


def track(code, generated=False, url='https://www.youtube.com/api/timedtext?v=x'):
    return SimpleNamespace(language_code=code, is_generated=generated, url=url)


class BrazilianCaptionsOnly(unittest.TestCase):
    def test_written_by_the_channel_first_then_brazilian_first(self):
        tracks = [track('pt', True), track('pt-BR', True), track('pt'), track('pt-BR')]
        self.assertEqual(
            (pick_track(tracks).language_code, pick_track(tracks).is_generated), ('pt-BR', False)
        )
        self.assertEqual(pick_track(tracks[:3]).language_code, 'pt')  # written beats automatic
        self.assertEqual(pick_track(tracks[:2]).language_code, 'pt-BR')

    def test_other_languages_and_translations_are_never_read(self):
        for tracks in (
            [track('en'), track('es'), track('en', True)],
            [track('pt-PT')],  # a European Portuguese track on a Brazilian channel is a translation
            [track('pt-BR', url='https://www.youtube.com/api/timedtext?v=x&tlang=pt-BR')],
            [],
        ):
            with self.subTest(tracks=tracks):
                self.assertIsNone(pick_track(tracks))


def reading(ingredients='', line=1, quote=''):
    return {
        'ingredients': ingredients,
        'evidence': [{'line': line, 'quote': quote or ingredients}] if ingredients else [],
        'status': 'grounded' if ingredients else 'review',
        'note': '' if ingredients else 'Sem lista.',
        'issues': [] if ingredients else ['no_list'],
    }


class FourStages(unittest.TestCase):
    def read(self, description, comment='', spoken=None, settings=None, ask_later=False):
        """Read one recipe with every service replaced; returns the row and what was asked."""
        asked: dict[str, list] = {'extract': [], 'comments': 0, 'fallback': 0}

        def extract(recipe, s, k):
            text = recipe['description']
            asked['extract'].append(text)
            for n, line in enumerate(text.splitlines(), 1):
                if line.startswith('3 ovos'):
                    return reading(line, n)
            return reading()

        def comments(*_args, **_kwargs):
            asked['comments'] += 1
            return comment

        def fallback(recipe, result, *a, **k):
            asked['fallback'] += 1
            return spoken(result) if spoken else result

        row = {'id': 'abcdefghijk', 'name': '', 'ingredients': '', 'file': '', 'status': 'pending'}
        snippet = {
            'channelId': 'UCdono',
            'channelTitle': 'Canal',
            'title': 'Bolo',
            'description': description,
        }
        ctx = pipeline.ReadContext(
            settings=dict({'double_check': False, 'transcript_fallback': True}, **(settings or {})),
            groq_key='g',
            youtube_key='y',
            home=Path(tempfile.gettempdir()),
            ask_later=ask_later,
        )
        with (
            patch.object(pipeline, 'extract', side_effect=extract),
            patch.object(pipeline, 'author_comments', side_effect=comments),
            patch.object(pipeline.listen, 'fallback', side_effect=fallback),
        ):
            pipeline.read_recipe(row, snippet, ctx)
        return row, asked

    def test_stage_1_the_description_wins_and_nothing_else_is_asked(self):
        row, asked = self.read('Bolo fofinho\n3 ovos', comment='3 ovos e mais')
        self.assertEqual(row['ingredients'], '3 ovos')
        self.assertEqual(row['list_source'], 'description')
        self.assertEqual(asked['comments'], 0)
        self.assertEqual(len(asked['extract']), 1)
        self.assertEqual(source_title(row), 'Descrição do vídeo')

    def test_stage_2_only_the_comment_is_sent_and_its_lines_are_marked_in_place(self):
        row, asked = self.read('Link na bio!\nSiga o canal', comment='Ingredientes:\n3 ovos')
        self.assertEqual(asked['extract'], ['Link na bio!\nSiga o canal', 'Ingredientes:\n3 ovos'])
        self.assertEqual(row['list_source'], 'comment')
        lines = row['description'].splitlines()
        self.assertEqual(lines[:2], ['Link na bio!', 'Siga o canal'])
        self.assertIn(pipeline.COMMENT_HEADING, lines)
        for e in row['evidence']:
            self.assertEqual(lines[e['line'] - 1], e['quote'])  # the panel marks the right line
        self.assertEqual(asked['fallback'], 1)  # called, but it returns at once: the list is there
        self.assertIn('comentário do próprio canal', card_state(row).explanation)
        self.assertEqual(source_title(row), 'Descrição e comentário do canal')

    def test_stage_2_a_failed_reading_is_kept_for_details_and_stage_3_runs(self):
        def extract(recipe, s, k):
            if 'Ingredientes' in recipe['description']:
                raise ServiceError('busy')
            return reading()

        row = {'id': 'abcdefghijk', 'name': '', 'ingredients': '', 'file': '', 'status': 'pending'}
        snippet = {'channelId': 'UCdono', 'channelTitle': 'Canal', 'title': 'Bolo', 'description': 'Oi'}
        ctx = pipeline.ReadContext(
            settings={'double_check': False, 'transcript_fallback': True},
            groq_key='g',
            youtube_key='y',
            home=Path(tempfile.gettempdir()),
        )
        seen = []
        with (
            patch.object(pipeline, 'extract', side_effect=extract),
            patch.object(pipeline, 'author_comments', return_value='Ingredientes:\n3 ovos'),
            patch.object(
                pipeline.listen,
                'fallback',
                side_effect=lambda r, result, *a, **k: seen.append(result) or result,
            ),
        ):
            pipeline.read_recipe(row, snippet, ctx)
        self.assertIn('comment reading: busy', seen[0]['listen_detail'])
        self.assertEqual(row['description'], 'Oi')  # no heading for a comment that wasn't read

    def test_stages_3_and_4_say_where_the_list_came_from(self):
        for source, title in (('captions', 'Legendas do vídeo'), ('audio', 'O que foi falado no vídeo')):
            with self.subTest(source=source):

                def spoken(result, source=source):
                    heading = (
                        '— Legenda do vídeo —' if source == 'captions' else '— O que foi dito no vídeo —'
                    )
                    return dict(
                        reading('dois ovos', 2),
                        status='review',
                        source_kind='transcript',
                        transcript=heading + '\ndois ovos',
                        list_source=source,
                        issues=['transcript'],
                    )

                row, _ = self.read('Sem lista aqui', spoken=spoken, ask_later=True)
                self.assertEqual(row['list_source'], source)
                self.assertEqual(source_title(row), title)
                self.assertFalse(row['audio_offer'])  # a list was found: nothing to offer

    def test_no_list_anywhere_offers_the_audio_once(self):
        row, _ = self.read('Sem lista', ask_later=True)
        self.assertEqual(row['list_source'], '')
        self.assertTrue(row['audio_offer'])

    def test_the_same_finishing_steps_for_every_source(self):
        finished = []
        with patch.object(pipeline, 'finish_list', side_effect=lambda r, s, src: finished.append(src) or r):
            self.read('Bolo\n3 ovos')
            self.read('Nada', comment='3 ovos')
        self.assertEqual(finished[0], 'Bolo\n3 ovos')
        self.assertIn(pipeline.COMMENT_HEADING, finished[1])  # mixed against the text she sees


class OlderRecipes(unittest.TestCase):
    def test_where_from_is_worked_out_for_recipes_saved_before(self):
        self.assertEqual(list_source({'ingredients': '3 ovos'}), 'description')
        self.assertEqual(list_source({'ingredients': '3 ovos', 'issues': ['author_comment']}), 'comment')
        self.assertEqual(
            list_source(
                {'ingredients': 'x', 'source_kind': 'transcript', 'transcript': '— Legenda do vídeo —\nx'}
            ),
            'captions',
        )
        self.assertEqual(
            list_source({'ingredients': 'x', 'source_kind': 'transcript', 'transcript': 'x'}), 'audio'
        )
        self.assertEqual(list_source({'ingredients': ''}), '')

    def test_an_unknown_value_is_dropped_not_the_recipe(self):
        row = clean_row({'id': 'abcdefghijk', 'status': 'review', 'list_source': 'telepatia'}, set())
        self.assertEqual(row['list_source'], '')


if __name__ == '__main__':
    unittest.main()
