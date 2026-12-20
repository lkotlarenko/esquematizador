"""The website in docs/: valid, self-contained, private, readable, and still saying what matters.

The site is the first thing a new person sees. These checks keep it a plain static page that loads
nothing from elsewhere, links only to places that exist, reads well in light and dark, and keeps
the credit line, the note about the artificial intelligence and the calm antivirus explanation.
"""

import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

from receitas.update.release import NATIVE_ASSETS
from tests.test_plain_language import JARGON

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / 'docs'
HTML = (DOCS / 'index.html').read_text(encoding='utf-8')
CSS = (DOCS / 'styles.css').read_text(encoding='utf-8')
JS = (DOCS / 'site.js').read_text(encoding='utf-8')
REPO = 'https://github.com/lkotlarenko/esquematizador'
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}
# Inline SVG drawings (closed by the parser like any other element).
SVG_LEAVES = {'path', 'circle', 'rect', 'use', 'line', 'polyline', 'polygon', 'ellipse'}


class Page(HTMLParser):
    """Collects what the checks need and notices tags that are never closed (or closed twice)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.problems: list[str] = []
        self.ids: list[str] = []
        self.links: list[str] = []
        self.sources: list[tuple[str, str]] = []
        self.images: list[dict[str, str | None]] = []
        self.text: list[str] = []
        self._hidden = 0  # inside <script>, <style> or an aria-hidden drawing

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('id'):
            self.ids.append(a['id'])
        if tag == 'a' and a.get('href'):
            self.links.append(a['href'])
        if tag in ('script', 'link', 'img', 'iframe', 'source', 'video', 'audio'):
            self.sources.append((tag, a.get('src') or a.get('href') or ''))
        if tag == 'img':
            self.images.append(a)
        if tag in VOID:
            return
        self.stack.append(tag)
        if tag in ('script', 'style') or (self._hidden and tag != 'use'):
            self._hidden += 1
        elif tag == 'svg' and a.get('aria-hidden') == 'true':
            self._hidden += 1

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.problems.append(f'</{tag}> closes <{self.stack[-1] if self.stack else "nothing"}>')
            if tag in self.stack:
                while self.stack and self.stack.pop() != tag:
                    pass
            return
        self.stack.pop()
        if self._hidden:
            self._hidden -= 1

    def handle_data(self, data):
        if not self._hidden and data.strip():
            self.text.append(data.strip())


PAGE = Page()
PAGE.feed(HTML)
PAGE.close()
VISIBLE = ' '.join(PAGE.text)


def tokens(block: str) -> dict[str, str]:
    """``--name: #rrggbb`` pairs inside one CSS block."""
    return dict(re.findall(r'--([\w-]+):\s*(#[0-9a-fA-F]{6})\b', block))


def contrast(a: str, b: str) -> float:
    def luminance(colour: str) -> float:
        channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class WellFormed(unittest.TestCase):
    def test_every_tag_is_closed_in_order(self):
        self.assertEqual(PAGE.problems, [])
        self.assertEqual(PAGE.stack, [], 'tags left open')

    def test_page_basics(self):
        self.assertTrue(HTML.startswith('<!doctype html>'))
        self.assertIn('<html lang="pt-BR">', HTML)
        self.assertIn('<meta charset="utf-8">', HTML)
        self.assertIn('name="viewport"', HTML)
        self.assertIn('name="description"', HTML)
        self.assertRegex(HTML, r'<title>[^<]+</title>')

    def test_ids_are_unique_and_every_anchor_exists(self):
        self.assertEqual(len(PAGE.ids), len(set(PAGE.ids)), 'repeated id')
        for href in PAGE.links:
            if href.startswith('#'):
                with self.subTest(anchor=href):
                    self.assertIn(href[1:], PAGE.ids)
        for target in re.findall(r'<use href="#([\w-]+)"', HTML):
            with self.subTest(icon=target):
                self.assertIn(target, PAGE.ids)

    def test_images_say_what_they_are_or_are_decorative(self):
        for image in PAGE.images:
            with self.subTest(image=image.get('src')):
                self.assertIn('alt', image)


class SelfContainedAndPrivate(unittest.TestCase):
    def test_local_files_exist(self):
        for tag, source in PAGE.sources:
            if not source:
                continue  # the tiny inline script that applies a saved light/dark choice
            with self.subTest(tag=tag, source=source):
                self.assertFalse(source.startswith(('http:', 'https:', '//')), 'loaded from elsewhere')
                self.assertTrue((DOCS / source.split('?')[0]).is_file(), source)

    def test_no_trackers_or_outside_code(self):
        everything = HTML + CSS + JS
        for word in (
            'analytics',
            'gtag',
            'googletagmanager',
            'plausible',
            'matomo',
            'hotjar',
            'pixel',
            'cdn.',
        ):
            self.assertNotIn(word, everything.lower())
        self.assertNotIn('<iframe', HTML)
        self.assertNotIn('@import', CSS)
        self.assertNotRegex(CSS, r'url\(\s*["\']?https?:')

    def test_the_only_outside_address_the_page_asks_is_the_version(self):
        asked = re.findall(r"fetch\('([^']+)'", JS)
        self.assertEqual(asked, ['https://api.github.com/repos/lkotlarenko/esquematizador/releases/latest'])
        self.assertIn("credentials: 'omit'", JS)

    def test_links_go_only_to_the_project(self):
        for href in PAGE.links:
            if href.startswith('http'):
                with self.subTest(link=href):
                    self.assertTrue(href.startswith(REPO), href)


