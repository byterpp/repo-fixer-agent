from snake import SnakeGame


def test_initial_state():
    g = SnakeGame(10, 10)
    assert g.snake == [(5, 5)]
    assert g.score == 0 and not g.game_over
    assert g.food != (5, 5)
