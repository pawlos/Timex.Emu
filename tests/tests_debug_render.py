import tests_suite

import os
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame
from screen import Screen
from debugger_ui.render import PanelRenderer


class tests_panel_renderer(unittest.TestCase):

    def setUp(self):
        pygame.init()
        self.renderer = PanelRenderer(cols=56, rows=30, scale=2)

    def test_surface_matches_the_declared_size(self):
        surface = self.renderer.render(['hello'] * 30)
        self.assertEqual((self.renderer.width, self.renderer.height),
                         surface.get_size())

    def test_something_is_drawn(self):
        blank = self.renderer.render([''] * 30)
        text = self.renderer.render(['PC 8000'] + [''] * 29)
        self.assertNotEqual(pygame.image.tobytes(blank, 'RGB'),
                            pygame.image.tobytes(text, 'RGB'))

    def test_highlighted_lines_differ_from_plain_ones(self):
        plain = self.renderer.render(['PC 8000'] + [''] * 29)
        lit = self.renderer.render(['PC 8000'] + [''] * 29, highlight=(0,))
        self.assertNotEqual(pygame.image.tobytes(plain, 'RGB'),
                            pygame.image.tobytes(lit, 'RGB'))

    def test_more_lines_than_rows_are_cropped(self):
        surface = self.renderer.render(['x'] * 100)
        self.assertEqual(self.renderer.height, surface.get_height())


class tests_screen_docking(unittest.TestCase):

    def setUp(self):
        self.screen = Screen(scale=2)
        self.base_size = self.screen.window.get_size()

    def tearDown(self):
        self.screen.close()

    def test_window_starts_undocked(self):
        self.assertEqual(0, self.screen.panel_width)

    def test_open_panel_widens_the_window(self):
        self.screen.open_panel(480)
        width, height = self.screen.window.get_size()
        self.assertEqual(self.base_size[0] + 480, width)
        self.assertEqual(self.base_size[1], height)

    def test_close_panel_restores_the_window(self):
        self.screen.open_panel(480)
        self.screen.close_panel()
        self.assertEqual(self.base_size, self.screen.window.get_size())

    def test_render_accepts_and_blits_a_panel(self):
        self.screen.open_panel(480)
        panel = pygame.Surface((480, self.base_size[1]))
        panel.fill((255, 0, 255))
        self.screen.render(bytearray(6912), panel)
        self.assertEqual(
            (255, 0, 255),
            self.screen.window.get_at((self.base_size[0] + 5, 5))[:3])

    def test_render_without_a_panel_still_works(self):
        self.screen.render(bytearray(6912))


class tests_font_cache(unittest.TestCase):
    """Lines carrying PC and T-states differ every frame, so the cache
    fills and has to be evicted while the panel keeps drawing."""

    def setUp(self):
        pygame.init()
        self.renderer = PanelRenderer(cols=56, rows=30, scale=2)

    def test_rendering_more_distinct_lines_than_the_cache_holds(self):
        for i in range(2500):
            self.renderer.render(['PC {:04X}  t {}'.format(i, i * 7)])

    def test_cache_stays_bounded(self):
        for i in range(2500):
            self.renderer.render(['PC {:04X}  t {}'.format(i, i * 7)])
        self.assertLessEqual(len(self.renderer._cache), 2001)

    def test_a_repeated_line_is_served_from_the_cache(self):
        first = self.renderer._text('PC 8000', False)
        self.assertIs(first, self.renderer._text('PC 8000', False))
