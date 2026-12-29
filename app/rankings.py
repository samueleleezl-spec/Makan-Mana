from .db import get_db
from .ratings import get_personal_ratings, get_ratings


def get_names():
    names = {}
    for place in get_db().execute("SELECT id, name FROM restaurant"):
        names[place["id"]] = place["name"]
    return names


def sort_order(place):
    return (-place["rating"], place["name"])


def make_ranking(ratings):
    names = get_names()

    ranking = []
    for place_id in ratings:
        if place_id in names:
            ranking.append({
                "name": names[place_id],
                "rating": ratings[place_id],
            })

    ranking.sort(key=sort_order)
    return ranking


def get_global_rankings():
    return make_ranking(get_ratings())


def get_personal_rankings(user_id):
    return make_ranking(get_personal_ratings(user_id))
