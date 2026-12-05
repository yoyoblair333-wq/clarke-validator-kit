"""Exercise 2: a scoreboard that adds up points per player."""


def test_points_add_up(lab):
    board, _ = lab.deploy("contract.py")
    lab.call(board, "add_points", "ada", 3)
    lab.call(board, "add_points", "ada", 4)
    assert lab.call(board, "score_of", "ada") == 7
    assert lab.call(board, "score_of", "bob") == 0
