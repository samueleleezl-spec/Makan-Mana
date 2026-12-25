from flask import Blueprint, g, render_template

from .db import get_db
from .elo import STARTING_RATING
from .ratings import get_personal_ratings, get_ratings

bp = Blueprint("rankings", __name__, url_prefix="/rankings")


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


def get_global_rankings():
    """every restaurant with its global elo (everyone's votes)"""
    names = get_names()
    ratings = get_ratings()

    ranking = []
    for place_id in names:
        ranking.append({
            "name": names[place_id],
            "rating": ratings.get(place_id, STARTING_RATING),
        })

    ranking.sort(key=sort_order)
    return ranking


def get_personal_rankings(user_id):
    """only the restaurants this person voted on, with their own elo"""
    names = get_names()
    ratings = get_personal_ratings(user_id)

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


@bp.route("/")
def index():
    # personal only shows if ur logged in
    personal = None
    if g.user:
        personal = get_personal_rankings(g.user["id"])

    return render_template(
        "rankings.html", ranking=get_global_rankings(), personal=personal
    )
