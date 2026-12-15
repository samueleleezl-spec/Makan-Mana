import random

from flask import flash, g, redirect, render_template, request, url_for

from .auth import login_required
from .db import get_db
from .elo import STARTING_RATING
from .pick import matches
from .ratings import get_personal_ratings, get_ratings, save_match
from .rooms import bp, get_room

# The name of each stage
STAGE_NAMES = {8: "round 1", 4: "semi final", 2: "final"}


# ---------- helpers ----------

def get_restaurants():
    """every restaurant (soon's table) as {id: restaurant}"""
    rows = get_db().execute("SELECT * FROM restaurant").fetchall()
    return {row["id"]: row for row in rows}


def get_member_ids(room):
    rows = get_db().execute(
        "SELECT user_id FROM room_member WHERE room_id = ?", (room["id"],)
    )
    return [row["user_id"] for row in rows]


def get_bracket(room):
    """the restaurant ids in this room's bracket, in order"""
    rows = get_db().execute(
        "SELECT restaurant_id FROM room_place WHERE room_id = ? AND round = ?"
        " ORDER BY position",
        (room["id"], room["round"]),
    )
    return [row["restaurant_id"] for row in rows]


def get_picks(room, user_id):
    """the restaurants this person picked so far, in order"""
    rows = get_db().execute(
        "SELECT winner_id FROM duel WHERE room_id = ? AND round = ? AND user_id = ?"
        " ORDER BY id",
        (room["id"], room["round"], user_id),
    )
    return [row["winner_id"] for row in rows]


# ---------- match history ----------

# 1 row for every 1v1 anyone plays: who picked, the winner, the loser and
# both places' global elo before + after. IF NOT EXISTS = made the 1st
# time it's needed, never wiped
MATCH_HISTORY_TABLE = """
CREATE TABLE IF NOT EXISTS match_history (
  id             INTEGER PRIMARY KEY,
  room_id        INTEGER NOT NULL,
  round          INTEGER NOT NULL,
  user_id        INTEGER NOT NULL,
  winner_id      INTEGER NOT NULL,
  loser_id       INTEGER NOT NULL,
  winner_before  INTEGER NOT NULL,
  winner_after   INTEGER NOT NULL,
  loser_before   INTEGER NOT NULL,
  loser_after    INTEGER NOT NULL,
  played_at      TEXT NOT NULL DEFAULT (datetime('now'))
)
"""


def save_match_history(room, user_id, winner, loser, elo_before, elo_after):
    """saves 1 row in match_history for this 1v1. elo_before / elo_after =
    the global elo of every place, from just before and just after the pick"""
    db = get_db()
    db.execute(MATCH_HISTORY_TABLE)
    db.execute(
        "INSERT INTO match_history (room_id, round, user_id, winner_id, loser_id,"
        " winner_before, winner_after, loser_before, loser_after)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            room["id"], room["round"], user_id, winner, loser,
            elo_before.get(winner, STARTING_RATING), elo_after[winner],
            elo_before.get(loser, STARTING_RATING), elo_after[loser],
        ),
    )
    db.commit()


# ---------- picking the restaurants ----------

def choose_restaurants(room):
    """which restaurants go in the bracket.

    "top" = the ones the room likes most (average personal elo of everyone
    in the room). "random" = any other restaurant, so u find new spots.

      restaurants that match the filters -> bracket
      8 or more -> 8: top 4 + 4 random
      4 to 7    -> 4: top 2 + 2 random
      2 or 3    -> 2: top 2
      1         -> 1: no bracket, it just wins
      0         -> nothing
    """
    # 1. only restaurants that match the room's filters (halal / budget)
    restaurants = [
        r for r in get_restaurants().values()
        if matches(r, room["halal_only"], room["budget"])
    ]

    # 2. how big is the bracket, and how many of those are "top" ones
    if len(restaurants) >= 8:
        size, top_count = 8, 4
    elif len(restaurants) >= 4:
        size, top_count = 4, 2
    elif len(restaurants) >= 2:
        size, top_count = 2, 2
    else:
        return restaurants  # 1 or 0, nothing to pick between

    # 3. sort by the room's average personal elo, best first.
    # if someone never rated a place, it counts as 1000 for them
    everyones_ratings = [get_personal_ratings(user_id) for user_id in get_member_ids(room)]

    def average_elo(restaurant):
        ratings = [r.get(restaurant["id"], STARTING_RATING) for r in everyones_ratings]
        return sum(ratings) / len(ratings)

    random.shuffle(restaurants)  # so ties (e.g. everyone at 1000) are random
    restaurants.sort(key=average_elo, reverse=True)

    # 4. the top ones + random ones from the rest
    top = restaurants[:top_count]
    others = random.sample(restaurants[top_count:], size - top_count)
    bracket = top + others

    # 5. shuffle so who meets who in round 1 is random
    random.shuffle(bracket)
    return bracket


# ---------- the bracket ----------

def next_duel(bracket, picks):
    stage = bracket
    picks_left = list(picks)  # a copy, so we can take picks off the front

    while len(stage) > 1:
        winners = []
        # duels are restaurant 0 vs 1, 2 vs 3, 4 vs 5...
        for i in range(0, len(stage), 2):
            left, right = stage[i], stage[i + 1]
            if not picks_left:
                return left, right, len(stage)  # this duel isn't picked yet
            winners.append(picks_left.pop(0))
        stage = winners  # the winners play each other next

    return None  # all duels picked


# ---------- the pages ----------

