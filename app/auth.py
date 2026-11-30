import functools

from flask import (
    Blueprint, current_app, flash, g, redirect, render_template, request,
    session, url_for
)
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db
from .mail import send_mail

bp = Blueprint("auth", __name__, url_prefix="/auth")


def get_serializer():
    # this is what makes the tokens in the email links. it signs them with the
    # secret key so nobody can make their own link for someone elses account
    return URLSafeTimedSerializer(current_app.secret_key)


def send_verify_email(user_id, email):
    token = get_serializer().dumps(user_id, salt="verify")
    link = url_for("auth.verify", token=token, _external=True)
    send_mail(
        email,
        "verify ur makan mana account",
        f"click this to verify ur email:\n{link}\n\nlink only works for 24 hours",
    )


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
                cursor = db.execute(
                    "INSERT INTO user (email, display_name, password_hash) VALUES (?, ?, ?)",
                    (email, name, generate_password_hash(password)),
                )
                db.commit()
            except db.IntegrityError:
                error = f"{email} is already registered."
            else:
                # lastrowid = the id sqlite just gave the new user
                send_verify_email(cursor.lastrowid, email)
                flash("account made! check ur email for the verify link")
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
            return redirect(url_for("home"))

        flash(error)

    return render_template("auth/login.html")


@bp.before_app_request
def load_logged_in_user():
    # runs before EVERY request. grabs the id out the cookie and loads the row
    # so templates can just do g.user instead of me querying in every view
    user_id = session.get("user_id")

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
    # the token has the user id inside it. cant just do /verify/5 bc then
    # anyone could type /verify/1 and verify someone elses account
    try:
        user_id = get_serializer().loads(token, salt="verify", max_age=60 * 60 * 24)
    except SignatureExpired:
        # this one HAS to be caught first. expired is a type of BadSignature,
        # so if BadSignature went first it would catch both
        flash("that link expired, they only last 24 hours. log in and get a new one")
        return redirect(url_for("auth.login"))
    except BadSignature:
        flash("that link is broken or fake")
        return redirect(url_for("auth.login"))

    db = get_db()
    db.execute("UPDATE user SET is_verified = 1 WHERE id = ?", (user_id,))
    db.commit()
    flash("email verified, ur good")
    # already logged in = no point showing the login page
    if g.user:
        return redirect(url_for("auth.me"))
    return redirect(url_for("auth.login"))


@bp.route("/resend", methods=("POST",))
@login_required
def resend():
    # for when the first link expired or got lost
    if not g.user["is_verified"]:
        send_verify_email(g.user["id"], g.user["email"])
        flash("sent a new verify link")
    return redirect(url_for("auth.me"))


# ---------------------------------------------------------------------------
# TODO: password reset. not done yet.
#   - how do i stop the same link being used twice?? if its just
#     signed it works forever until it expires. ask in the gc
# ---------------------------------------------------------------------------


@bp.route("/forgot", methods=("GET", "POST"))
def forgot():
    if request.method == "POST":
        flash("password reset isnt built yet sorry")
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot.html")
