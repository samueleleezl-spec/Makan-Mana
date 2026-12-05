from flask import (
    Blueprint, flash, redirect, render_template, request, session, url_for
)

from .auth import login_required
from .db import get_db
from .elo import STARTING_RATING, play_match
from .pick import smart_pick

bp = Blueprint("decide", __name__, url_prefix="/decide")


def get_ratings():
    # every places elo as {id: rating}. places nobody rated yet arent in
    # the table, smart pick counts them as 1000
    rows = get_db().execute("SELECT restaurant_id, rating FROM restaurant_rating")
    return {row["restaurant_id"]: row["rating"] for row in rows}


def save_match(winner_id, loser_id):
    # winner beat loser = one of lees elo matches. both new ratings get
    # saved, INSERT OR REPLACE makes the row if its their first match
    ratings = get_ratings()
    new_winner, new_loser = play_match(
        ratings.get(winner_id, STARTING_RATING),
        ratings.get(loser_id, STARTING_RATING),
    )
    db = get_db()
    db.execute(
        "INSERT OR REPLACE INTO restaurant_rating (restaurant_id, rating) VALUES (?, ?)",
        (winner_id, new_winner),
    )
    db.execute(
        "INSERT OR REPLACE INTO restaurant_rating (restaurant_id, rating) VALUES (?, ?)",
        (loser_id, new_loser),
    )
    db.commit()


@bp.route("/")
@login_required
def form():
    # budget options come straight from soons restaurant data so they
    # always match what the restaurants actually say
    prices = get_db().execute(
        "SELECT DISTINCT price FROM restaurant WHERE price IS NOT NULL ORDER BY price"
    ).fetchall()
    return render_template("decide/form.html", prices=prices)


@bp.route("/pick", methods=("POST",))
@login_required
def pick():
    # a checkbox only gets sent if its ticked, so "is it in the form" = ticked
    halal_only = "halal" in request.form
    budget = request.form.get("budget")  # "" means any
    # only there when u press "show me 2 others" = the 2 u just saw.
    # getlist bc theres 2 of them, type=int throws away junk
    skip_ids = request.form.getlist("skip", type=int)
    # the places u picked lately (saved in choose() below)
    recent_ids = session.get("recent", [])

    restaurants = get_db().execute("SELECT * FROM restaurant").fetchall()
    finalists = smart_pick(
        restaurants, halal_only, budget, skip_ids, recent_ids, get_ratings()
    )

    if not finalists:
        flash("nothing matches that, try less filters")
        return redirect(url_for("decide.form"))

    # send the filters back to the page too so "show me 2 others" can
    # use the same ones again
    return render_template(
        "decide/pick.html", finalists=finalists, halal_only=halal_only, budget=budget
    )


@bp.route("/choose", methods=("POST",))
@login_required
def choose():
    # type=int turns "5" into 5, and gives None if someone sends junk
    # instead of crashing
    place_id = request.form.get("place_id", type=int)
    place = get_db().execute(
        "SELECT * FROM restaurant WHERE id = ?", (place_id,)
    ).fetchone()

    if place is None:
        flash("couldnt find that place, try again")
        return redirect(url_for("decide.form"))

    # remember what u picked so smart pick doesnt keep giving u the same
    # spot. newest goes first, [:5] keeps only the last 5.
    # shortcut: lives in the login cookie so it resets when u log out.
    # proper table comes with the decide room (needs the gc to ok it)
    recent = session.get("recent", [])
    session["recent"] = ([place_id] + recent)[:5]

    # the one u didnt pick loses to the one u did
    # shortcut: someone could spam this form to pump a place, fine for a
    # uni project, rooms will have 1 vote per person
    other_id = request.form.get("other_id", type=int)
    other = get_db().execute(
        "SELECT id FROM restaurant WHERE id = ?", (other_id,)
    ).fetchone()
    if other is not None and other_id != place_id:
        save_match(place_id, other_id)

    return render_template("decide/done.html", place=place)
