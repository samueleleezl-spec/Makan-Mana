from flask import Blueprint, flash, redirect, render_template, url_for

from .auth import login_required
from .db import get_db

bp = Blueprint("decide", __name__, url_prefix="/decide")


@bp.route("/")
@login_required
def form():
    # budget options come straight from soons restaurant data so they
    # always match what the restaurants actually say
    prices = get_db().execute(
        "SELECT DISTINCT price FROM restaurant WHERE price IS NOT NULL ORDER BY price"
    ).fetchall()
    return render_template("decide/form.html", prices=prices)


@bp.route("/pick", methods=("POST",))
@login_required
def pick():
    flash("the picking part isnt built yet")
    return redirect(url_for("decide.form"))
