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

STARTING_RATING = 1000
global_ratings = {}
personal_ratings = {}

def get_global_rating(restaurant):
    return global_ratings.get(restaurant, STARTING_RATING)

def get_personal_rating(user, restaurant):
    user_ratings = personal_ratings.get(user, {})
    return user_ratings.get(restaurant, STARTING_RATING)

def record_vote(user, winner, loser):
    # 1. look up
    winner_rating = get_global_rating(winner)
    loser_rating = get_global_rating(loser)

    # 2. run the match
    new_winner, new_loser = play_match(winner_rating, loser_rating)

    # 3. save
    global_ratings[winner] = new_winner
    global_ratings[loser] = new_loser
      
    # --- personal ---
    if user not in personal_ratings:
        personal_ratings[user] = {}

    p_winner = get_personal_rating(user, winner)
    p_loser = get_personal_rating(user, loser)

    new_p_winner, new_p_loser = play_match(p_winner, p_loser)

    personal_ratings[user][winner] = new_p_winner
    personal_ratings[user][loser] = new_p_loser

def get_global_rankings():
    return sorted(global_ratings.items(), key=lambda pair: pair[1], reverse=True)

def get_personal_rankings(user):
    user_ratings = personal_ratings.get(user, {})
    return sorted(user_ratings.items(), key=lambda pair: pair[1], reverse=True)


def difference_in_rating(after, before):
    return after - before

