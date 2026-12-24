"""smart pick = how the app picks 2 places for u to choose between.
decide for me uses it, and the smart pick button in the group rooms too.

way 3, close fight. the 2 places have almost the same elo:
  - throw out places that dont match ur filters (halal / budget)
  - 1st = a raffle. every 200 elo = 10x more tickets, so 800 = 1,
    1000 = 10, 1200 = 100. places u picked recently get 5x less
  - 2nd = the one with the closest elo to the 1st, same price range. a
    close fight is a real choice and tells the elo the most
  - "show me 2 others" skips the 2 u just saw
"""
import random

from .elo import STARTING_RATING

# soons halal labels that count when u tick "halal only". he uses fixed
# values now: "Halal", "Muslim-friendly" or "Non-halal". same as the green
# halal tag on his home page
HALAL_LABELS = {"Halal", "Muslim-friendly"}


def get_elo(place, ratings):
    # not rated yet = 1000
    return ratings.get(place["id"], STARTING_RATING)


def count_tickets(place, recent_ids, ratings):
    # every 200 elo = 10x more tickets. 800 = 1, 1000 = 10, 1200 = 100
    difference = get_elo(place, ratings) - STARTING_RATING
    tickets = round(10 * 10 ** (difference / 200))
    if place["id"] in recent_ids:
        tickets = tickets // 5
    if tickets < 1:
        tickets = 1  # everyone keeps at least 1 ticket
    return tickets


def draw(places, recent_ids, ratings):
    """the raffle. gives back 1 place"""
    tickets = []
    for place in places:
        tickets.append(count_tickets(place, recent_ids, ratings))
    # random.choices does the raffle for us. weights = how many tickets
    # each place has. it gives back a list, [0] takes the 1 winner out
    winners = random.choices(places, weights=tickets)
    return winners[0]


def closest_elo(places, first, ratings):
    """the place whose elo is the closest to the 1st place"""
    closest = places[0]
    smallest_gap = abs(get_elo(closest, ratings) - get_elo(first, ratings))
    for place in places:
        gap = abs(get_elo(place, ratings) - get_elo(first, ratings))
        if gap < smallest_gap:
            closest = place
            smallest_gap = gap
    return closest


def matches(place, halal_only, budget):
    if halal_only and place["halal_status"] not in HALAL_LABELS:
        return False
    if budget and place["price"] != budget:
        return False
    return True


def remove_ids(places, ids):
    """the same places but without the ones in ids"""
    left = []
    for place in places:
        if place["id"] not in ids:
            left.append(place)
    return left


def same_price(places, price):
    """only the places with this price"""
    same = []
    for place in places:
        if place["price"] == price:
            same.append(place)
    return same


def smart_pick(places, halal_only=False, budget=None, skip_ids=(), recent_ids=(),
               ratings=None):
    """gives back 2 places (or 1, or none if nothing matches).
    skip_ids = ids of the 2 u just saw, for the "show me 2 others" button
    recent_ids = ids of the places u picked lately, they get less tickets
    ratings = {restaurant id: elo}, missing ones count as 1000"""
    if ratings is None:
        ratings = {}

    # only keep the places that match the filters
    pool = []
    for place in places:
        if matches(place, halal_only, budget):
            pool.append(place)

    # leave out the ones u just saw, but only if theres still at least 2
    # left after. otherwise just show what we got instead of nothing
    fresh = remove_ids(pool, skip_ids)
    if len(fresh) >= 2:
        pool = fresh

    if len(pool) == 0:
        return []

    first = draw(pool, recent_ids, ratings)

    # everyone except the 1st one, so u never get the same place twice
    others = remove_ids(pool, [first["id"]])

    # 2nd one from the same price range if we can, so its a fair fight
    # (no rm5 nasi lemak vs rm40 steak). if nothing else is in that price
    # range, just take anyone instead of showing only 1 place
    same = same_price(others, first["price"])
    if len(same) > 0:
        others = same

    if len(others) == 0:
        return [first]  # only 1 place matched ur filters

    # leave out the ones u picked lately, unless thats all there is
    rested = remove_ids(others, recent_ids)
    if len(rested) > 0:
        others = rested

    # mix them up first, so if 2 places are just as close its random
    random.shuffle(others)
    second = closest_elo(others, first, ratings)

    # mix up who goes on the left so the 1st one isnt always there
    pair = [first, second]
    random.shuffle(pair)
    return pair
