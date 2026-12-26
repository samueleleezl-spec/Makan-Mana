import sqlite3

import click
from flask import current_app, g


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row  
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf8"))


@click.command("init-db")
def init_db_command():
    """wipes the db and rebuilds it. run: flask --app run init-db"""
    init_db()
    click.echo("db made fresh")


@click.command("init-restaurants")
def init_restaurants_command():
    """(re)loads the restaurant table only. run: flask --app run init-restaurants"""
    db = get_db()
    with current_app.open_resource("restaurants.sql") as f:
        db.executescript(f.read().decode("utf8"))
    click.echo("restaurants loaded")


@click.command("make-admin")
@click.argument("email")
def make_admin_command(email):
    """lets a developer use the /sync n /admin pages. run: flask --app run make-admin your@email.com"""
    db = get_db()
    changed = db.execute("UPDATE user SET is_admin = 1 WHERE email = ?", (email,)).rowcount
    db.commit()
    if changed:
        click.echo(f"{email} is now an admin")
    else:
        click.echo(f"no account with {email}, register on the site first")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    app.cli.add_command(init_restaurants_command)
    app.cli.add_command(make_admin_command)
