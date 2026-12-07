"""group decide room. host makes a room, sends the code to the gc,
everyone joins, then everyone does a bracket: 2 places at a time, tap
the one u want, winner goes to the next stage till the final"""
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
    db = get_db()
    prices = db.execute(
        "SELECT DISTINCT price FROM restaurant WHERE price IS NOT NULL ORDER BY price"
    ).fetchall()
    # every room ur in, newest first, so u can go back to ur gc's room
    my_rooms = db.execute(
        "SELECT room.* FROM room JOIN room_member ON room_member.room_id = room.id"
        " WHERE room_member.user_id = ? ORDER BY room.id DESC",
        (g.user["id"],),
    ).fetchall()
    return render_template("room/index.html", prices=prices, my_rooms=my_rooms)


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
    # optional, like "the boys" or "fyp group". [:40] so nobody pastes an essay
    name = request.form.get("name", "").strip()[:40] or None
    cur = db.execute(
        "INSERT INTO room (code, name, host_id, halal_only, budget) VALUES (?, ?, ?, ?, ?)",
        (code, name, g.user["id"], halal_only, budget),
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


@bp.route("/<code>/leave", methods=("POST",))
@login_required
def leave(code):
    room = get_room(code)
    db = get_db()
    db.execute(
        "DELETE FROM room_member WHERE room_id = ? AND user_id = ?",
        (room["id"], g.user["id"]),
    )
    # host left = whoever joined next becomes the host. rowid = the order
    # rows got added, so ORDER BY rowid = who joined first
    if room["host_id"] == g.user["id"]:
        next_host = db.execute(
            "SELECT user_id FROM room_member WHERE room_id = ? ORDER BY rowid LIMIT 1",
            (room["id"],),
        ).fetchone()
        if next_host is not None:
            db.execute(
                "UPDATE room SET host_id = ? WHERE id = ?",
                (next_host["user_id"], room["id"]),
            )
    db.commit()
    flash(f"u left {room['name'] or room['code']}")
    return redirect(url_for("room.index"))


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


def next_duel(deck, winners):
    """deck = place ids in bracket order, winners = who u picked in each
    duel so far, in order. replays ur bracket from the start and gives back
    the next duel as (left, right, places left in this stage), or None if
    ur bracket is done.
    8 places: 4 duels, the 4 winners do 2 duels, the 2 winners do the final"""
    stage = deck
    i = 0  # which of ur picks were up to
    while len(stage) > 1:
        next_stage = []
        # zip(stage[0::2], stage[1::2]) pairs them up: (1st, 2nd), (3rd, 4th)...
        for left, right in zip(stage[0::2], stage[1::2]):
            if i < len(winners):
                next_stage.append(winners[i])
                i += 1
            else:
                return left, right, len(stage)
        stage = next_stage
    return None


STAGE_NAMES = {8: "round 1", 4: "semi final", 2: "final"}


@bp.route("/<code>/play", methods=("GET", "POST"))
@login_required
def play(code):
    room = get_room(code)
    db = get_db()
    member = db.execute(
        "SELECT * FROM room_member WHERE room_id = ? AND user_id = ?",
        (room["id"], g.user["id"]),
    ).fetchone()
    if member is None or member["done"] or room["status"] != "swiping":
        return redirect(url_for("room.show", code=room["code"]))

    deck = [row["restaurant_id"] for row in db.execute(
        "SELECT restaurant_id FROM room_place WHERE room_id = ? AND round = ?"
        " ORDER BY position",
        (room["id"], room["round"]),
    )]
    winners = [row["winner_id"] for row in db.execute(
        "SELECT winner_id FROM duel WHERE room_id = ? AND round = ? AND user_id = ?"
        " ORDER BY id",
        (room["id"], room["round"], g.user["id"]),
    )]
    duel = next_duel(deck, winners)

    if request.method == "POST" and duel is not None:
        left, right, _ = duel
        winner_id = request.form.get("winner_id", type=int)
        # only the 2 places in ur current duel count, so nobody can post
        # random ids, and double tapping doesnt count twice
        if winner_id in (left, right):
            loser_id = right if winner_id == left else left
            # OR IGNORE + the one_loss_each index = if u tap twice super fast
            # the 2nd one gets ignored. rowcount 0 = it got ignored
            cur = db.execute(
                "INSERT OR IGNORE INTO duel (room_id, round, user_id, winner_id, loser_id)"
                " VALUES (?, ?, ?, ?, ?)",
                (room["id"], room["round"], g.user["id"], winner_id, loser_id),
            )
            if cur.rowcount == 1:
                # every tap = one of lees elo matches, for everyone, u and ur group
                save_match(winner_id, loser_id, user_id=g.user["id"], room_id=room["id"])
        # back with GET so refreshing the page doesnt pick again
        return redirect(url_for("room.play", code=room["code"]))

    if duel is None:
        db.execute(
            "UPDATE room_member SET done = 1 WHERE room_id = ? AND user_id = ?",
            (room["id"], g.user["id"]),
        )
        db.commit()
        return redirect(url_for("room.show", code=room["code"]))

    left, right, stage = duel
    rows = db.execute(
        "SELECT * FROM restaurant WHERE id IN (?, ?)", (left, right)
    ).fetchall()
    places = {row["id"]: row for row in rows}
    return render_template(
        "room/play.html",
        room=room,
        pair=[places[left], places[right]],
        stage=STAGE_NAMES[stage],
        tap=len(winners) + 1,
        taps=len(deck) - 1,  # 8 places = 7 duels
    )


@bp.route("/<code>/smartpick", methods=("POST",))
@login_required
def smartpick(code):
    # for when the gc is too lazy to do the bracket. host gets the normal 2 picks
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


@bp.route("/<code>/again", methods=("POST",))
@login_required
def again(code):
    # same group, new round. the group elo stays so the next deck is
    # picked from what u guys liked last time
    room = get_room(code)
    if room["host_id"] == g.user["id"] and room["status"] == "done":
        db = get_db()
        db.execute(
            "UPDATE room SET status = 'waiting', round = round + 1 WHERE id = ?",
            (room["id"],),
        )
        db.execute("UPDATE room_member SET done = 0 WHERE room_id = ?", (room["id"],))
        db.commit()
    return redirect(url_for("room.show", code=room["code"]))


@bp.route("/<code>/results")
@login_required
def results(code):
    room = get_room(code)
    if room["status"] != "done":
        return redirect(url_for("room.show", code=room["code"]))

    db = get_db()
    # every place in this rounds deck + how many duels it won. LEFT JOIN so
    # places that never won still show up (with 0)
    places = db.execute(
        "SELECT restaurant.*, COUNT(duel.id) AS wins FROM room_place"
        " JOIN restaurant ON restaurant.id = room_place.restaurant_id"
        " LEFT JOIN duel ON duel.room_id = room_place.room_id"
        "  AND duel.round = room_place.round"
        "  AND duel.winner_id = room_place.restaurant_id"
        " WHERE room_place.room_id = ? AND room_place.round = ?"
        " GROUP BY restaurant.id",
        (room["id"], room["round"]),
    ).fetchall()

    # most wins = winner. tie = higher group elo
    group = get_group_ratings(room["id"])
    places = sorted(
        places,
        key=lambda p: (p["wins"], group.get(p["id"], STARTING_RATING)),
        reverse=True,
    )

    # each persons own pick = whoever won their final (their last duel)
    picks = db.execute(
        "SELECT user.display_name, restaurant.name FROM duel"
        " JOIN user ON user.id = duel.user_id"
        " JOIN restaurant ON restaurant.id = duel.winner_id"
        " WHERE duel.id IN (SELECT MAX(id) FROM duel WHERE room_id = ? AND round = ?"
        "  GROUP BY user_id)"
        " AND duel.user_id IN (SELECT user_id FROM room_member WHERE room_id = ? AND done = 1)",
        (room["id"], room["round"], room["id"]),
    ).fetchall()

    return render_template(
        "room/results.html",
        room=room,
        winner=places[0],
        places=places,
        picks=picks,
        group=group,
        is_host=room["host_id"] == g.user["id"],
        is_member=db.execute(
            "SELECT 1 FROM room_member WHERE room_id = ? AND user_id = ?",
            (room["id"], g.user["id"]),
        ).fetchone() is not None,
        max_wins=places[0]["wins"],  # the longest bar, the rest are a % of it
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
    # the groups top 3 by group elo, only shows up after the 1st round
    faves = get_db().execute(
        "SELECT restaurant.name, group_rating.rating FROM group_rating"
        " JOIN restaurant ON restaurant.id = group_rating.restaurant_id"
        " WHERE group_rating.room_id = ? ORDER BY group_rating.rating DESC LIMIT 3",
        (room["id"],),
    ).fetchall()
    return render_template(
        "room/room.html",
        room=room,
        members=members,
        is_member=g.user["id"] in member_ids,
        is_host=room["host_id"] == g.user["id"],
        me_done=me_done,
        done_count=sum(m["done"] for m in members),
        faves=faves,
    )
