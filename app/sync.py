import json
import time
import urllib.parse
import urllib.request

from flask import Blueprint, g, render_template, request

from .auth import login_required
from .db import get_db

bp = Blueprint("sync", __name__)

# OpenStreetMap is free and needs no API key
OSM_URL = "https://overpass-api.de/api/interpreter"

# "every restaurant, cafe and fast food place with a name, within 2.5km of MMU Cyberjaya"
OSM_QUERY = """
[out:json][timeout:60];
nwr["amenity"~"^(restaurant|cafe|fast_food)$"]["name"](around:2500,2.9276,101.6416);
out center tags;
"""


def get_places_from_osm():
    """Asks OpenStreetMap for the places and gives back a list of them.
    Their free server is often busy, so we try up to 3 times."""
    data = urllib.parse.urlencode({"data": OSM_QUERY}).encode()
    req = urllib.request.Request(OSM_URL, data=data, headers={"User-Agent": "MakanMana-student-project"})

    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as response:
                return json.load(response)["elements"]
        except Exception:
            if attempt == 2:
                raise  # failed 3 times, give up
            time.sleep(10)  # wait 10 seconds, then try again


def weekday_hours(text):
    """Gets the Mon-Fri open and close time out of OpenStreetMap's hours.
    'Mo-Su 09:00-19:00' gives ('09:00', '19:00').
    Anything messier (lunch break, missing days) gives (None, None)."""
    if text == "24/7":
        return "00:00", "24:00"

    # parts are split by ";" e.g. "Mo-Fr 08:30-18:30; Sa-Su 09:30-15:00"
    for part in text.split(";"):
        part = part.strip()
        for days in ("Mo-Su ", "Mo-Sa ", "Mo-Fr "):  # these all cover Monday to Friday
            if part.startswith(days):
                times = part[len(days):]  # e.g. "09:00-19:00"
                if "," in times or times.count("-") != 1:
                    return None, None  # two time slots, too messy
                open_time, close_time = times.split("-")
                return open_time.zfill(5), close_time.zfill(5)  # "9:30" becomes "09:30"

    return None, None


def save_new_places(places):
    """Adds places we don't have yet. Places already in the database are not touched."""
    db = get_db()
    added = 0
    skipped = 0

    for place in places:
        osm_id = f"{place['type']}/{place['id']}"  # e.g. "node/9592334817"

        already_have = db.execute(
            "SELECT id FROM restaurant WHERE osm_id = ?", (osm_id,)
        ).fetchone()
        if already_have:
            skipped += 1
            continue

        tags = place["tags"]

        # cuisine like "malaysian;indian" becomes "Malaysian, indian"
        # no cuisine? use the type of place instead, e.g. "Cafe"
        cuisine = tags.get("cuisine") or tags["amenity"]
        cuisine = cuisine.replace(";", ", ").replace("_", " ").capitalize()

        # safe default: only say Halal if OpenStreetMap says so
        if tags.get("diet:halal") in ("yes", "only"):
            halal = "Halal"
        else:
            halal = "Non-halal"

        open_time, close_time = weekday_hours(tags.get("opening_hours", ""))
        if open_time == "00:00" and close_time == "24:00":
            hours = "24 hrs"
        elif open_time:
            hours = f"Mon–Fri {open_time}–{close_time}"
        else:
            hours = None

        # buildings give a "center", single points give lat/lon directly
        spot = place.get("center", place)
        map_link = f"https://www.google.com/maps/search/?api=1&query={spot['lat']},{spot['lon']}"

        db.execute(
            "INSERT INTO restaurant (name, cuisine, halal_status, opening_hours, map_link, open_time, close_time, osm_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (tags["name"], cuisine, halal, hours, map_link, open_time, close_time, osm_id),
        )
        added += 1

    db.commit()
    return added, skipped


@bp.route("/sync", methods=("GET", "POST"))
@login_required
def sync():
    # only developers (is_admin = 1) can use this page
    if not g.user["is_admin"]:
        return "Not allowed", 403

    message = None
    if request.method == "POST":
        try:
            places = get_places_from_osm()
        except Exception:
            message = "Could not reach OpenStreetMap. Try again in a minute."
        else:
            added, skipped = save_new_places(places)
            message = f"Added {added} new restaurants. {skipped} were already in the database."

    return render_template("sync.html", message=message)
