import os
from datetime import datetime, timedelta, timezone

from flask import Flask, render_template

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
        SECRET_KEY="yujiandzarif",  #cookie key only us developer and moderator can see
        DATABASE=os.path.join(app.instance_path, "makanmana.sqlite"),
    )

    os.makedirs(app.instance_path, exist_ok=True)

    from . import db
    db.init_app(app)

    from . import auth
    app.register_blueprint(auth.bp)

    from . import sync
    app.register_blueprint(sync.bp)

    @app.route("/")
    def home():
        restaurants = db.get_db().execute(
            "SELECT * FROM restaurant ORDER BY id"
        ).fetchall()
        return render_template("home.html", restaurants=restaurants, is_open=is_open)

    return app
