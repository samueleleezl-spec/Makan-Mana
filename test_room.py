"""quick check that the group decide room works start to finish.
run it with: python test_room.py

same style as the other tests, just asserts. 2 fake ppl (ali = host,
bala = friend) make a room, join, do the bracket, and get a winner
"""
import os
import re
import tempfile

from markupsafe import escape  # same escaping jinja does, & -> &amp; etc

from app import create_app
from app.db import get_db, init_db

fd, db_path = tempfile.mkstemp(suffix=".sqlite")
os.close(fd)

app = create_app()
app.config["DATABASE"] = db_path
app.config["MAIL_DIR"] = tempfile.mkdtemp()  # signing up sends a fake email
app.config["MAIL_USERNAME"] = None  # never send real emails from the test
app.config["TESTING"] = True
with app.app_context():
    init_db()
    for sql in ("restaurants.sql", "rooms.sql"):
        with app.open_resource(sql) as f:
            get_db().executescript(f.read().decode("utf8"))


def make_user(email, name):
    c = app.test_client()
    c.post("/auth/register", data={"email": email, "display_name": name, "password": "abc123"})
    c.post("/auth/login", data={"email": email, "password": "abc123"})
    return c


def play_bracket(c, code, keep):
    # goes thru the whole bracket. no keep = always picks the left one.
    # with keep = picks the left one if its in keep, otherwise the right one.
    # gives back the places it picked
    picked = []
    while True:
        r = c.get(f"/room/{code}/1v1")
        if r.status_code == 302:  # bracket done, sent back to the room
            return picked
        cards = re.findall(rb'name="winner_id" value="(\d+)"', r.data)
        left = int(cards[0])
        right = int(cards[1])
        pick = right
        if len(keep) == 0 or left in keep:
            pick = left
        c.post(f"/room/{code}/1v1", data={"winner_id": pick})
        picked.append(pick)


def query(sql, args=()):
    with app.app_context():
        return get_db().execute(sql, args).fetchall()


ali = make_user("ali@test.com", "ali")
bala = make_user("bala@test.com", "bala")

# logged out ppl get sent to login, and login remembers the room
r = app.test_client().get("/room/ABC123")
assert r.headers["Location"] == "/auth/login?next=/room/ABC123"

# ali makes a halal room
r = ali.post("/room/new", data={"halal": "on", "budget": ""})
code = r.headers["Location"].split("/")[-1]
assert len(code) == 6

# bala joins with the code box, lowercase + spaces still works
r = bala.post("/room/join", data={"code": f" {code.lower()} "}, follow_redirects=True)
assert b"bala" in r.data and b"ali" in r.data

# wrong code = message, not a crash
r = bala.post("/room/join", data={"code": "ZZZZZZ"}, follow_redirects=True)
assert b"no room with that code" in r.data

# only the host can start
r = bala.post(f"/room/{code}/start", follow_redirects=True)
assert b"only the host" in r.data

# host starts = 8 places in bracket order, all halal bc the room said so
ali.post(f"/room/{code}/start")
deck = query(
    "SELECT restaurant.* FROM room_place JOIN restaurant ON restaurant.id = room_place.restaurant_id"
    " ORDER BY position"
)
assert len(deck) == 8
from app.pick import HALAL_LABELS
deck_ids = []
for place in deck:
    assert place["id"] not in deck_ids, "no place twice in the deck"
    deck_ids.append(place["id"])
    assert place["halal_status"] in HALAL_LABELS

# the same duel saved twice (2 taps at the same time) only counts once
with app.app_context():
    db = get_db()
    for i in range(2):
        db.execute(
            "INSERT OR IGNORE INTO duel (room_id, round, user_id, winner_id, loser_id)"
            " VALUES (1, 1, 1, ?, ?)", (deck[0]["id"], deck[1]["id"]))
    assert db.execute("SELECT count(*) FROM duel").fetchone()[0] == 1
    db.execute("DELETE FROM duel")
    db.commit()

# a bracket of 8 = 7 taps. ali always picks the left one so deck[0] wins
picked = play_bracket(ali, code, set())
assert len(picked) == 7 and picked[-1] == deck[0]["id"]
r = bala.get(f"/room/{code}")
assert b"1 / 2 done" in r.data, "live progress"

# tapping a place thats not in ur duel doesnt count
r = bala.get(f"/room/{code}/1v1")
bala.post(f"/room/{code}/1v1", data={"winner_id": 99999})
assert query("SELECT count(*) FROM duel WHERE user_id = 2")[0][0] == 0

# bala picks the right one every time except when deck[0] shows up
picked = play_bracket(bala, code, {deck[0]["id"]})
assert picked[:4] == [deck[0]["id"], deck[3]["id"], deck[5]["id"], deck[7]["id"]]
assert picked[-1] == deck[0]["id"]
assert query("SELECT count(*) FROM duel")[0][0] == 14
for member in query("SELECT * FROM room_member"):
    assert member["done"]

