"""elo math, written by lee (Lee Zheng Long) in voting/EloEngine.py on his
Voting branch. copied here as is so the app can use it, all credit to him.
only the math came over, the ratings get saved in the db instead of his
global_ratings dict so they dont reset every time the app restarts"""

STARTING_RATING = 1000


def expected_score(rating_a, rating_b):
    return 1 / (1 + 10 ** ((rating_b - rating_a) / 400))


def new_rating(old_rating, expected, actual, k=32):
    return old_rating + k * (actual - expected)


def play_match(winner_rating, loser_rating, k=32):
    expected_winner = expected_score(winner_rating, loser_rating)
    expected_loser = expected_score(loser_rating, winner_rating)

    new_winner = new_rating(winner_rating, expected_winner, 1, k)
    new_loser = new_rating(loser_rating, expected_loser, 0, k)

    return round(new_winner), round(new_loser)
