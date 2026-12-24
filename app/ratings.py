"""saving lees elo in the db. 2 kinds of rating for every place:
  - everyone  (restaurant_rating) = the whole campus
  - personal  (personal_rating)   = just what u like, decide for me and
                                    the room bracket both use it
every time someone picks a place over another one, both update"""
from .db import get_db
from .elo import STARTING_RATING, play_match


def get_ratings():
    """everyones elo, like {restaurant id: elo}"""
    rows = get_db().execute("SELECT restaurant_id, rating FROM restaurant_rating")
    ratings = {}
    for row in rows:
        ratings[row["restaurant_id"]] = row["rating"]
    return ratings


def get_personal_ratings(user_id):
    """same but only what this person thinks"""
    rows = get_db().execute(
        "SELECT restaurant_id, rating FROM personal_rating WHERE user_id = ?", (user_id,)
    )
    ratings = {}
    for row in rows:
        ratings[row["restaurant_id"]] = row["rating"]
    return ratings


def mix_ratings(campus, personal):
    """campus elo + my elo - 1000, so both always count. 1200 on campus and
    984 for me = 1184. i never rated it = just the campus elo"""
    mixed = {}
    for place_id in campus:
        mixed[place_id] = campus[place_id]
    for place_id in personal:
        campus_elo = campus.get(place_id, STARTING_RATING)
        mixed[place_id] = campus_elo + personal[place_id] - STARTING_RATING
    return mixed


def new_ratings(ratings, winner_id, loser_id):
    # places nobody rated yet start at 1000
    return play_match(
        ratings.get(winner_id, STARTING_RATING),
        ratings.get(loser_id, STARTING_RATING),
    )


def save_match(winner_id, loser_id, user_id):
    """winner beat loser, picked by user_id. updates everyones rating and
    that persons own. INSERT OR REPLACE makes the row if its the first time
    that place got rated"""
    db = get_db()

    w, l = new_ratings(get_ratings(), winner_id, loser_id)
    db.execute("INSERT OR REPLACE INTO restaurant_rating VALUES (?, ?)", (winner_id, w))
    db.execute("INSERT OR REPLACE INTO restaurant_rating VALUES (?, ?)", (loser_id, l))

    w, l = new_ratings(get_personal_ratings(user_id), winner_id, loser_id)
    db.execute("INSERT OR REPLACE INTO personal_rating VALUES (?, ?, ?)", (user_id, winner_id, w))
    db.execute("INSERT OR REPLACE INTO personal_rating VALUES (?, ?, ?)", (user_id, loser_id, l))

    db.commit()
