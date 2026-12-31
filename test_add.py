"""checks the Add Restaurant page: search first, then the form, n no doubles.
run it with: python test_add.py
"""
import os
import tempfile

from app import create_app
from app.db import get_db, init_db

fd, db_path = tempfile.mkstemp(suffix=".sqlite")
os.close(fd)
app = create_app()
app.config["DATABASE"] = db_path  # fake db, so ur real restaurants dont get touched
app.config["MAIL_DIR"] = tempfile.mkdtemp()
app.config["MAIL_USERNAME"] = None  # never send real emails from the test
app.config["TESTING"] = True
with app.app_context():
    init_db()
    for file in ("restaurants.sql", "rooms.sql"):
        with app.open_resource(file) as f:
            get_db().executescript(f.read().decode("utf8"))

c = app.test_client()


def count(name):
    with app.app_context():
        return get_db().execute("SELECT COUNT(*) FROM restaurant WHERE name = ?", (name,)).fetchone()[0]


good = {"name": "Test Mamak", "cuisine": "Mamak", "price": "RM1–20", "halal_status": "Halal",
        "opening_hours": "24 hrs", "open_time": "00:00", "close_time": "24:00",
        "map_link": "https://maps.google.com/test"}
READY = b"You are set to go!"

# not logged in = go to the login page, n cannot save
assert "/auth/login" in c.get("/add/").headers["Location"]
assert "/auth/login" in c.get("/restaurant/1").headers["Location"]
assert "/auth/login" in c.post("/add/form", data=good).headers["Location"]
assert count("Test Mamak") == 0

# normal user can see it in the sidebar, but still cannot open the manage one
c.post("/auth/register", data={"email": "a@test.com", "display_name": "a", "password": "abc123"})
c.post("/auth/login", data={"email": "a@test.com", "password": "abc123"})
assert b'href="/add/"' in c.get("/dashboard").data
assert c.get("/admin/").status_code == 403

# dashboard box show every restaurant, not only the open ones
with app.app_context():
    total = get_db().execute("SELECT COUNT(*) FROM restaurant").fetchone()[0]
assert c.get("/dashboard").data.count(b'class="spot-card"') == total

# every restaurant got its own page, n a fake id dont crash
with app.app_context():
    places = get_db().execute("SELECT id FROM restaurant").fetchall()
for place in places:
    page = c.get(f"/restaurant/{place['id']}")
    assert page.status_code == 200 and b"Open in Google Maps" in page.data, place["id"]
assert c.get("/restaurant/99999").status_code == 404

# nothing typed yet = no button
assert READY not in c.get("/add/").data
assert b"Wou Wou" in c.get("/add/").data

# already here = no button. small letters, no ' n extra space also can find
for word in ("ZUS Coffee", "zuscoffee", "mcdonalds", " 10GRAM "):
    page = c.get("/add/", query_string={"search": word}).data
    assert b"We already have it!" in page and READY not in page, word

# only symbols = ask for a real name, dont show every restaurant
page = c.get("/add/?search=!!!").data
assert b"Please type a real name." in page
assert b"We already have it!" not in page and READY not in page
assert b"Please type a real name." in c.post("/add/form", data={**good, "name": "!!!"}).data
assert count("!!!") == 0

# not here = the button, n the form already got the name
assert READY in c.get("/add/?search=Test Mamak").data
assert b'value="Test Mamak"' in c.get("/add/form?name=Test Mamak").data

# wrong stuff = not saved
for wrong in ({"map_link": "javascript:alert(1)"}, {"halal_status": ""}, {"open_time": "8am"}):
    assert c.post("/add/form", data={**good, **wrong}).status_code == 200
assert count("Test Mamak") == 0

# save, then it cannot be added 2 times
assert c.post("/add/form", data=good).status_code == 302
assert b"Test Mamak added" in c.get("/add/").data
assert b"already in our database" in c.post("/add/form", data={**good, "name": "test mamak"}).data
assert count("Test Mamak") == 1 and count("test mamak") == 0
assert READY not in c.get("/add/?search=Test Mamak").data

# admin can see it too
with app.app_context():
    app.test_cli_runner().invoke(args=["make-admin", "a@test.com"])
assert b'href="/add/"' in c.get("/dashboard").data
page = c.get("/add/").data  # but the text is different
assert b"I know ur an admin" in page and b"Wou Wou" not in page

os.remove(db_path)
print("add restaurant works: search first, form, no doubles")
