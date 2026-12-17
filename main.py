# main.py — Entry point: initialises pygame and starts the Game.

import pygame
import sounds   # procedural audio module; imported before pygame.init() for clarity

from settings import SCREEN_WIDTH, SCREEN_HEIGHT
from game import Game


def main():
    # Pre-initialise the mixer BEFORE pygame.init()
    pygame.mixer.pre_init(44100, -16, 1, 512)
    pygame.init()
    sounds.init()   # generate all procedural audio assets

    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    clock  = pygame.time.Clock()

    game = Game(screen, clock)
    try:
        game.run()
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
