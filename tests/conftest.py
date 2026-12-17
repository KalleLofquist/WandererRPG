# tests/conftest.py — shared fixtures: headless pygame setup and audio isolation.
#
# SDL_VIDEODRIVER / SDL_AUDIODRIVER must be set before pygame is imported so
# every test (and every module imported at collection time) runs headlessly.

import os

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
# Force dummy drivers even if the developer's shell already set them, so the
# suite is deterministic and never tries to open a real window/audio device.
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pygame
import pytest

from settings import SCREEN_HEIGHT, SCREEN_WIDTH


@pytest.fixture(scope="session", autouse=True)
def pygame_session():
    """Initialise pygame exactly once per session with a dummy display."""
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    yield screen
    pygame.quit()


# Globals in sounds.py that cache generated Sound objects / the music channel.
_SOUND_GLOBALS = (
    "_swing",
    "_hit_enemy",
    "_hit_player",
    "_potion",
    "_dialogue",
    "_level_up_sound",
    "_town_drone",
    "_dungeon_drone",
    "_music_channel",
)


@pytest.fixture(autouse=True)
def reset_sound_and_events():
    """Keep tests independent: no cached sounds, no leftover input events."""
    import sounds

    for name in _SOUND_GLOBALS:
        setattr(sounds, name, None)
    pygame.event.clear()
    yield
