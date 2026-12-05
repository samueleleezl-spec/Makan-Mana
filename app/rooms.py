"""group decide room. host makes a room, sends the code to the gc,
everyone joins, then (next steps) everyone swipes the same deck of places"""
import random

from flask import (
    Blueprint, abort, flash, g, redirect, render_template, request, url_for
)

from .auth import login_required
from .db import get_db
from .decide import get_ratings
from .pick import deal

bp = Blueprint("room", __name__, url_prefix="/room")

# no 0/O or 1/I so nobody types the code wrong
CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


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
    restaurants = db.execute("SELECT * FROM restaurant").fetchall()
    deck = deal(restaurants, room["halal_only"], room["budget"], get_ratings())
    if len(deck) < 2:
        flash("not enough places match ur filters, make a new room with less")
        return redirect(url_for("room.show", code=room["code"]))

    # enumerate gives 0, 1, 2... so we remember what order the cards go in
    for position, place in enumerate(deck):
        db.execute(
            "INSERT INTO room_place (room_id, restaurant_id, position) VALUES (?, ?, ?)",
            (room["id"], place["id"], position),
        )
    db.execute("UPDATE room SET status = 'swiping' WHERE id = ?", (room["id"],))
    db.commit()
    return redirect(url_for("room.show", code=room["code"]))


@bp.route("/<code>")
@login_required
def show(code):
    room = get_room(code)
    members = get_db().execute(
        "SELECT user.id, user.display_name, room_member.done FROM room_member"
        " JOIN user ON user.id = room_member.user_id"
        " WHERE room_member.room_id = ? ORDER BY user.display_name",
        (room["id"],),
    ).fetchall()
    member_ids = [m["id"] for m in members]
    return render_template(
        "room/room.html",
        room=room,
        members=members,
        is_member=g.user["id"] in member_ids,
        is_host=room["host_id"] == g.user["id"],
    )
