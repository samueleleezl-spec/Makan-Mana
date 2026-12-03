import functools
from datetime import date

from flask import (
    Blueprint, flash, g, redirect, render_template, request, session, url_for
)
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db

bp = Blueprint("auth", __name__, url_prefix="/auth")


@bp.route("/register", methods=("GET", "POST"))
def register():
    if request.method == "POST":
        email = request.form["email"]
        name = request.form["display_name"]
        password = request.form["password"]
        db = get_db()
        error = None

        if not email:
            error = "Email is required."
        elif not name:
            error = "Name is required."
        elif not password:
            error = "Password is required."

        if error is None:
            try:
                db.execute(
                    "INSERT INTO user (email, display_name, password_hash) VALUES (?, ?, ?)",
                    (email, name, generate_password_hash(password)),
                )
                db.commit()
            except db.IntegrityError:
                error = f"{email} is already registered."
            else:
                return redirect(url_for("auth.login"))

        flash(error)

    return render_template("auth/register.html")


@bp.route("/login", methods=("GET", "POST"))
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]
        db = get_db()
        error = None

        user = db.execute("SELECT * FROM user WHERE email = ?", (email,)).fetchone()

        if user is None:
            error = "Incorrect email."
        elif not check_password_hash(user["password_hash"], password):
            error = "Incorrect password."

        if error is None:
            # session is a cookie but flask signs it so u cant just edit it
            # and pretend to be user 1. only putting the id in, not the email
            session.clear()
            session["user_id"] = user["id"]
            session["login_date"] = str(date.today())  # e.g. "2026-12-03", so login only lasts today
            return redirect(url_for("home"))

        flash(error)

    return render_template("auth/login.html")


@bp.before_app_request
def load_logged_in_user():
    user_id = session.get("user_id")

    # logged in on a different day? log them out, so they log in again every day
    if user_id is not None and session.get("login_date") != str(date.today()):
        session.clear()
        user_id = None

    if user_id is None:
        g.user = None
    else:
        g.user = get_db().execute(
            "SELECT * FROM user WHERE id = ?", (user_id,)
        ).fetchone()


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


def login_required(view):
    """stick @login_required on a view and logged out ppl get bounced to login.
    functools.wraps keeps the original function name, without it flask gets
    confused bc every view would be called "wrapped_view" """

    @functools.wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            return redirect(url_for("auth.login"))
        return view(**kwargs)

    return wrapped_view


@bp.route("/me")
@login_required
def me():
    return render_template("auth/me.html")


@bp.route("/verify/<token>")
def verify(token):
    flash("email verify isnt built yet")
    return redirect(url_for("auth.login"))


@bp.route("/forgot", methods=("GET", "POST"))
def forgot():
    if request.method == "POST":
        flash("password reset isnt built yet sorry")
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot.html")
