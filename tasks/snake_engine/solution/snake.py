"""Snake game logic, without graphics. See the issue for the specification."""
import random

DIRECTIONS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
OPPOSITE = {"up": "down", "down": "up", "left": "right", "right": "left"}


class SnakeGame:
    def __init__(self, width=10, height=10, rng=None):
        self.width, self.height = width, height
        self.rng = rng or random.Random()
        self.snake = [(width // 2, height // 2)]
        self.direction = "right"
        self.last_moved = "right"
        self.score = 0
        self.game_over = False
        self.won = False
        self.food = None
        self._place_food()

    def _place_food(self):
        occupied = set(self.snake)
        free = sorted((x, y) for x in range(self.width) for y in range(self.height) if (x, y) not in occupied)
        if not free:
            self.food, self.won, self.game_over = None, True, True
        else:
            self.food = self.rng.choice(free)

    def change_direction(self, direction):
        if direction not in DIRECTIONS:
            raise ValueError(f"Unknown direction: {direction!r}")
        if len(self.snake) > 1 and direction == OPPOSITE[self.last_moved]:
            return
        self.direction = direction

    def step(self):
        if self.game_over:
            return
        dx, dy = DIRECTIONS[self.direction]
        hx, hy = self.snake[0]
        head = (hx + dx, hy + dy)
        if not (0 <= head[0] < self.width and 0 <= head[1] < self.height):
            self.game_over = True
            return
        grows = head == self.food
        body = self.snake if grows else self.snake[:-1]
        if head in body:
            self.game_over = True
            return
        self.snake = [head, *body]
        self.last_moved = self.direction
        if grows:
            self.score += 1
            self._place_food()
