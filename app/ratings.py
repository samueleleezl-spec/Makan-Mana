"""saving lees elo in the db. 3 kinds of rating for every place:
  - everyone  (restaurant_rating) = the whole campus
  - personal  (personal_rating)   = just what u like, decide for me uses it
  - group     (group_rating)      = what ur room / gc likes
every time someone picks a place over another one, all of them update"""
from .db import get_db
from .elo import STARTING_RATING, play_match


def get_ratings():
    rows = get_db().execute("SELECT restaurant_id, rating FROM restaurant_rating")
    return {row["restaurant_id"]: row["rating"] for row in rows}


def get_personal_ratings(user_id):
    rows = get_db().execute(
        "SELECT restaurant_id, rating FROM personal_rating WHERE user_id = ?", (user_id,)
    )
    return {row["restaurant_id"]: row["rating"] for row in rows}


def get_group_ratings(room_id):
    rows = get_db().execute(
        "SELECT restaurant_id, rating FROM group_rating WHERE room_id = ?", (room_id,)
    )
    return {row["restaurant_id"]: row["rating"] for row in rows}


def new_ratings(ratings, winner_id, loser_id):
    # places nobody rated yet start at 1000
    return play_match(
        ratings.get(winner_id, STARTING_RATING),
        ratings.get(loser_id, STARTING_RATING),
    )


def save_match(winner_id, loser_id, user_id=None, room_id=None):
    """winner beat loser. always updates everyones rating, plus the persons
    and the groups if u give them. INSERT OR REPLACE makes the row if its
    the first time that place got rated"""
    db = get_db()

    w, l = new_ratings(get_ratings(), winner_id, loser_id)
    db.execute("INSERT OR REPLACE INTO restaurant_rating VALUES (?, ?)", (winner_id, w))
    db.execute("INSERT OR REPLACE INTO restaurant_rating VALUES (?, ?)", (loser_id, l))

    if user_id is not None:
        w, l = new_ratings(get_personal_ratings(user_id), winner_id, loser_id)
        db.execute("INSERT OR REPLACE INTO personal_rating VALUES (?, ?, ?)", (user_id, winner_id, w))
        db.execute("INSERT OR REPLACE INTO personal_rating VALUES (?, ?, ?)", (user_id, loser_id, l))

    if room_id is not None:
        w, l = new_ratings(get_group_ratings(room_id), winner_id, loser_id)
        db.execute("INSERT OR REPLACE INTO group_rating VALUES (?, ?, ?)", (room_id, winner_id, w))
        db.execute("INSERT OR REPLACE INTO group_rating VALUES (?, ?, ?)", (room_id, loser_id, l))

    db.commit()