class SaysWhatMatters(unittest.TestCase):
    def test_credit_line(self):
        self.assertIn('Criado com 💜 pela Elly', VISIBLE)

    def test_ai_note(self):
        self.assertIn('nunca inventa nem escreve receitas', VISIBLE)
        self.assertIn('exatamente como está neles', VISIBLE)

    def test_windows_warning_and_antivirus_explanation(self):
        for words in (
            'O Windows protegeu o computador',
            'Mais informações',
            'Executar assim mesmo',
            'alarme falso',
        ):
            with self.subTest(words=words):
                self.assertIn(words, VISIBLE)

    def test_sections_and_trust_links(self):
        for section in (
            'inicio',
            'ia',
            'como-funciona',
            'destaques',
            'baixar',
            'primeiros-passos',
            'privacidade',
        ):
            self.assertIn(section, PAGE.ids)
        for target in (
            '/blob/main/PRIVACY.md',
            '/blob/main/SECURITY.md',
            '/blob/main/LICENSE',
            '/releases/latest',
        ):
            with self.subTest(link=target):
                self.assertIn(REPO + target, PAGE.links)

    def test_first_steps_reassure_a_beginner(self):
        """Free, private and quick, said before she downloads; then four numbered first steps."""
        for words in (
            'Gratuito e privado',
            'Sem cartão de crédito',
            'Primeiros passos',
            'Gratuito, sem anúncios',
        ):
            with self.subTest(words=words):
                self.assertIn(words, VISIBLE)
        first = HTML.split('id="primeiros-passos"', 1)[1].split('</ol>', 1)[0]
        self.assertEqual(first.count('class="setup-num"'), 4)
        self.assertIn('códigos de acesso', first)
        # The one-click fixes are told where they matter.
        for words in ('Reconectar Google Drive agora', 'Corrigir código agora'):
            with self.subTest(words=words):
                self.assertIn(words, VISIBLE)

    def test_the_three_downloads_are_the_published_files(self):
        for asset in NATIVE_ASSETS.values():
            with self.subTest(asset=asset):
                self.assertIn(f'{REPO}/releases/latest/download/{asset}', PAGE.links)
                self.assertIn(asset, JS)


class ReadsWell(unittest.TestCase):
    def test_plain_portuguese(self):
        for pattern in JARGON:
            with self.subTest(pattern=pattern.pattern):
                self.assertIsNone(pattern.search(VISIBLE))
        self.assertNotRegex(VISIBLE, r'(?i)\b(download|upload|backup|login|bug|crash|checksum|SHA)\b')

    def test_light_and_dark(self):
        self.assertIn('prefers-color-scheme: dark', CSS)
        self.assertIn(':root[data-theme="dark"]', CSS)
        self.assertIn('prefers-reduced-motion: reduce', CSS)

    def test_text_contrast_in_both_themes(self):
        light = tokens(CSS.split('@media (prefers-color-scheme: dark)')[0])
        dark = tokens(CSS.split(':root[data-theme="dark"]', 1)[1].split('}', 1)[0])
        pairs = [
            ('ink', 'bg'), ('ink-2', 'bg'), ('ink-2', 'surface'), ('muted', 'bg'), ('muted', 'surface'),
            ('muted', 'bg-tint'), ('accent', 'bg'), ('accent', 'surface'), ('accent', 'accent-soft'),
            ('accent-ink', 'accent'), ('ready-ink', 'ready-bg'), ('look-ink', 'look-bg'),
            ('ready-ink', 'bg'), ('ready-ink', 'surface'),
        ]  # fmt: skip
        for name, palette in (('light', light), ('dark', dark)):
            for ink, paper in pairs:
                with self.subTest(theme=name, ink=ink, paper=paper):
                    self.assertGreaterEqual(contrast(palette[ink], palette[paper]), 4.5)
        for ink in ('ink', 'ink-2'):  # body text is comfortably above the minimum (AAA)
            self.assertGreaterEqual(contrast(light[ink], light['bg']), 7)
            self.assertGreaterEqual(contrast(dark[ink], dark['bg']), 7)


if __name__ == '__main__':
    unittest.main()
