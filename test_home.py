"""checks the landing page: food types, the food filter, more n less.
run it with: python test_home.py
"""
import os
import re
import tempfile

from app import create_app
from app.db import get_db, init_db
from app.foods import FOODS, get_food

# the words get matched in order, these r the ones that can go wrong
assert get_food({"cuisine": "Mamak"})["key"] == "malay"
assert get_food({"cuisine": "Steak house"})["key"] == "western", "s-tea-k is not a cafe"
assert get_food({"cuisine": "Tea, coffee shop"})["key"] == "cafe"
assert get_food({"cuisine": None})["key"] == "other"

fd, db_path = tempfile.mkstemp(suffix=".sqlite")
os.close(fd)
app = create_app()
app.config["DATABASE"] = db_path
app.config["TESTING"] = True
with app.app_context():
    init_db()
    with app.open_resource("restaurants.sql") as f:
        get_db().executescript(f.read().decode("utf8"))
    places = get_db().execute("SELECT * FROM restaurant").fetchall()

c = app.test_client()


def cards(url):
    # how many restaurant cards on the page
    r = c.get(url)
    assert r.status_code == 200
    return r.data.count(b'class="spot"')


assert cards("/") == 8
assert cards("/?show=20") == 20
assert cards("/?show=lol") == 8, "junk should go back to 8"
assert cards("/?food=lol&show=999") == len(places), "weird food = show all"

# every type only shows its own places, n all 6 together = everything
found = 0
for food in FOODS:
    for name in food["photos"]:
        assert c.get(f"/static/food/{name}").status_code == 200, f"{name} is missing"
    amount = sum(1 for p in places if get_food(p)["key"] == food["key"])
    assert cards(f"/?food={food['key']}&show=999") == amount
    found += amount
assert found == len(places)

# every place got its own pic, n no 2 places use the same one
pics = set()
for p in places:
    name = (p["osm_id"] or str(p["id"])).replace("/", "-")
    r = c.get(f"/static/places/{name}.jpg")
    assert r.status_code == 200, f"no pic for {p['name']}: {name}.jpg"
    assert r.data not in pics, f"{p['name']} uses a repeated pic"
    pics.add(r.data)

# rankings: 5 different pics n all of them load
ranks = re.findall(r'<img src="([^"]+)"', c.get("/").data.decode().split('class="ranks"')[1])
assert len(set(ranks)) == 5
for src in ranks:
    assert c.get(src).status_code == 200, f"no pic: {src}"

os.remove(db_path)
print("landing page works: food types, filter, more n less, pics")
