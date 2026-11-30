"""smart pick = how the app picks 2 places for u to choose between.
decide for me uses it now, the group decide room will use the same thing later.

for now its the simple version:
  - throw out places that dont match ur filters (halal / budget)
  - pick 1 random place from whats left
  - pick the 2nd one from the same price range so its a fair fight

still to do: tickets (better rated = more chance), less chance for places
u ate at recently, skipping the 2 u just saw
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


def matches(place, halal_only, budget):
    if halal_only and place["halal_status"] not in HALAL_LABELS:
        return False
    if budget and place["price"] != budget:
        return False
    return True


def smart_pick(places, halal_only=False, budget=None):
    """gives back 2 places (or 1, or none if nothing matches)"""
    pool = [p for p in places if matches(p, halal_only, budget)]
    if not pool:
        return []

    first = random.choice(pool)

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

    return [first, random.choice(others)]
