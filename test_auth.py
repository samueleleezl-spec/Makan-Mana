"""quick check that signing up, verifying, logging in and resetting works.
run it with: python test_auth.py

not proper pytest, just asserts. good enough to catch me breaking something
"""
import os
import re
import shutil
import tempfile

from app import create_app
from app.db import get_db, init_db

fd, db_path = tempfile.mkstemp(suffix=".sqlite")
os.close(fd)
mail_dir = tempfile.mkdtemp()  # fake emails go here instead of logs/mail

app = create_app()
app.config["DATABASE"] = db_path
app.config["MAIL_DIR"] = mail_dir
# never send real emails from the test, even if ur config has the gmail stuff
app.config["MAIL_USERNAME"] = None
app.config["TESTING"] = True
with app.app_context():
    init_db()
    # home page lists soons restaurants now, so the test db needs that
    # table too or logging in crashes when it lands on home
    with app.open_resource("restaurants.sql") as f:
        get_db().executescript(f.read().decode("utf8"))
    # login goes to dashboard now n dashboard shows top rated, so need the elo table also
    with app.open_resource("rooms.sql") as f:
        get_db().executescript(f.read().decode("utf8"))

c = app.test_client()


def link_from_last_email(kind):
    # opens the newest fake email and pulls the /auth/verify/... or
    # /auth/reset/... link out of it
    newest = sorted(os.listdir(mail_dir))[-1]
    with open(os.path.join(mail_dir, newest)) as f:
        return re.search(rf"/auth/{kind}/\S+", f.read()).group()


# sign up
r = c.post("/auth/register", data={"email": "zarif@test.com", "display_name": "zarif", "password": "abc123"})
assert r.status_code == 302, "register should send you to the login page"

# cant sign up twice with the same email
r = c.post("/auth/register", data={"email": "zarif@test.com", "display_name": "zarif", "password": "abc123"})
assert b"already registered" in r.data

# signing up sends a verify email, clicking the link verifies u
r = c.get(link_from_last_email("verify"), follow_redirects=True)
assert b"email verified" in r.data
with app.app_context():
    user = get_db().execute("SELECT * FROM user WHERE email = ?", ("zarif@test.com",)).fetchone()
    assert user["is_verified"] == 1, "should be verified in the db now"

# made up verify link doesnt work
r = c.get("/auth/verify/lol", follow_redirects=True)
assert b"broken or fake" in r.data

# wrong password doesnt get in
r = c.post("/auth/login", data={"email": "zarif@test.com", "password": "wrongpw"})
assert b"Incorrect password" in r.data

# right password does
r = c.post("/auth/login", data={"email": "zarif@test.com", "password": "abc123"}, follow_redirects=True)
assert b"Log out" in r.data, "should be logged in now (nav shows Log out)"

# and /me loads
assert b"Logged in" in c.get("/auth/me").data

# browser must not keep a copy of logged in pages, or the back button shows
# them after log out. pics n css can be kept
for page in ("/auth/me", "/dashboard", "/add/"):
    assert c.get(page).headers["Cache-Control"] == "no-store", page
assert c.get("/static/style.css").headers["Cache-Control"] != "no-store"

# logged out ppl get bounced off /me
c2 = app.test_client()
assert c2.get("/auth/me").status_code == 302

# log out first, forgot password is for logged out ppl anyway
c.get("/auth/logout")

# forgot password with an email that doesnt exist says the same thing
# and doesnt send anything
emails_before = len(os.listdir(mail_dir))
r = c.post("/auth/forgot", data={"email": "nobody@test.com"}, follow_redirects=True)
assert b"if that email has an account" in r.data
assert len(os.listdir(mail_dir)) == emails_before, "shouldnt email someone who doesnt exist"

# real email gets a reset link, and the link changes the password
c.post("/auth/forgot", data={"email": "zarif@test.com"})
reset_link = link_from_last_email("reset")
r = c.post(reset_link, data={"password": "newpw456"}, follow_redirects=True)
assert b"password changed" in r.data

# old password is dead, new one works. log out first or the nav still
# shows "Log out" from before and the check below passes for nothing
c.get("/auth/logout")
r = c.post("/auth/login", data={"email": "zarif@test.com", "password": "abc123"})
assert b"Incorrect password" in r.data
r = c.post("/auth/login", data={"email": "zarif@test.com", "password": "newpw456"}, follow_redirects=True)
assert b"Log out" in r.data, "new password should log u in"

# same reset link cant be used twice
r = c.get(reset_link, follow_redirects=True)
assert b"already used" in r.data

# made up reset link doesnt work either
r = c.get("/auth/reset/lol", follow_redirects=True)
assert b"broken or fake" in r.data

os.unlink(db_path)
shutil.rmtree(mail_dir)
print("register + verify + login + logout + reset all work")
