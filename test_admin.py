"""checks the admin pages: who can open it, edit, add, n wrong stuff get rejected.
run it with: python test_admin.py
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


def get_place(name):
    with app.app_context():
        return get_db().execute("SELECT * FROM restaurant WHERE name = ?", (name,)).fetchone()


good = {"name": "Test Mamak", "cuisine": "Mamak", "price": "RM1–20", "halal_status": "Halal",
        "opening_hours": "24 hrs", "open_time": "00:00", "close_time": "24:00",
        "map_link": "https://maps.google.com/test"}

# not logged in = go to the login page
assert "/auth/login" in c.get("/admin/").headers["Location"]

# logged in but not admin = not allowed, for looking AND for saving
c.post("/auth/register", data={"email": "a@test.com", "display_name": "a", "password": "abc123"})
c.post("/auth/login", data={"email": "a@test.com", "password": "abc123"})
for url in ("/admin/", "/admin/edit/1"):
    assert c.get(url).status_code == 403, url
assert c.post("/admin/edit/1", data=good).status_code == 403
assert get_place("Test Mamak") is None
assert b"/admin/" not in c.get("/dashboard").data, "normal ppl should not see the link"

# make that email an admin, now can open
with app.app_context():
    app.test_cli_runner().invoke(args=["make-admin", "a@test.com"])
assert b"/admin/" in c.get("/dashboard").data
assert b"10gram" in c.get("/admin/").data

# search. small letter also can find, n weird words dont crash it
page = c.get("/admin/?search=ZUS").data
assert b"ZUS Coffee" in page and b"10gram" not in page
assert c.get("/admin/?search=zus").data.count(b"Edit</a>") == page.count(b"Edit</a>")
assert b"0 places" in c.get("/admin/?search=' OR 1=1 --").data

# admin add from the same page as normal ppl
assert b'href="/add/"' in c.get("/dashboard").data
assert c.get("/admin/add").status_code == 404, "old add page is gone"
assert c.post("/add/form", data=good).status_code == 302
place = get_place("Test Mamak")
assert place["price"] == "RM1–20" and place["close_time"] == "24:00"

# edit only change that one place. empty price n times = saved as NULL
url = f"/admin/edit/{place['id']}"
assert b"Test Mamak" in c.get(url).data
other = tuple(get_place("10gram"))
c.post(url, data={**good, "name": "New Name", "price": "", "open_time": "", "close_time": ""})
place = get_place("New Name")
assert place["price"] is None and place["open_time"] is None
assert tuple(get_place("10gram")) == other

# wrong stuff = not saved, n what u typed is still in the box
for wrong in ({"name": " "}, {"cuisine": ""}, {"halal_status": "maybe"}, {"price": "RM5"},
              {"map_link": "javascript:alert(1)"}, {"open_time": "8am"}, {"open_time": ""},
              {"close_time": "25:00"}, {"close_time": ""}, {"open_time": "24:00"}):
    r = c.post(url, data={**good, "opening_hours": "typed this", **wrong})
    assert r.status_code == 200 and b"typed this" in r.data, wrong
    assert get_place("New Name") is not None, wrong

assert c.get("/admin/edit/99999").status_code == 404

os.remove(db_path)
print("admin works: only admin can open, edit, add, wrong stuff rejected")
