from .db import get_db
from .ratings import get_personal_ratings, get_ratings


def get_names():
    """{restaurant id: restaurant name}"""
    names = {}
    for place in get_db().execute("SELECT id, name FROM restaurant"):
        names[place["id"]] = place["name"]
    return names


def sort_order(place):
    # highest elo first, then a to z.
    # the minus sign flips it so big numbers come first
    return (-place["rating"], place["name"])


def make_ranking(ratings):
    """turns {restaurant id: elo} into a sorted list with names.
    only places with votes have an elo saved, so only those show up"""
    names = get_names()

    ranking = []
    for place_id in ratings:
        # skip it if the restaurant got deleted
        if place_id in names:
            ranking.append({
                "name": names[place_id],
                "rating": ratings[place_id],
            })

    ranking.sort(key=sort_order)
    return ranking


def get_global_rankings():
    """everyone's votes"""
    return make_ranking(get_ratings())


def get_personal_rankings(user_id):
    """only this person's votes"""
    return make_ranking(get_personal_ratings(user_id))
