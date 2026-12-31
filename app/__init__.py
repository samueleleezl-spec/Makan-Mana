import os
import random
from datetime import datetime, timedelta, timezone

from flask import Flask, g, render_template, request, session, url_for

from .foods import FOODS, food_photo, get_food

# Malaysia is 8 hours ahead of UTC
MALAYSIA_TIME = timezone(timedelta(hours=8))


def is_open(open_time, close_time):
    """True = open now, False = closed now, None = we don't know the times."""
    if not open_time or not close_time:
        return None

    now = datetime.now(MALAYSIA_TIME).strftime("%H:%M") 

    if open_time < close_time:
        # normal operating hours 
        return open_time <= now < close_time
    else:
        # closes after midnight
        return now >= open_time or now < close_time


def create_app():
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY="dev",  # only good enough for running it on ur own laptop
        DATABASE=os.path.join(app.instance_path, "makanmana.sqlite"),
        # where the fake emails go (see mail.py). the test points this
        # somewhere else so it doesnt fill up the real folder
        MAIL_DIR=os.path.join(os.path.dirname(app.root_path), "logs", "mail"),
    )

    # the real secret key goes in instance/config.py. git ignores instance/ so
    # it never ends up on github. no file = it just keeps using "dev"
    # this matters now bc the email links get signed with this key
    app.config.from_pyfile("config.py", silent=True)

    os.makedirs(app.instance_path, exist_ok=True)

    from . import db
    db.init_app(app)

    from . import auth
    app.register_blueprint(auth.bp)

    from . import sync
    app.register_blueprint(sync.bp)

    from . import admin
    app.register_blueprint(admin.bp)

    from . import add
    app.register_blueprint(add.bp)

    from . import decide
    app.register_blueprint(decide.bp)

    from . import rooms
    app.register_blueprint(rooms.bp)

    # soons halal labels that count as halal, every template can use it
    from .pick import HALAL_LABELS
    app.jinja_env.globals["halal_labels"] = HALAL_LABELS

    @app.template_global()
    def photo(place):
        """the pic for a place, or None if nobody added one yet.
        pics r in app/static/places (see the README in there).
        template_global = every template can use photo(place)"""
        # the normal id is different on every laptop after a sync, but the
        # osm_id is always the same. so use that, only our own 20 places dont
        # have it. "way/123" = way-123.jpg bc a file name cant have a /
        name = place["osm_id"] or str(place["id"])
        filename = f"places/{name.replace('/', '-')}.jpg"
        if os.path.exists(os.path.join(app.static_folder, filename)):
            return url_for("static", filename=filename)
        return None

    @app.after_request
    def dont_keep_copy(response):
        """logged in pages: tell the browser dont keep a copy (no-store).
        if not, after log out ppl can press the back button n see ur profile.
        static = pics n css, nothing secret so the browser can keep those"""
        if g.get("user") and request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.cli.command("init-rooms")
    def init_rooms():
        """makes my tables (ratings + rooms). doesnt touch users or
        restaurants. run: flask --app run init-rooms"""
        with app.open_resource("rooms.sql") as f:
            db.get_db().executescript(f.read().decode("utf8"))
        # IF NOT EXISTS skips tables u already have, so rooms made before
        # the time limit was a thing dont get the new columns. add them
        columns = [row["name"] for row in db.get_db().execute("PRAGMA table_info(room)")]
        for column, kind in (("time_limit", "INTEGER"), ("closes_at", "TEXT")):
            if column not in columns:
                db.get_db().execute(f"ALTER TABLE room ADD COLUMN {column} {kind}")
        print("ratings + rooms tables ready")

    @app.route("/")
    def home():
        # open the landing page = log out. so every time ppl open the site
        # they must type email n password again, wont auto login
        session.clear()

        restaurants = db.get_db().execute(
            "SELECT * FROM restaurant ORDER BY id"
        ).fetchall()

        # number for the landing page: how many places open now
        open_count = 0
        for r in restaurants:
            if is_open(r["open_time"], r["close_time"]) == True:
                open_count += 1

        # user click a food photo = ?food=cafe in the url, so only keep the
        # cafes. no food or a weird one = keep everything
        total = len(restaurants)
        food = request.args.get("food", "")
        if food in [f["key"] for f in FOODS]:
            restaurants = [r for r in restaurants if get_food(r)["key"] == food]
        else:
            food = ""

        return render_template("home.html", restaurants=restaurants, is_open=is_open,
                               foods=FOODS, food_photo=food_photo, food=food,
                               open_count=open_count, total=total)

    from .auth import login_required
    from .rankings import get_global_rankings, get_personal_rankings
    from .ratings import get_ratings

    @app.route("/dashboard")
    @login_required
    def dashboard():
        # ok so this is the page u land on after login
        restaurants = db.get_db().execute(
            "SELECT * FROM restaurant ORDER BY name COLLATE NOCASE"
        ).fetchall()

        # split into 2 lists: open right now, n the rest (closed or dont know the time)
        open_now = []
        others = []
        for r in restaurants:
            if is_open(r["open_time"], r["close_time"]) == True:
                open_now.append(r)
            else:
                others.append(r)

        # mix the order, so every refresh show different open places first
        random.shuffle(open_now)

        # top 5 highest elo, the places nobody vote yet wont show up here
        top_rated = db.get_db().execute(
            "SELECT restaurant.name, restaurant_rating.rating"
            " FROM restaurant_rating"
            " JOIN restaurant ON restaurant.id = restaurant_rating.restaurant_id"
            " ORDER BY restaurant_rating.rating DESC LIMIT 5"
        ).fetchall()

        # numbers for the 3 colour boxes at the top
        halal_count = 0
        for r in restaurants:
            if r["halal_status"] in HALAL_LABELS:
                halal_count += 1
        today = datetime.now(MALAYSIA_TIME).strftime("%A, %d %B")

        return render_template("dashboard.html", places=open_now + others, is_open=is_open,
                               open_count=len(open_now), top_rated=top_rated,
                               food_photo=food_photo,
                               total=len(restaurants), halal_count=halal_count, today=today)

    # 1 page for 1 restaurant. /restaurant/5 = the one with id 5
    @app.route("/restaurant/<int:place_id>")
    @login_required
    def restaurant(place_id):
        r = db.get_db().execute(
            "SELECT * FROM restaurant WHERE id = ?", (place_id,)
        ).fetchone()
        if r is None:
            return "No restaurant with that id", 404

        return render_template("restaurant.html", r=r, food_photo=food_photo,
                               open=is_open(r["open_time"], r["close_time"]),
                               score=get_ratings().get(place_id), page="dashboard")

    @app.route("/rankings")
    @login_required
    def rankings():
        # the lists come from rankings.py
        return render_template("rankings.html",
                               ranking=get_global_rankings(),
                               personal=get_personal_rankings(g.user["id"]))

    return app
