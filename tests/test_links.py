"""Links from e-mails: wrapped links (Google, Outlook, YouTube's own) and odd forms are read, and
YouTube links that aren't of one video (playlist, clip, channel) are named, never lost silently."""

import unittest

from receitas.domain.parsing import left_out, not_a_video, parse_email, unwrap, video_id

ID = 'Abc123xyz_0'


class WrappedLinkTests(unittest.TestCase):
    def test_links_wrapped_by_email_programs(self):
        for url in (
            f'https://www.google.com/url?q=https://youtu.be/{ID}&sa=D&source=editors',
            f'https://www.google.com.br/url?q=https://www.youtube.com/watch?v%3D{ID}',
            f'https://nam12.safelinks.protection.outlook.com/?url=https%3A%2F%2Fyoutu.be%2F{ID}&data=x&reserved=0',
            f'https://www.youtube.com/attribution_link?u=%2Fwatch%3Fv%3D{ID}%26feature%3Dshare',
            f'https://consent.youtube.com/m?continue=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3D{ID}',
            f'https://l.facebook.com/l.php?u=https%3A%2F%2Fyoutu.be%2F{ID}',
        ):
            with self.subTest(url=url[:40]):
                self.assertEqual(video_id(url), ID)

    def test_odd_forms(self):
        for url in (
            f'https://www.youtube.com/watch/?v={ID}',
            f'https://youtu.be/{ID}&t=30',
            f'https://youtube.com/watch?feature=youtu.be&v={ID}',
            f'https://www.youtube.com/watch?v={ID}&list=PL123&index=2',
        ):
            with self.subTest(url=url):
                self.assertEqual(video_id(url), ID)

    def test_unwrapping_stops_at_other_sites(self):
        self.assertEqual(unwrap('https://loja.example.com/?url=x'), 'https://loja.example.com/?url=x')
        self.assertIsNone(video_id('https://www.google.com/url?q=https://example.com/'))

    def test_wrapped_link_in_a_pasted_email(self):
        rows, _dup = parse_email(f'Bolo de cenoura https://www.google.com/url?q=https://youtu.be/{ID}&sa=D')
        self.assertEqual([r['id'] for r in rows], [ID])


class LeftOutTests(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(not_a_video('https://youtube.com/playlist?list=PL1'), 'playlist')
        self.assertEqual(not_a_video('https://www.youtube.com/clip/UgkxABC'), 'clip')
        self.assertEqual(not_a_video('https://www.youtube.com/@cozinha'), 'channel')
        self.assertEqual(not_a_video('https://www.youtube.com/results?search_query=bolo'), 'other')
        self.assertIsNone(not_a_video(f'https://youtu.be/{ID}'))
        self.assertIsNone(not_a_video('https://loja.example.com/promo'))  # not YouTube: not a recipe

    def test_left_out_lists_each_once(self):
        text = (
            f'https://youtu.be/{ID}\nhttps://youtube.com/playlist?list=PL1\n'
            'https://youtube.com/playlist?list=PL1\nhttps://loja.example.com/x'
        )
        self.assertEqual(left_out(text), [('https://youtube.com/playlist?list=PL1', 'playlist')])


if __name__ == '__main__':
    unittest.main()
