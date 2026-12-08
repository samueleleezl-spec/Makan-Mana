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

-- same but just for 1 person (what u like)
CREATE TABLE IF NOT EXISTS personal_rating (
  user_id        INTEGER NOT NULL,
  restaurant_id  INTEGER NOT NULL,
  rating         INTEGER NOT NULL DEFAULT 1000,
  PRIMARY KEY (user_id, restaurant_id)
);

-- same but for a room / gc (what ur group likes)
CREATE TABLE IF NOT EXISTS group_rating (
  room_id        INTEGER NOT NULL,
  restaurant_id  INTEGER NOT NULL,
  rating         INTEGER NOT NULL DEFAULT 1000,
  PRIMARY KEY (room_id, restaurant_id)
);

-- group decide rooms. status goes waiting -> swiping -> done
CREATE TABLE IF NOT EXISTS room (
  id          INTEGER PRIMARY KEY,
  code        TEXT UNIQUE NOT NULL,
  name        TEXT,
  host_id     INTEGER NOT NULL,
  halal_only  INTEGER NOT NULL DEFAULT 0,
  budget      TEXT,
  status      TEXT NOT NULL DEFAULT 'waiting',
  round       INTEGER NOT NULL DEFAULT 1,
  created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- whos in which room. done = finished swiping the deck
CREATE TABLE IF NOT EXISTS room_member (
  room_id  INTEGER NOT NULL,
  user_id  INTEGER NOT NULL,
  done     INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (room_id, user_id)
);

-- the deck for each round, picked when the host starts.
-- position = where it sits in the bracket
CREATE TABLE IF NOT EXISTS room_place (
  room_id        INTEGER NOT NULL,
  round          INTEGER NOT NULL,
  restaurant_id  INTEGER NOT NULL,
  position       INTEGER NOT NULL,
  PRIMARY KEY (room_id, round, restaurant_id)
);

-- every duel in everyones bracket. who picked what over what, which round
CREATE TABLE IF NOT EXISTS duel (
  id         INTEGER PRIMARY KEY,
  room_id    INTEGER NOT NULL,
  round      INTEGER NOT NULL,
  user_id    INTEGER NOT NULL,
  winner_id  INTEGER NOT NULL,
  loser_id   INTEGER NOT NULL
);

-- in a bracket every place can only lose once (then its out). so if the
-- same loss shows up twice its a double tap, the db just says no.
-- its an index not part of the table so old dbs get it too when u rerun
-- init-rooms
CREATE UNIQUE INDEX IF NOT EXISTS one_loss_each ON duel (room_id, round, user_id, loser_id);
