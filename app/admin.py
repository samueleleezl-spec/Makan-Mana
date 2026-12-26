"""admin pages: see all the restaurants, edit one, add a new one.
admin = the email that got make-admin (see db.py), same as the sync page"""
import re

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from .auth import login_required
from .db import get_db

bp = Blueprint("admin", __name__, url_prefix="/admin")

# must type exactly like this, the budget filter n halal filter check for these words
PRICES = ["RM1–20", "RM20–40", "RM40–100"]
HALAL = ["Halal", "Muslim-friendly", "Non-halal"]

# 00:00 until 23:59
TIME = r"([01][0-9]|2[0-3]):[0-5][0-9]"


# this run before EVERY page in this file, so cannot forget to check on one of them
@bp.before_request
@login_required
def admin_only():
    if not g.user["is_admin"]:
        return "Not allowed", 403


def read_form():
    """take what the admin typed. strip = remove extra spaces, empty = None"""
    place = {}
    for key in ("name", "cuisine", "price", "halal_status", "opening_hours",
                "open_time", "close_time", "map_link"):
        place[key] = request.form.get(key, "").strip() or None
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
    if not (place["map_link"] or "").startswith(("https://", "http://")):
        return "The map link must start with https://"

    open_time, close_time = place["open_time"], place["close_time"]
    if not open_time and not close_time:
        return None  # dont know the time, thats fine
    if not re.fullmatch(TIME, open_time or ""):
        return "Opening time must look like 08:00, or leave both times empty."
    # 24:00 is ok for closing, thats how we write 24 hours (00:00 to 24:00)
    if close_time != "24:00" and not re.fullmatch(TIME, close_time or ""):
        return "Closing time must look like 22:00, or leave both times empty."
    return None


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
