# Paints the panel's text lines. Decides nothing; DebugState decides.

import pygame

BACKGROUND = (16, 16, 24)
FOREGROUND = (200, 200, 210)
HIGHLIGHT = (255, 220, 120)
HIGHLIGHT_BG = (40, 40, 60)
CACHE_LIMIT = 2000


class PanelRenderer:
    def __init__(self, cols=56, rows=30, scale=2):
        self.cols = cols
        self.rows = rows
        if not pygame.font.get_init():
            pygame.font.init()
        self.font = pygame.font.SysFont('monospace', 7 * scale)
        advance = self.font.size('0')[0]
        self.line_height = self.font.get_linesize()
        self.width = advance * cols + 8
        self.height = self.line_height * rows + 8
        self._cache = {}

    def _text(self, line, lit):
        key = (line, lit)
        surface = self._cache.get(key)
        if surface is None:
            # Evict before inserting: lines carrying PC and T-states differ
            # every frame, so the cache fills steadily while the panel is
            # open, and clearing after the insert would drop the very
            # surface about to be drawn.
            if len(self._cache) >= CACHE_LIMIT:
                self._cache.clear()
            colour = HIGHLIGHT if lit else FOREGROUND
            surface = self.font.render(line, True, colour)
            self._cache[key] = surface
        return surface

    def render(self, lines, highlight=()):
        surface = pygame.Surface((self.width, self.height))
        surface.fill(BACKGROUND)
        for row, line in enumerate(lines[:self.rows]):
            y = 4 + row * self.line_height
            if row in highlight:
                surface.fill(HIGHLIGHT_BG,
                             (0, y, self.width, self.line_height))
            surface.blit(self._text(line, row in highlight), (4, y))
        return surface
