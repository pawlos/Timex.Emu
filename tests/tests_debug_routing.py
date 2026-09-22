import tests_suite

import os
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame
from keyboard import Keyboard
from joystick import Joystick
from screen import Screen


class FakeUI:
    def __init__(self, consume):
        self.consume = consume
        self.seen = []
        self.toggled = 0

    def handle_key(self, event):
        self.seen.append(event.key)
        return self.consume

    def toggle(self):
        self.toggled += 1


class FakeMachine:
    def __init__(self):
        self.saved = 0
        self.paused = False
        self.turbo = False
        self.rewinding = False

    def save_state(self):
        self.saved += 1


class tests_key_routing(unittest.TestCase):

    def setUp(self):
        pygame.init()
        self.screen = Screen(scale=2)
        self.keyboard = Keyboard()
        self.joystick = Joystick()
        self.machine = FakeMachine()

    def tearDown(self):
        pygame.event.clear()
        self.screen.close()

    def _press(self, key, mod=0):
        pygame.event.post(pygame.event.Event(
            pygame.KEYDOWN, key=key, mod=mod, unicode=''))

    def test_consumed_key_does_not_reach_the_emulated_keyboard(self):
        ui = FakeUI(consume=True)
        self._press(pygame.K_j)
        self.keyboard.handle_events(self.screen, self.joystick,
                                    self.machine, ui)
        self.assertEqual(0xFF, self.keyboard.key_rows[6])

    def test_unconsumed_key_reaches_the_emulated_keyboard(self):
        ui = FakeUI(consume=False)
        self._press(pygame.K_j)
        self.keyboard.handle_events(self.screen, self.joystick,
                                    self.machine, ui)
        self.assertNotEqual(0xFF, self.keyboard.key_rows[6])

    def test_f3_toggles_the_panel(self):
        ui = FakeUI(consume=False)
        self._press(pygame.K_F3)
        self.keyboard.handle_events(self.screen, self.joystick,
                                    self.machine, ui)
        self.assertEqual(1, ui.toggled)

    def test_f8_saves_state_when_the_ui_does_not_consume_it(self):
        ui = FakeUI(consume=False)
        self._press(pygame.K_F8)
        self.keyboard.handle_events(self.screen, self.joystick,
                                    self.machine, ui)
        self.assertEqual(1, self.machine.saved)

    def test_f8_does_not_save_state_when_the_panel_consumes_it(self):
        ui = FakeUI(consume=True)
        self._press(pygame.K_F8)
        self.keyboard.handle_events(self.screen, self.joystick,
                                    self.machine, ui)
        self.assertEqual(0, self.machine.saved)

    def test_without_a_ui_everything_behaves_as_before(self):
        self._press(pygame.K_F8)
        self.keyboard.handle_events(self.screen, self.joystick, self.machine)
        self.assertEqual(1, self.machine.saved)
