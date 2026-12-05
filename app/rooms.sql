-- my tables (ratings now, group rooms later). separate from soons
-- restaurants.sql bc that one drops the restaurant table every time
-- its run, and the ratings would get wiped with it.
-- IF NOT EXISTS = running it again doesnt delete anything
-- run: flask --app run init-rooms

-- elo of every place. no row yet = 1000 (lees starting rating)
CREATE TABLE IF NOT EXISTS restaurant_rating (
  restaurant_id  INTEGER PRIMARY KEY,
  rating         INTEGER NOT NULL DEFAULT 1000
);
