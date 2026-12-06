"""Snake game logic, without graphics. See the issue for the specification."""
import random


class SnakeGame:
    def __init__(self, width=10, height=10, rng=None):
        raise NotImplementedError

    def change_direction(self, direction):
        raise NotImplementedError

    def step(self):
        raise NotImplementedError
