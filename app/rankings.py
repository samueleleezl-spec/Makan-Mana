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


def count_wins(rows):
    """turns duel rows into {restaurant id: how many 1v1s it won}"""
    wins = {}
    for row in rows:
        place_id = row["winner_id"]
        wins[place_id] = wins.get(place_id, 0) + 1
    return wins


def sort_order(place):
    # highest elo first, then most wins, then a to z.
    # the minus sign flips it so big numbers come first
    return (-place["rating"], -place["wins"], place["name"])


def get_global_rankings():
    """every restaurant with its global elo and how many 1v1s it won (everyone)"""
    names = get_names()
    ratings = get_ratings()
    wins = count_wins(get_db().execute("SELECT winner_id FROM duel"))

    ranking = []
    for place_id in names:
        ranking.append({
            "name": names[place_id],
            "rating": ratings.get(place_id, STARTING_RATING),
            "wins": wins.get(place_id, 0),
        })

    ranking.sort(key=sort_order)
    return ranking


def get_personal_rankings(user_id):
    """only the restaurants this person voted on, with their own elo and how
    many 1v1s that place won when this person picked"""
    names = get_names()
    ratings = get_personal_ratings(user_id)
    wins = count_wins(
        get_db().execute("SELECT winner_id FROM duel WHERE user_id = ?", (user_id,))
    )

    ranking = []
    for place_id in ratings:
        # skip it if the restaurant got deleted
        if place_id in names:
            ranking.append({
                "name": names[place_id],
                "rating": ratings[place_id],
                "wins": wins.get(place_id, 0),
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
