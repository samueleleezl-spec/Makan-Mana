"""the voting engine (lee's part). only python: no pages, no html.

rooms.py imports this file and calls these 5:
  start_bracket(room)               picks + saves the restaurants
  get_duel(room, user_id)           the 2 restaurants to show next
  save_pick(room, user_id, winner)  saves a pick + updates the elo
  get_ranking(room)                 the group ranking, winner first
  get_own_pick(room, user_id)       who won this person's final
"""
import random

from .db import get_db
from .elo import STARTING_RATING
from .pick import matches
from .ratings import get_personal_ratings, get_ratings, save_match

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


# ---------- what rooms.py calls ----------

def start_bracket(room):
    """picks the restaurants and saves them as this round's bracket.
    gives back how many got in: 8, 4, 2, 1 or 0.

    no commit here: rooms.py changes the room's status right after, then
    commits, so both get saved together or not at all"""
    bracket = choose_restaurants(room)
    for position, restaurant in enumerate(bracket):
        get_db().execute(
            "INSERT INTO room_place (room_id, round, restaurant_id, position)"
            " VALUES (?, ?, ?, ?)",
            (room["id"], room["round"], restaurant["id"], position),
        )
    return len(bracket)


def get_duel(room, user_id):
    """this person's next duel, or None if their bracket is finished"""
    bracket = get_bracket(room)
    picks = get_picks(room, user_id)
    duel = next_duel(bracket, picks)
    if duel is None:
        return None

    left, right, stage_size = duel
    restaurants = get_restaurants()
    return {
        "pair": [restaurants[left], restaurants[right]],
        "stage": STAGE_NAMES[stage_size],
        "number": len(picks) + 1,
        "total": len(bracket) - 1,  # 8 restaurants = 7 duels
    }


def save_pick(room, user_id, winner):
    """saves who won this 1v1 and updates the elo. winner = restaurant id"""
    duel = next_duel(get_bracket(room), get_picks(room, user_id))
    if duel is None:
        return
    left, right, _ = duel
    # only count it if it's 1 of the 2 in their duel
    if winner not in (left, right):
        return
    loser = right if winner == left else left

    db = get_db()
    # OR IGNORE = if they double click, the 2nd click is ignored
    # (the database only allows each restaurant to lose once)
    saved = db.execute(
        "INSERT OR IGNORE INTO duel (room_id, round, user_id, winner_id, loser_id)"
        " VALUES (?, ?, ?, ?, ?)",
        (room["id"], room["round"], user_id, winner, loser),
    )
    db.commit()
    if saved.rowcount == 1:  # 1 = it really got saved
        elo_before = get_ratings()
        save_match(winner, loser, user_id=user_id)  # update the elo
        elo_after = get_ratings()
        save_match_history(room, user_id, winner, loser, elo_before, elo_after)


def get_ranking(room):
    """every restaurant in the bracket with its "wins" and "rating", the
    group's winner first. 1 pick = 1 win"""
    restaurants = get_restaurants()
    global_elo = get_ratings()
    all_winners = [
        row["winner_id"] for row in get_db().execute(
            "SELECT winner_id FROM duel WHERE room_id = ? AND round = ?",
            (room["id"], room["round"]),
        )
    ]

    ranking = []
    for restaurant_id in get_bracket(room):
        place = dict(restaurants[restaurant_id])  # a copy we can add to
        place["wins"] = all_winners.count(restaurant_id)
        place["rating"] = global_elo.get(restaurant_id, STARTING_RATING)
        ranking.append(place)
    # most wins first. if it's a tie, the higher global elo goes first
    ranking.sort(key=lambda place: (place["wins"], place["rating"]), reverse=True)
    return ranking


def get_own_pick(room, user_id):
    """the name of the restaurant that won this person's final (their last
    pick), or None if they haven't picked anything"""
    picks = get_picks(room, user_id)
    if not picks:
        return None
    return get_restaurants()[picks[-1]]["name"]
