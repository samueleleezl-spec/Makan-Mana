"""food types for the landing page (the round photos u can click).

soons data has like 50 different cuisines, too many to show. so i group
them into 6. if any of the words is inside the cuisine, its that type.
goes from top to bottom n the first one that match wins, "other" is last
bc it takes whatever is left.

photos are in app/static/food. all free ones (CC0 = no need to credit),
from wikimedia, rawpixel n stocksnap.
the 1st one is the round photo, the cards take turns using all of them.
some shops here r halal so dont put pork or bacon photos
"""

FOODS = [
    {
        "key": "malay",
        "name": "Malay and mamak",
        "words": ["malay", "mamak", "kopitiam"],
        "photos": ["malay1.webp", "malay2.jpg", "malay3.jpg"],
    },
    {
        "key": "indian",
        "name": "Indian and Arab",
        "words": ["indian", "pakistani", "arab", "middle eastern"],
        "photos": ["indian1.webp", "indian2.webp"],
    },
    {
        "key": "asian",
        "name": "Chinese, Korean, Thai",
        "words": ["chinese", "korean", "thai", "asian", "filipino"],
        "photos": ["asian1.webp", "asian2.jpg", "asian3.webp"],
    },
    {
        # keep this above cafe, bc "steak" got the word "tea" inside lol
        "key": "western",
        "name": "Burgers and western",
        "words": ["western", "burger", "steak", "pizza", "sandwich", "mex",
                  "bbq", "chicken", "fast food"],
        "photos": ["western1.jpg", "western2.jpg", "western3.jpg", "western4.webp"],
    },
    {
        "key": "cafe",
        "name": "Cafes and drinks",
        "words": ["cafe", "coffee", "tea", "ice cream", "cake"],
        "photos": ["cafe1.jpg", "cafe2.jpg", "cafe3.jpg", "cafe4.jpg"],
    },
    {
        "key": "other",
        "name": "Everything else",
        "words": [],
        "photos": ["other1.jpg", "other2.jpg", "other3.webp"],
    },
]


def get_food(place):
    """which of the 6 food types this place is"""
    cuisine = (place["cuisine"] or "").lower()
    for food in FOODS:
        for word in food["words"]:
            if word in cuisine:
                return food
    return FOODS[-1]  # nothing match = everything else


def food_photo(place):
    """a photo for the card. % = the remainder, so id 1 2 3 4 with 3 photos
    gives 1 2 0 1, they take turns n shops beside each other look different"""
    photos = get_food(place)["photos"]
    return photos[place["id"] % len(photos)]
