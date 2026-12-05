"""group decide room. host makes a room, sends the code to the gc,
everyone joins, then (next steps) everyone swipes the same deck of places"""
import random

from flask import (
    Blueprint, abort, flash, g, redirect, render_template, request, url_for
)

from .auth import login_required
from .db import get_db
from .elo import STARTING_RATING
from .pick import matches, smart_pick
from .ratings import (
    get_group_ratings, get_personal_ratings, get_ratings, save_match
)

bp = Blueprint("room", __name__, url_prefix="/room")

# no 0/O or 1/I so nobody types the code wrong
CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

# bracket order like a real tournament. for 8: best vs worst (1v8), 4v5,
# 2v7, 3v6, so the 2 best can only meet in the final. numbers = spot in
# the ranked list, starting at 0
SEED_ORDER = {8: [0, 7, 3, 4, 1, 6, 2, 5], 4: [0, 3, 1, 2], 2: [0, 1]}
# how many random new places go in each bracket so u still find new spots
NEW_SPOTS = {8: 2, 4: 1, 2: 0}


def get_room(code):
    # .upper() so "k7p2qx" still finds "K7P2QX"
    room = get_db().execute(
        "SELECT * FROM room WHERE code = ?", (code.upper(),)
    ).fetchone()
    if room is None:
        abort(404)
    return room


def pick_deck(room, member_ids):
    """the places for the bracket. no raffle here, its all elo:
    score = the groups elo for a place + the average personal elo of
    everyone in the room. top ones go in, plus a couple random new ones"""
    restaurants = get_db().execute("SELECT * FROM restaurant").fetchall()
    pool = [p for p in restaurants if matches(p, room["halal_only"], room["budget"])]
    # shuffle first so ties (everyone is 1000 at the start) come out random
    random.shuffle(pool)

    group = get_group_ratings(room["id"])
    personal = [get_personal_ratings(user_id) for user_id in member_ids]

    def score(place):
        mine = [ratings.get(place["id"], STARTING_RATING) for ratings in personal]
        return group.get(place["id"], STARTING_RATING) + sum(mine) / len(mine)

    ranked = sorted(pool, key=score, reverse=True)

    # biggest bracket we can fill with the filters: 8, 4 or 2 places
    size = next((n for n in (8, 4, 2) if len(ranked) >= n), 0)
    if size == 0:
        return []
    new = NEW_SPOTS[size]
    top = ranked[:size - new]
    deck = top + random.sample(ranked[size - new:], new)
    return [deck[i] for i in SEED_ORDER[size]]


def add_member(room):
    if room["status"] == "done":
        flash("that room already finished")
        return
    # OR IGNORE = if ur already in, nothing happens instead of an error
    db = get_db()
    db.execute(
        "INSERT OR IGNORE INTO room_member (room_id, user_id) VALUES (?, ?)",
        (room["id"], g.user["id"]),
    )
    db.commit()


@bp.route("/")
@login_required
def index():
    # same budget options as decide for me
    prices = get_db().execute(
        "SELECT DISTINCT price FROM restaurant WHERE price IS NOT NULL ORDER BY price"
    ).fetchall()
    return render_template("room/index.html", prices=prices)


@bp.route("/new", methods=("POST",))
@login_required
def new():
    db = get_db()
    # make codes until we get one nobody has. 32^6 = like a billion codes
    # so its basically always the 1st try
    while True:
        code = "".join(random.choice(CODE_LETTERS) for _ in range(6))
        taken = db.execute("SELECT 1 FROM room WHERE code = ?", (code,)).fetchone()
        if taken is None:
            break

    # the host sets the filters for the whole room
    halal_only = "halal" in request.form
    budget = request.form.get("budget") or None  # "" = any
    cur = db.execute(
        "INSERT INTO room (code, host_id, halal_only, budget) VALUES (?, ?, ?, ?)",
        (code, g.user["id"], halal_only, budget),
    )
    # host is in the room too
    db.execute(
        "INSERT INTO room_member (room_id, user_id) VALUES (?, ?)",
        (cur.lastrowid, g.user["id"]),
    )
    db.commit()
    return redirect(url_for("room.show", code=code))


