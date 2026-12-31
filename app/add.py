"""Add Restaurant page, for everybody (normal users n admin).
step 1: check if the place is already here. step 2: not here = can open the form"""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from .admin import HALAL, PRICES, find_error, read_form
from .auth import login_required
from .db import get_db

bp = Blueprint("add", __name__, url_prefix="/add")


def simple(name):
    """small letters, n only keep letters n numbers (no space, no ' or .)
    so "mcdonalds" can match "McDonald's" """
    result = ""
    for letter in name.lower():
        if letter.isalnum():
            result += letter
    return result


def find_places(typed):
    """every place that got what u typed inside its name"""
    found = []
    for place in get_db().execute("SELECT * FROM restaurant ORDER BY name"):
        if simple(typed) in simple(place["name"]):
            found.append(place)
    return found


# step 1: the search bar. what u type come from the url, like /add/?search=zus
@bp.route("/")
@login_required
def check():
    search = request.args.get("search", "").strip()
    # only symbols like !!! = nothing left to search, so dont search
    if search and simple(search) == "":
        flash("Please type a real name.")
        search = ""
    found = []
    if search:
        found = find_places(search)
    return render_template("add.html", search=search, found=found, page="add")


# step 2: same form n same rules as the edit one in admin.py
@bp.route("/form", methods=("GET", "POST"))
@login_required
def form():
    # the name they searched just now, so no need to type it again
    place = {"name": request.args.get("name", "")}

    if request.method == "POST":
        place = read_form()
        error = find_error(place)
        if error is None and simple(place["name"]) == "":
            error = "Please type a real name."
        # check again, bc they can change the name inside the form
        if error is None and find_places(place["name"]):
            error = f"{place['name']} is already in our database."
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
            flash(f"{place['name']} added. Thank you!")
            return redirect(url_for("add.check"))
        flash(error)

    return render_template("admin/form.html", title="Add a restaurant", place=place,
                           prices=PRICES, halal=HALAL, page="add", back=url_for("add.check"))
