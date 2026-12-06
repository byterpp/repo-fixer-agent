import pytest
from snake import SnakeGame


class FirstFree:
    """Deterministic rng: always picks the first free cell."""
    def choice(self, seq):
        return seq[0]


class Scripted:
    def __init__(self, cells):
        self.cells = list(cells)
    def choice(self, seq):
        cell = self.cells.pop(0)
        assert cell in seq, f"{cell} is not free"
        return cell


def test_food_placed_on_first_free_cell_sorted():
    g = SnakeGame(4, 4, rng=FirstFree())
    assert g.snake == [(2, 2)] and g.food == (0, 0)


def test_moves_right_by_default_and_turns():
    g = SnakeGame(10, 10, rng=FirstFree())
    g.step()
    assert g.snake == [(6, 5)]
    g.change_direction("up")
    g.step()
    assert g.snake == [(6, 4)]


def test_invalid_direction():
    with pytest.raises(ValueError):
        SnakeGame(5, 5).change_direction("north")


def test_wall_ends_game_and_freezes():
    g = SnakeGame(4, 4, rng=FirstFree())   # head (2, 2), moving right
    g.step()                               # (3, 2)
    g.step()                               # wall
    assert g.game_over and not g.won and g.snake == [(3, 2)]
    g.step()
    assert g.snake == [(3, 2)]


def test_eating_grows_and_scores():
    g = SnakeGame(10, 10, rng=Scripted([(6, 5), (0, 0)]))
    g.step()
    assert g.snake == [(6, 5), (5, 5)] and g.score == 1 and g.food == (0, 0)
    g.step()
    assert g.snake == [(7, 5), (6, 5)]


def test_new_food_never_on_snake():
    g = SnakeGame(3, 1, rng=FirstFree())   # cells (0,0) (1,0) (2,0); snake at (1,0)
    assert g.food == (0, 0)


def test_single_segment_may_reverse():
    g = SnakeGame(10, 10, rng=FirstFree())
    g.change_direction("left")
    g.step()
    assert g.snake == [(4, 5)]


def test_no_reversal_into_itself_even_with_two_quick_turns():
    g = SnakeGame(10, 10, rng=Scripted([(6, 5), (0, 0)]))
    g.step()                         # eats: snake [(6,5), (5,5)], last move right
    g.change_direction("left")       # direct reversal: ignored
    g.step()
    assert g.snake[0] == (7, 5) and not g.game_over
    g.change_direction("up")         # two turns within one step...
    g.change_direction("left")       # ...left is opposite of the last *move* (right): ignored
    g.step()
    assert g.snake[0] == (7, 4) and not g.game_over


def test_hitting_own_body():
    food = [(6, 5), (7, 5), (8, 5), (9, 5), (0, 0)]
    g = SnakeGame(10, 10, rng=Scripted(food))
    for _ in range(4):
        g.step()                     # length 5, head at (9,5)
    for d in ("down", "left", "up"):
        g.change_direction(d)
        g.step()                     # (9,6) -> (8,6) -> (8,5): body, not the leaving tail
    assert g.game_over and not g.won
    assert g.snake[0] == (8, 6)      # the snake did not move into itself


def test_following_own_tail_is_allowed():
    food = [(6, 5), (6, 6), (5, 6), (0, 0)]
    g = SnakeGame(10, 10, rng=Scripted(food))
    g.step()                         # eat (6,5): [(6,5),(5,5)]
    g.change_direction("down")
    g.step()                         # eat (6,6): [(6,6),(6,5),(5,5)]
    g.change_direction("left")
    g.step()                         # eat (5,6): [(5,6),(6,6),(6,5),(5,5)]
    g.change_direction("up")
    g.step()                         # into (5,5), which the tail leaves this step
    assert not g.game_over
    assert g.snake == [(5, 5), (5, 6), (6, 6), (6, 5)]


def test_win_when_board_full():
    g = SnakeGame(2, 1, rng=FirstFree())   # cells (0,0),(1,0); snake (1,0), food (0,0)
    g.change_direction("left")
    g.step()
    assert g.won and g.game_over and g.food is None and g.score == 1