@bp.route("/<code>/start", methods=("POST",))
@login_required
def start(code):
    room = get_room(code)
    if room["host_id"] != g.user["id"] or room["status"] != "waiting":
        flash("only the host can start, and only once")
        return redirect(url_for("room.show", code=room["code"]))

    bracket = choose_restaurants(room)
    if not bracket:
        flash("no places match ur filters, make a new room with less")
        return redirect(url_for("room.show", code=room["code"]))

    # save the bracket. position = its spot in the bracket (0, 1, 2...)
    db = get_db()
    for position, restaurant in enumerate(bracket):
        db.execute(
            "INSERT INTO room_place (room_id, round, restaurant_id, position)"
            " VALUES (?, ?, ?, ?)",
            (room["id"], room["round"], restaurant["id"], position),
        )

    # only 1 restaurant = it wins, skip straight to the results
    if len(bracket) == 1:
        db.execute("UPDATE room SET status = 'done' WHERE id = ?", (room["id"],))
        db.commit()
        return redirect(url_for("room.results", code=room["code"]))

    # 'swiping' = the bracket is going (that's the name zarif's lobby uses)
    db.execute("UPDATE room SET status = 'swiping' WHERE id = ?", (room["id"],))
    db.commit()
    return redirect(url_for("room.show", code=room["code"]))


# python names can't start with a number, so the function is one_v_one.
# endpoint="play" keeps flask's name for it as "room.play", which is what
# zarif's lobby button links to
@bp.route("/<code>/1v1", methods=("GET", "POST"), endpoint="play")
@login_required
def one_v_one(code):
    room = get_room(code)
    db = get_db()

    # only ppl in the room who haven't finished, while the bracket is going
    member = db.execute(
        "SELECT * FROM room_member WHERE room_id = ? AND user_id = ?",
        (room["id"], g.user["id"]),
    ).fetchone()
    if member is None or member["done"] or room["status"] != "swiping":
        return redirect(url_for("room.show", code=room["code"]))

    bracket = get_bracket(room)
    picks = get_picks(room, g.user["id"])
    duel = next_duel(bracket, picks)

    # finished = mark them done and send them back to the lobby
    if duel is None:
        db.execute(
            "UPDATE room_member SET done = 1 WHERE room_id = ? AND user_id = ?",
            (room["id"], g.user["id"]),
        )
        db.commit()
        return redirect(url_for("room.show", code=room["code"]))

    left, right, stage_size = duel

    # they clicked a restaurant
    if request.method == "POST":
        winner = request.form.get("winner_id", type=int)
        # only count it if it's 1 of the 2 in their duel
        if winner in (left, right):
            loser = right if winner == left else left
            # OR IGNORE = if they double click, the 2nd click is ignored
            # (the database only allows each restaurant to lose once)
            saved = db.execute(
                "INSERT OR IGNORE INTO duel (room_id, round, user_id, winner_id, loser_id)"
                " VALUES (?, ?, ?, ?, ?)",
                (room["id"], room["round"], g.user["id"], winner, loser),
            )
            db.commit()
            if saved.rowcount == 1:  # 1 = it really got saved
                elo_before = get_ratings()
                save_match(winner, loser, user_id=g.user["id"])  # update the elo
                elo_after = get_ratings()
                save_match_history(room, g.user["id"], winner, loser, elo_before, elo_after)
        # reload the page, so refreshing it doesn't send the pick again
        return redirect(url_for("room.play", code=room["code"]))

    restaurants = get_restaurants()
    return render_template(
        "room/1v1.html",
        room=room,
        pair=[restaurants[left], restaurants[right]],
        stage=STAGE_NAMES[stage_size],
        duel_number=len(picks) + 1,
        total_duels=len(bracket) - 1,  # 8 restaurants = 7 duels
    )


@bp.route("/<code>/results")
@login_required
def results(code):
    room = get_room(code)
    if room["status"] != "done":
        return redirect(url_for("room.show", code=room["code"]))

    db = get_db()
    restaurants = get_restaurants()
    global_elo = get_ratings()

    # every winner from every duel in this room, e.g. [3, 3, 7, 3, 12...]
    all_winners = [
        row["winner_id"] for row in db.execute(
            "SELECT winner_id FROM duel WHERE room_id = ? AND round = ?",
            (room["id"], room["round"]),
        )
    ]

    # the group ranking: each restaurant + how many duels it won
    ranking = []
    for restaurant_id in get_bracket(room):
        place = dict(restaurants[restaurant_id])  # a copy we can add to
        place["wins"] = all_winners.count(restaurant_id)
        place["rating"] = global_elo.get(restaurant_id, STARTING_RATING)
        ranking.append(place)
    # most wins first. if it's a tie, the higher global elo goes first
    ranking.sort(key=lambda place: (place["wins"], place["rating"]), reverse=True)

    # everyone's own pick = the last restaurant they picked (their final)
    members = db.execute(
        "SELECT user.id, user.display_name, room_member.done FROM room_member"
        " JOIN user ON user.id = room_member.user_id"
        " WHERE room_member.room_id = ? ORDER BY room_member.rowid",
        (room["id"],),
    ).fetchall()
    own_picks = []
    for member in members:
        picks = get_picks(room, member["id"])
        if member["done"] and picks:
            own_picks.append({"name": member["display_name"], "pick": restaurants[picks[-1]]["name"]})

    return render_template(
        "room/results.html",
        room=room,
        winner=ranking[0],
        ranking=ranking,
        own_picks=own_picks,
        is_host=room["host_id"] == g.user["id"],
        is_member=g.user["id"] in [member["id"] for member in members],
    )