@bp.route("/join", methods=("POST",))
@login_required
def join_code():
    # the "got a code?" box. strip() bc ppl paste it with spaces
    code = request.form.get("code", "").strip().upper()
    room = get_db().execute("SELECT * FROM room WHERE code = ?", (code,)).fetchone()
    if room is None:
        flash("no room with that code, check it again")
        return redirect(url_for("room.index"))
    add_member(room)
    return redirect(url_for("room.show", code=room["code"]))


@bp.route("/<code>/join", methods=("POST",))
@login_required
def join(code):
    # the join button on the room page (when u open the link someone sent)
    room = get_room(code)
    add_member(room)
    return redirect(url_for("room.show", code=room["code"]))


@bp.route("/<code>/start", methods=("POST",))
@login_required
def start(code):
    room = get_room(code)
    if room["host_id"] != g.user["id"] or room["status"] != "waiting":
        flash("only the host can start, and only once")
        return redirect(url_for("room.show", code=room["code"]))

    db = get_db()
    member_ids = [
        row["user_id"] for row in db.execute(
            "SELECT user_id FROM room_member WHERE room_id = ?", (room["id"],)
        )
    ]
    deck = pick_deck(room, member_ids)
    if len(deck) < 2:
        flash("not enough places match ur filters, make a new room with less")
        return redirect(url_for("room.show", code=room["code"]))

    # enumerate gives 0, 1, 2... so we remember what order the cards go in
    for position, place in enumerate(deck):
        db.execute(
            "INSERT INTO room_place (room_id, round, restaurant_id, position)"
            " VALUES (?, ?, ?, ?)",
            (room["id"], room["round"], place["id"], position),
        )
    db.execute("UPDATE room SET status = 'swiping' WHERE id = ?", (room["id"],))
    db.commit()
    return redirect(url_for("room.show", code=room["code"]))


def finish_swiping(room):
    db = get_db()
    # done = 1 only if it was 0, so if u somehow finish twice (double
    # click etc) the elo doesnt get counted twice. rowcount = rows changed
    cur = db.execute(
        "UPDATE room_member SET done = 1 WHERE room_id = ? AND user_id = ? AND done = 0",
        (room["id"], g.user["id"]),
    )
    db.commit()
    if cur.rowcount == 0:
        return

    swipes = db.execute(
        "SELECT restaurant_id, liked FROM swipe WHERE room_id = ? AND user_id = ?",
        (room["id"], g.user["id"]),
    ).fetchall()
    yes = [s["restaurant_id"] for s in swipes if s["liked"]]
    nope = [s["restaurant_id"] for s in swipes if not s["liked"]]
    # every place u swiped right beats every place u swiped left = lees elo
    # matches. 3 yes and 5 nope = 15 matches
    for winner in yes:
        for loser in nope:
            save_match(winner, loser)


@bp.route("/<code>/swipe", methods=("GET", "POST"))
@login_required
def swipe(code):
    room = get_room(code)
    db = get_db()
    member = db.execute(
        "SELECT * FROM room_member WHERE room_id = ? AND user_id = ?",
        (room["id"], g.user["id"]),
    ).fetchone()
    if member is None or member["done"] or room["status"] != "swiping":
        return redirect(url_for("room.show", code=room["code"]))

    if request.method == "POST":
        place_id = request.form.get("place_id", type=int)
        liked = "yes" in request.form  # which button got pressed
        # only places in this rooms deck count, so nobody can post random ids
        in_deck = db.execute(
            "SELECT 1 FROM room_place WHERE room_id = ? AND restaurant_id = ?",
            (room["id"], place_id),
        ).fetchone()
        if in_deck:
            db.execute(
                "INSERT OR IGNORE INTO swipe (room_id, user_id, restaurant_id, liked)"
                " VALUES (?, ?, ?, ?)",
                (room["id"], g.user["id"], place_id, liked),
            )
            db.commit()
        # back to this page with GET so refreshing doesnt swipe again
        return redirect(url_for("room.swipe", code=room["code"]))

    # next card = the first place in the deck u havent swiped yet
    place = db.execute(
        "SELECT restaurant.* FROM room_place"
        " JOIN restaurant ON restaurant.id = room_place.restaurant_id"
        " WHERE room_place.room_id = ? AND restaurant.id NOT IN"
        " (SELECT restaurant_id FROM swipe WHERE room_id = ? AND user_id = ?)"
        " ORDER BY room_place.position LIMIT 1",
        (room["id"], room["id"], g.user["id"]),
    ).fetchone()
    if place is None:
        finish_swiping(room)
        flash("ur done, wait for the rest")
        return redirect(url_for("room.show", code=room["code"]))

    total = db.execute(
        "SELECT count(*) FROM room_place WHERE room_id = ?", (room["id"],)
    ).fetchone()[0]
    swiped = db.execute(
        "SELECT count(*) FROM swipe WHERE room_id = ? AND user_id = ?",
        (room["id"], g.user["id"]),
    ).fetchone()[0]
    return render_template(
        "room/swipe.html", room=room, place=place, number=swiped + 1, total=total
    )


