"""admin pages: see all the restaurants, edit one, add a new one.
admin = the email that got make-admin (see db.py), same as the sync page"""
from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from .auth import login_required
from .db import get_db

bp = Blueprint("admin", __name__, url_prefix="/admin")

# must type exactly like this, the budget filter n halal filter check for these words
PRICES = ["RM1–20", "RM20–40", "RM40–100"]
HALAL = ["Halal", "Muslim-friendly", "Non-halal"]

# make a list of every time in a day: 00:00, 00:01, 00:02 ... 23:59
# :02 = always 2 numbers, so 8 become 08
TIMES = []
for hour in range(24):
    for minute in range(60):
        TIMES.append(f"{hour:02}:{minute:02}")


# before_request = run this first, before EVERY page in this file.
# so i only write the admin check 1 time, n cannot forget it on any page
@bp.before_request
@login_required
def admin_only():
    if not g.user["is_admin"]:
        return "Not allowed", 403


def read_form():
    """take what the admin typed n put it in a dictionary"""
    place = {}
    for key in ("name", "cuisine", "price", "halal_status", "opening_hours",
                "open_time", "close_time", "map_link"):
        typed = request.form.get(key, "").strip()  # strip = remove extra spaces
        if typed == "":
            place[key] = None  # nothing typed = save as empty
        else:
            place[key] = typed
    return place


def find_error(place):
    """gives back what is wrong, or None if everything ok"""
    if not place["name"] or not place["cuisine"]:
        return "Name and type of food are required."
    if place["halal_status"] not in HALAL:
        return "Choose a halal status."
    if place["price"] and place["price"] not in PRICES:
        return "Choose a price from the list."
    # must be a normal link. javascript: links can run bad code when ppl click it
    link = place["map_link"] or ""
    if not link.startswith("https://") and not link.startswith("http://"):
        return "The map link must start with https://"

    open_time = place["open_time"]
    close_time = place["close_time"]
    if not open_time and not close_time:
        return None  # dont know the time, thats fine
    if open_time not in TIMES:
        return "Opening time must look like 08:00, or leave both times empty."
    # 24:00 is ok for closing, thats how we write 24 hours (00:00 to 24:00)
    if close_time != "24:00" and close_time not in TIMES:
        return "Closing time must look like 22:00, or leave both times empty."
    return None


def save_new(place):
    """put a new restaurant in the database. add.py use this one too"""
    db = get_db()
    # :name = take "name" from the place dictionary
    db.execute(
        "INSERT INTO restaurant (name, cuisine, price, halal_status, opening_hours,"
        " open_time, close_time, map_link)"
        " VALUES (:name, :cuisine, :price, :halal_status, :opening_hours,"
        " :open_time, :close_time, :map_link)",
        place,
    )
    db.commit()


@bp.route("/")
def restaurants():
    # what u type in the search bar. it come from the url, like /admin/?search=zus
    search = request.args.get("search", "").strip()

    # LIKE %zus% = "zus" can be anywhere in the name, big or small letter also can.
    # nothing typed = %% = match everything, so it show all.
    # no price first, bc the new ones from sync never have a price
    places = get_db().execute(
        "SELECT * FROM restaurant WHERE name LIKE ?"
        " ORDER BY price IS NOT NULL, name COLLATE NOCASE",
        (f"%{search}%",),
    ).fetchall()
    return render_template("admin/list.html", places=places, search=search)


@bp.route("/add", methods=("GET", "POST"))
def add():
    place = {}
    if request.method == "POST":
        place = read_form()
        error = find_error(place)
        if error is None:
            save_new(place)
            flash(f"{place['name']} added")
            return redirect(url_for("admin.restaurants"))
        flash(error)

    return render_template("admin/form.html", title="Add a restaurant", place=place,
                           prices=PRICES, halal=HALAL)


@bp.route("/edit/<int:place_id>", methods=("GET", "POST"))
def edit(place_id):
    db = get_db()
    place = db.execute("SELECT * FROM restaurant WHERE id = ?", (place_id,)).fetchone()
    if place is None:
        return "No restaurant with that id", 404

    if request.method == "POST":
        place = read_form()
        error = find_error(place)
        if error is None:
            place["id"] = place_id
            db.execute(
                "UPDATE restaurant SET name = :name, cuisine = :cuisine, price = :price,"
                " halal_status = :halal_status, opening_hours = :opening_hours,"
                " open_time = :open_time, close_time = :close_time, map_link = :map_link"
                " WHERE id = :id",
                place,
            )
            db.commit()
            flash(f"{place['name']} saved")
            return redirect(url_for("admin.restaurants"))
        flash(error)

    return render_template("admin/form.html", title="Edit restaurant", place=place,
                           prices=PRICES, halal=HALAL)
