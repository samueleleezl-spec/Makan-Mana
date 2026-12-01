import random
from Elo_Calculation.EloEngine import record_vote, get_global_rankings   # CHANGED

RESTAURANTS = [
    "McDonalds",
    "KFC",
    "Subway",
    "Pizza Hut",
    "Nasi Kandar Pelita",
]


def pick_pair():
    return random.sample(RESTAURANTS, 2)


def submit_vote(user, pair, chosen):                    
    if chosen == pair[0]:
        winner = pair[0]
        loser = pair[1]
    else:
        winner = pair[1]
        loser = pair[0]

    record_vote(user, winner, loser)