@bp.route("/<code>/smartpick", methods=("POST",))
@login_required
def smartpick(code):
    # for when the gc is too lazy to swipe. host gets the normal 2 picks
    # with the rooms filters, same page as decide for me
    room = get_room(code)
    if room["host_id"] != g.user["id"]:
        flash("only the host can do that")
        return redirect(url_for("room.show", code=room["code"]))

    restaurants = get_db().execute("SELECT * FROM restaurant").fetchall()
    finalists = smart_pick(
        restaurants, room["halal_only"], room["budget"], ratings=get_ratings()
    )
    if not finalists:
        flash("nothing matches the room filters")
        return redirect(url_for("room.show", code=room["code"]))
    return render_template(
        "decide/pick.html",
        finalists=finalists,
        halal_only=room["halal_only"],
        budget=room["budget"],
    )


@bp.route("/<code>/finish", methods=("POST",))
@login_required
def finish(code):
    # host ends the swiping, even if someone is still going (they snooze
    # they lose)
    room = get_room(code)
    if room["host_id"] == g.user["id"] and room["status"] == "swiping":
        db = get_db()
        db.execute("UPDATE room SET status = 'done' WHERE id = ?", (room["id"],))
        db.commit()
    return redirect(url_for("room.show", code=room["code"]))


@bp.route("/<code>/results")
@login_required
def results(code):
    room = get_room(code)
    if room["status"] != "done":
        return redirect(url_for("room.show", code=room["code"]))

    # every place in the deck + how many ppl swiped yes on it. LEFT JOIN so
    # places nobody swiped still show up, COALESCE turns their empty sum into 0
    places = get_db().execute(
        "SELECT restaurant.*, COALESCE(SUM(swipe.liked), 0) AS yes"
        " FROM room_place"
        " JOIN restaurant ON restaurant.id = room_place.restaurant_id"
        " LEFT JOIN swipe ON swipe.room_id = room_place.room_id"
        "  AND swipe.restaurant_id = room_place.restaurant_id"
        " WHERE room_place.room_id = ? GROUP BY restaurant.id",
        (room["id"],),
    ).fetchall()

    # most yes wins. tie = higher elo wins (missing elo = 1000)
    ratings = get_ratings()
    places = sorted(
        places,
        key=lambda p: (p["yes"], ratings.get(p["id"], 1000)),
        reverse=True,
    )
    return render_template(
        "room/results.html", room=room, winner=places[0], others=places[1:], ratings=ratings
    )


@bp.route("/<code>")
@login_required
def show(code):
    room = get_room(code)
    if room["status"] == "done":
        return redirect(url_for("room.results", code=room["code"]))
    members = get_db().execute(
        "SELECT user.id, user.display_name, room_member.done FROM room_member"
        " JOIN user ON user.id = room_member.user_id"
        " WHERE room_member.room_id = ? ORDER BY user.display_name",
        (room["id"],),
    ).fetchall()
    member_ids = [m["id"] for m in members]
    me_done = any(m["id"] == g.user["id"] and m["done"] for m in members)
    return render_template(
        "room/room.html",
        room=room,
        members=members,
        is_member=g.user["id"] in member_ids,
        is_host=room["host_id"] == g.user["id"],
        me_done=me_done,
        done_count=sum(m["done"] for m in members),
    )
