"""quick check that smart pick + the decide for me pages work.
run it with: python test_pick.py

same style as test_auth.py, just asserts
"""
import os
import random
import tempfile

from app import create_app
from app.db import get_db, init_db
from app.pick import count_tickets, smart_pick
from app.ratings import get_personal_ratings, get_ratings

# --- part 1: smart_pick on its own, with made up places ---
# plain dicts work bc smart_pick only does place["id"] etc, same as db rows
places = [
    {"id": 1, "halal_status": "Halal", "price": "RM1–20"},
    {"id": 2, "halal_status": "Muslim-friendly", "price": "RM1–20"},
    {"id": 3, "halal_status": "Halal", "price": "RM20–40"},
    {"id": 4, "halal_status": "Non-halal", "price": "RM1–20"},
    {"id": 5, "halal_status": "Not confirmed", "price": "RM20–40"},
]

def get_ids(picks):
    """just the ids, so they are easy to compare"""
    ids = []
    for place in picks:
        ids.append(place["id"])
    return ids


def count_shown(recent_ids, ratings):
    """does smart_pick 5000 times and counts how often each place shows up"""
    counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    for i in range(5000):
        for place in smart_pick(places, recent_ids=recent_ids, ratings=ratings):
            counts[place["id"]] += 1
    return counts


for i in range(200):  # its random so try it a bunch of times
    picks = smart_pick(places)
    assert len(picks) == 2, "should give 2 places"
    assert picks[0]["id"] != picks[1]["id"], "never the same place twice"
    assert picks[0]["price"] == picks[1]["price"], "2nd one should be same price range"

    for p in smart_pick(places, halal_only=True):
        assert p["id"] in (1, 2, 3), "halal only shouldnt give non halal or not confirmed"

    for p in smart_pick(places, budget="RM20–40"):
        assert p["price"] == "RM20–40", "budget filter should work"

    # skip the 2 u just saw
    for p in smart_pick(places, skip_ids=[1, 2]):
        assert p["id"] not in (1, 2), "show me 2 others shouldnt repeat"

# only 2 halal rm1-20 places, skipping them would leave 0, so u get them back
picks = smart_pick(places, True, "RM1–20", skip_ids=[1, 2])
assert sorted(get_ids(picks)) == [1, 2]

# only 1 match = 1 place, no match = nothing
assert len(smart_pick(places, halal_only=True, budget="RM20–40")) == 1
assert smart_pick(places, budget="RM999") == []

# recent picks come up way less (2 tickets vs 10). seed = same "random" every
# run so this cant fail by bad luck
random.seed(1)
counts = count_shown([1], {})
assert counts[1] < counts[2] / 2, f"recent place should show up way less: {counts}"

# tickets = 20 x the chance of beating a 1000 place, recent = 5x less, never
# under 1 and never over 20
assert count_tickets(places[0], [], {1: 800}) == 5
assert count_tickets(places[0], [], {1: 1000}) == 10
assert count_tickets(places[0], [], {1: 1200}) == 15
assert count_tickets(places[0], [], {1: 3000}) == 20
assert count_tickets(places[0], [1], {1: 1200}) == 3
assert count_tickets(places[0], [1], {1: 800}) == 1

# better elo = more tickets = shows up more. 1400 should beat a normal 1000
counts = count_shown([], {2: 1400})
assert counts[2] > counts[1] * 1.2, f"high elo place should show up more: {counts}"


# --- part 2: the actual pages, with soons real restaurants ---
fd, db_path = tempfile.mkstemp(suffix=".sqlite")
os.close(fd)

app = create_app()
app.config["DATABASE"] = db_path
app.config["MAIL_DIR"] = tempfile.mkdtemp()  # signing up sends a fake email
app.config["MAIL_USERNAME"] = None  # never send real emails from the test
app.config["TESTING"] = True
with app.app_context():
    init_db()
    with app.open_resource("restaurants.sql") as f:
        get_db().executescript(f.read().decode("utf8"))
    with app.open_resource("rooms.sql") as f:  # my tables (elo ratings)
        get_db().executescript(f.read().decode("utf8"))

c = app.test_client()

# logged out ppl get bounced to login
assert c.get("/decide/").status_code == 302

c.post("/auth/register", data={"email": "zarif@test.com", "display_name": "zarif", "password": "abc123"})
c.post("/auth/login", data={"email": "zarif@test.com", "password": "abc123"})

# the form loads and has the budget options from the db
r = c.get("/decide/")
assert b"Pick for me" in r.data and "RM1–20".encode() in r.data

# pressing pick gives the 2 cards
r = c.post("/decide/pick", data={"budget": ""})
assert r.data.count(b"tap to pick") == 2, "should show 2 places"

# a budget nothing has = back to the form with a message
r = c.post("/decide/pick", data={"budget": "RM999"}, follow_redirects=True)
assert b"nothing matches" in r.data

# choosing a place shows it and remembers it, newest first, max 5
for place_id in [1, 2, 3, 4, 5, 6]:
    r = c.post("/decide/choose", data={"place_id": place_id})
    assert b"no more arguing" in r.data
with c.session_transaction() as s:
    assert s["recent"] == [6, 5, 4, 3, 2], s["recent"]

# picking 7 over 8 = 7 wins an elo match. both start at 1000
c.post("/decide/choose", data={"place_id": 7, "other_id": 8})
with app.app_context():
    assert get_ratings() == {7: 1016, 8: 984}
    assert get_personal_ratings(1) == {7: 1016, 8: 984}, "personal elo too"
with c.session_transaction() as s:
    s["recent"] = [6, 5, 4, 3, 2]  # put it back for the checks below

# decide for me adds everyones elo + mine. everyone loves 9 but i hate it, so
# 1300 + 800 - 1000 = 1100. 10 i never rated so its just everyones score
with app.app_context():
    db = get_db()
    user_id = db.execute("SELECT id FROM user WHERE email = 'zarif@test.com'").fetchone()["id"]
    db.execute("INSERT INTO restaurant_rating VALUES (9, 1300), (10, 1100)")
    db.execute("INSERT INTO personal_rating VALUES (?, 9, 800)", (user_id,))
    db.commit()
from app import decide
seen = {}
real_smart_pick = decide.smart_pick


def spy(places, halal_only, budget, skip_ids, recent_ids, ratings):
    """does the same as smart_pick, but writes down the ratings it got"""
    seen.update(ratings)
    return real_smart_pick(places, halal_only, budget, skip_ids, recent_ids, ratings)


decide.smart_pick = spy
c.post("/decide/pick", data={"budget": ""})
decide.smart_pick = real_smart_pick
assert seen[9] == 1100, "both ratings should count"
assert seen[10] == 1100, "never rated = use everyones"

# junk place id doesnt crash and doesnt get saved
r = c.post("/decide/choose", data={"place_id": "lol"}, follow_redirects=True)
assert b"couldnt find that place" in r.data
with c.session_transaction() as s:
    assert s["recent"] == [6, 5, 4, 3, 2]

os.unlink(db_path)
print("smart pick + decide pages all work")
