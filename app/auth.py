import functools
from datetime import date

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
            session["login_date"] = str(date.today())  # e.g. "2026-12-03", so login only lasts today
            # opened a room link while logged out? go back to the room after.
            # only paths on our own site tho (one / at the start, no \) or
            # someone could make a login link that sends u to a scam site
            next_page = request.args.get("next", "")
            safe = next_page.startswith("/") and not next_page.startswith("//")
            if safe and "\\" not in next_page:
                return redirect(next_page)
            # normal login go dashboard, not back to the landing page
            return redirect(url_for("dashboard"))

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
            # remember where u were going so login can send u back there
            return redirect(url_for("auth.login", next=request.path))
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


@bp.route("/forgot", methods=("GET", "POST"))
def forgot():
    if request.method == "POST":
        email = request.form["email"]
        user = get_db().execute(
            "SELECT * FROM user WHERE email = ?", (email,)
        ).fetchone()

        if user is not None:
            # how the link only works once: the token holds the last bit of
            # the current password hash. new password = new hash = the old
            # link stops matching. only the end of the hash goes in bc the
            # token isnt secret, anyone can decode it, its just signed
            token = get_serializer().dumps(
                [user["id"], user["password_hash"][-10:]], salt="reset"
            )
            link = url_for("auth.reset", token=token, _external=True)
            send_mail(
                email,
                "reset ur makan mana password",
                f"click this to pick a new password:\n{link}\n\n"
                "link only works for 1 hour. didnt ask for this? just ignore it",
            )

        # same message whether the email exists or not. otherwise anyone
        # could type emails in here to check who has an account
        flash("if that email has an account, we sent a reset link")
        return redirect(url_for("auth.login"))

    return render_template("auth/forgot.html")


@bp.route("/reset/<token>", methods=("GET", "POST"))
def reset(token):
    try:
        user_id, hash_end = get_serializer().loads(token, salt="reset", max_age=60 * 60)
    except SignatureExpired:
        flash("that link expired, they only last 1 hour. get a new one")
        return redirect(url_for("auth.forgot"))
    except BadSignature:
        flash("that link is broken or fake")
        return redirect(url_for("auth.forgot"))

    db = get_db()
    user = db.execute("SELECT * FROM user WHERE id = ?", (user_id,)).fetchone()

    # hash doesnt match anymore = password already got changed with this link
    if user is None or user["password_hash"][-10:] != hash_end:
        flash("that link was already used. get a new one")
        return redirect(url_for("auth.forgot"))

    if request.method == "POST":
        password = request.form["password"]

        if not password:
            flash("Password is required.")
        else:
            db.execute(
                "UPDATE user SET password_hash = ? WHERE id = ?",
                (generate_password_hash(password), user_id),
            )
            db.commit()
            flash("password changed, log in with the new one")
            return redirect(url_for("auth.login"))

    return render_template("auth/reset.html")
