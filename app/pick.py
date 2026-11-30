"""smart pick = how the app picks 2 places for u to choose between.
decide for me uses it now, the group decide room will use the same thing later.

its basically a raffle:
  - throw out places that dont match ur filters (halal / budget)
  - every place left gets 10 raffle tickets, but places u picked recently
    only get 2, so they can still come up, just way less
  - draw the 1st place
  - draw the 2nd one from the same price range so its a fair fight
  - "show me 2 others" skips the 2 u just saw

still to do: better rated = more tickets, once lee saves elo in the db
"""
import random

# soons halal labels that count when u tick "halal only".
# "Not confirmed", "Non-halal" and "has a surau" (says nothing about the
# food) are left out on purpose. if soon renames a label this has to change
# too, asked him to switch to fixed values
HALAL_LABELS = {
    "Halal-certified",
    "Halal ingredients, pork-free",
    "Muslim-owned",
    "Muslim-run",
    "Muslim-run (Indian Muslim)",
    "Muslim-friendly (no pork or alcohol)",
}


NORMAL_TICKETS = 10
RECENT_TICKETS = 2


def count_tickets(place, recent_ids):
    # shortcut: no elo yet so everyone starts the same. when lee saves the
    # ratings in the db, better rated places get extra tickets right here
    if place["id"] in recent_ids:
        return RECENT_TICKETS
    return NORMAL_TICKETS


def draw(places, recent_ids):
    tickets = [count_tickets(p, recent_ids) for p in places]
    # random.choices does the raffle for us. weights = how many tickets
    # each place has. it gives back a list, [0] takes the 1 winner out
    return random.choices(places, weights=tickets)[0]


def matches(place, halal_only, budget):
    if halal_only and place["halal_status"] not in HALAL_LABELS:
        return False
    if budget and place["price"] != budget:
        return False
    return True


def smart_pick(places, halal_only=False, budget=None, skip_ids=(), recent_ids=()):
    """gives back 2 places (or 1, or none if nothing matches).
    skip_ids = ids of the 2 u just saw, for the "show me 2 others" button
    recent_ids = ids of the places u picked lately, they get less tickets"""
    pool = [p for p in places if matches(p, halal_only, budget)]

    # leave out the ones u just saw, but only if theres still at least 2
    # left after. otherwise just show what we got instead of nothing
    fresh = [p for p in pool if p["id"] not in skip_ids]
    if len(fresh) >= 2:
        pool = fresh

    if not pool:
        return []

    first = draw(pool, recent_ids)

    # everyone except the 1st one, so u never get the same place twice
    others = [p for p in pool if p["id"] != first["id"]]

    # 2nd one from the same price range if we can, so its a fair fight
    # (no rm5 nasi lemak vs rm40 steak). if nothing else is in that price
    # range, just take anyone instead of showing only 1 place
    same_price = [p for p in others if p["price"] == first["price"]]
    if same_price:
        others = same_price

    if not others:
        return [first]  # only 1 place matched ur filters

    return [first, draw(others, recent_ids)]