# elo: deck[0] won 6 duels so its above 1000 for everyone and personal
# (no group elo anymore, lees bracket only does those 2)
fav = deck[0]["id"]
assert query("SELECT rating FROM restaurant_rating WHERE restaurant_id = ?", (fav,))[0][0] > 1050
assert query("SELECT rating FROM personal_rating WHERE user_id = 1 AND restaurant_id = ?", (fav,))[0][0] > 1000

# done ppl cant play again (would count the elo twice)
assert ali.get(f"/room/{code}/1v1").status_code == 302

# only the host can end it, then everyone sees the same winner
bala.post(f"/room/{code}/finish")
assert query("SELECT status FROM room")[0][0] == "swiping"
ali.post(f"/room/{code}/finish")
r = bala.get(f"/room/{code}", follow_redirects=True)
assert b"picked" in r.data
assert f"<h1>{escape(deck[0]['name'])}</h1>".encode() in r.data
assert b"ali" in r.data and b"bala" in r.data, "everyones own pick shows"

# play again = same room, round 2, everyone not done anymore
r = ali.post(f"/room/{code}/again", follow_redirects=True)
assert b"round 2" in r.data
assert query("SELECT round, status FROM room")[0][:] == (2, "waiting")
for member in query("SELECT * FROM room_member"):
    assert not member["done"]
ali.post(f"/room/{code}/start")
assert query("SELECT count(*) FROM room_place WHERE round = 2")[0][0] == 8
# the fav from round 1 has the best elo for both of them, so its in the
# top 4 and always makes it into round 2 (spots get shuffled now, so not
# checking which spot)
round2 = []
for row in query("SELECT restaurant_id FROM room_place WHERE round = 2"):
    round2.append(row["restaurant_id"])
assert fav in round2

# named rooms show up in ur rooms
ali.post("/room/new", data={"name": "the boys"})
assert b"the boys" in ali.get("/room/").data

# leaving: bala leaves = gone from the room and from her rooms list
code3 = ali.post("/room/new", data={"name": "leave test"}).headers["Location"].split("/")[-1]
bala.post(f"/room/{code3}/join")
r = bala.post(f"/room/{code3}/leave", follow_redirects=True)
assert b"u left leave test" in r.data
assert query("SELECT count(*) FROM room_member WHERE room_id = (SELECT id FROM room WHERE code = ?)", (code3,))[0][0] == 1
# host leaves = the next person becomes host
bala.post(f"/room/{code3}/join")
ali.post(f"/room/{code3}/leave")
bala_id = query("SELECT id FROM user WHERE email = 'bala@test.com'")[0][0]
assert query("SELECT host_id FROM room WHERE code = ?", (code3,))[0][0] == bala_id

# time limit: made up numbers = no limit, a real one gets saved
code4 = ali.post("/room/new", data={"time_limit": "999"}).headers["Location"].split("/")[-1]
assert query("SELECT time_limit FROM room WHERE code = ?", (code4,))[0][0] is None
code4 = ali.post("/room/new", data={"time_limit": "10"}).headers["Location"].split("/")[-1]
assert b"10 min limit" in ali.get(f"/room/{code4}").data
bala.post(f"/room/{code4}/join")
# start = the timer starts and counts down
r = ali.post(f"/room/{code4}/start", follow_redirects=True)
assert b"time left to vote" in r.data and (b"10:00" in r.data or b"9:59" in r.data)
assert query("SELECT closes_at FROM room WHERE code = ?", (code4,))[0][0] is not None
# ali does 1 duel then time runs out (pretend by moving closes_at back)
r = ali.get(f"/room/{code4}/1v1")
left = int(re.findall(rb'name="winner_id" value="(\d+)"', r.data)[0])
ali.post(f"/room/{code4}/1v1", data={"winner_id": left})
with app.app_context():
    get_db().execute("UPDATE room SET closes_at = datetime('now', '-1 minutes') WHERE code = ?", (code4,))
    get_db().commit()
# opening the lobby after = room closes, goes to results, nobody can play more
r = bala.get(f"/room/{code4}", follow_redirects=True)
assert b"times up" in r.data and b"picked" in r.data
assert query("SELECT status FROM room WHERE code = ?", (code4,))[0][0] == "done"
assert bala.get(f"/room/{code4}/1v1").status_code == 302
# play again = timer starts fresh next round
ali.post(f"/room/{code4}/again")
assert query("SELECT closes_at FROM room WHERE code = ?", (code4,))[0][0] is None

# smart pick for us in a new room gives 2 cards
code2 = ali.post("/room/new", data={}).headers["Location"].split("/")[-1]
r = ali.post(f"/room/{code2}/smartpick")
assert r.data.count(b"tap to pick") == 2

os.unlink(db_path)
print("group room works: make, join, bracket, elo, results, time limit, smart pick")
