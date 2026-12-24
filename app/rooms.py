"""group decide room. host makes a room, sends the code to the gc,
everyone joins, then everyone does a bracket: 2 places at a time, tap
the one u want, winner goes to the next stage till the final"""
import math
import random

from flask import (
    Blueprint, abort, flash, g, redirect, render_template, request, url_for
)

from . import bracket  # lees voting engine
from .auth import login_required
from .db import get_db
from .pick import smart_pick
from .ratings import get_ratings

bp = Blueprint("room", __name__, url_prefix="/room")

# no 0/O or 1/I so nobody types the code wrong
CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
# the time limits the host can pick, in minutes
TIME_LIMITS = (5, 10, 15, 30)


def get_room(code):
    # .upper() so "k7p2qx" still finds "K7P2QX"
    room = get_db().execute(
        "SELECT * FROM room WHERE code = ?", (code.upper(),)
    ).fetchone()
    if room is None:
        abort(404)
    return room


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
    return render_template(
        "room/index.html", prices=prices, my_rooms=my_rooms, time_limits=TIME_LIMITS
    )


@bp.route("/new", methods=("POST",))
@login_required
def new():
    db = get_db()
    # make codes until we get one nobody has. 32^6 = like a billion codes
    # so its basically always the 1st try
    while True:
        code = ""
        for i in range(6):
            code += random.choice(CODE_LETTERS)
        taken = db.execute("SELECT 1 FROM room WHERE code = ?", (code,)).fetchone()
        if taken is None:
            break

    # the host sets the filters for the whole room
    halal_only = "halal" in request.form
    budget = request.form.get("budget") or None  # "" = any
    # optional, like "the boys" or "fyp group". [:40] so nobody pastes an essay
    name = request.form.get("name", "").strip()[:40] or None
    # only the times in the dropdown count, anything else = no limit
    time_limit = request.form.get("time_limit", type=int)
    if time_limit not in TIME_LIMITS:
        time_limit = None
    cur = db.execute(
        "INSERT INTO room (code, name, host_id, halal_only, budget, time_limit)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (code, name, g.user["id"], halal_only, budget, time_limit),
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

    places = bracket.start_bracket(room)
    if places == 0:
        flash("no places match ur filters, make a new room with less")
        return redirect(url_for("room.show", code=room["code"]))

    status = "swiping"
    # only 1 place = nothing to vote on, straight to the results
    if places == 1:
        flash("only 1 place matched ur filters, so this is it")
        status = "done"
    db = get_db()
    db.execute("UPDATE room SET status = ? WHERE id = ?", (status, room["id"]))
    db.commit()
    return redirect(url_for("room.show", code=room["code"]))


@bp.route("/<code>/1v1", methods=("GET", "POST"))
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

    if request.method == "POST":
        bracket.save_pick(room, g.user["id"], request.form.get("winner_id", type=int))
        # back with GET so refreshing the page doesnt pick again
        return redirect(url_for("room.play", code=room["code"]))

    duel = bracket.get_duel(room, g.user["id"])
    if duel is None:
        # bracket finished
        db.execute(
            "UPDATE room_member SET done = 1 WHERE room_id = ? AND user_id = ?",
            (room["id"], g.user["id"]),
        )
        db.commit()
        return redirect(url_for("room.show", code=room["code"]))

    return render_template(
        "room/1v1.html",
        room=room,
        pair=duel["pair"],
        stage=duel["stage"],
        tap=duel["number"],
        taps=duel["total"],
    )


@bp.route("/<code>/results")
@login_required
def results(code):
    room = get_room(code)
    if room["status"] != "done":
        return redirect(url_for("room.show", code=room["code"]))

    members = get_db().execute(
        "SELECT user.id, user.display_name, room_member.done FROM room_member"
        " JOIN user ON user.id = room_member.user_id"
        " WHERE room_member.room_id = ? ORDER BY room_member.rowid",
        (room["id"],),
    ).fetchall()
    picks = []
    is_member = False
    for m in members:
        if m["id"] == g.user["id"]:
            is_member = True
        own_pick = bracket.get_own_pick(room, m["id"])
        if m["done"] and own_pick:
            picks.append({"display_name": m["display_name"], "name": own_pick})

    places = bracket.get_ranking(room)
    return render_template(
        "room/results.html",
        room=room,
        winner=places[0],
        places=places,
        max_wins=places[0]["wins"],  # the longest bar, the rest are a % of it
        picks=picks,
        is_host=room["host_id"] == g.user["id"],
        is_member=is_member,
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
    # same group, new round. everyones personal elo stays so the next
    # deck is picked from what u guys liked last time
    room = get_room(code)
    if room["host_id"] == g.user["id"] and room["status"] == "done":
        db = get_db()
        # closes_at back to NULL so the timer starts again next round
        db.execute(
            "UPDATE room SET status = 'waiting', round = round + 1, closes_at = NULL"
            " WHERE id = ?",
            (room["id"],),
        )
        db.execute("UPDATE room_member SET done = 0 WHERE room_id = ?", (room["id"],))
        db.commit()
    return redirect(url_for("room.show", code=room["code"]))


@bp.route("/<code>")
@login_required
def show(code):
    room = get_room(code)
    db = get_db()

    # time limit. lees start() sends everyone here right after the bracket
    # starts, so the 1st time we see it going = start the timer.
    # shortcut: the room only closes when someone opens the lobby, but the
    # ppl who are done sit here and it reloads every 10 sec, so its fine
    secs_left = None
    if room["status"] == "swiping" and room["time_limit"]:
        if room["closes_at"] is None:
            db.execute(
                "UPDATE room SET closes_at = datetime('now', ?) WHERE id = ?",
                (f"+{room['time_limit']} minutes", room["id"]),
            )
            db.commit()
        # julianday = time in days, so * 86400 = seconds till it closes
        secs_left = db.execute(
            "SELECT (julianday(closes_at) - julianday('now')) * 86400 FROM room WHERE id = ?",
            (room["id"],),
        ).fetchone()[0]
        if secs_left <= 0:
            db.execute("UPDATE room SET status = 'done' WHERE id = ?", (room["id"],))
            db.commit()
            flash("times up! voting closed")
            return redirect(url_for("room.results", code=room["code"]))
        secs_left = math.ceil(secs_left)

    if room["status"] == "done":
        return redirect(url_for("room.results", code=room["code"]))
    members = db.execute(
        "SELECT user.id, user.display_name, room_member.done FROM room_member"
        " JOIN user ON user.id = room_member.user_id"
        " WHERE room_member.room_id = ? ORDER BY user.display_name",
        (room["id"],),
    ).fetchall()
    # am i in this room, am i done, and how many ppl are done
    is_member = False
    me_done = False
    done_count = 0
    for m in members:
        if m["done"]:
            done_count += 1
        if m["id"] == g.user["id"]:
            is_member = True
            if m["done"]:
                me_done = True
    return render_template(
        "room/room.html",
        room=room,
        members=members,
        is_member=is_member,
        is_host=room["host_id"] == g.user["id"],
        me_done=me_done,
        done_count=done_count,
        secs_left=secs_left,
    )
