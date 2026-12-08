-- restaurant list from our research doc (Restaurants Near MMU Cyberjaya)
-- this file only touches the restaurant table,user table is safe

DROP TABLE IF EXISTS restaurant;

CREATE TABLE restaurant (
  id             INTEGER PRIMARY KEY,
  name           TEXT NOT NULL,
  cuisine        TEXT,
  price          TEXT,
  halal_status   TEXT,
  opening_hours  TEXT,
  map_link       TEXT,
  open_time      TEXT,  -- only for shops with the same hours every day
  close_time     TEXT,  -- can be after midnight e.g. '02:00', exceed restaurant working hours
  osm_id         TEXT   -- this place's id on OpenStreetMap, so sync won't add it twice
);

INSERT INTO restaurant (name, cuisine, price, halal_status, opening_hours, map_link, open_time, close_time, osm_id) VALUES
('Azeey Kopitiam (inside MMU, Starbees Bldg)', 'Malaysian / kopitiam', 'RM1–20', 'Muslim-friendly', 'Mon–Fri 8AM–8PM', 'https://maps.google.com/maps?cid=8742053260948765542', '08:00', '20:00', NULL),
('Nasi Kandar Haji Deen', 'Mamak', 'RM1–20', 'Halal', '24 hrs', 'https://maps.google.com/maps?cid=13044212344425280509', '00:00', '24:00', NULL),
('Amir Damascus', 'Arabic', 'RM20–40', 'Muslim-friendly', 'Mon–Thu 8AM–2AM; Fri 8AM–12:30PM & 2PM–3AM', 'https://maps.google.com/maps?cid=1918407607556697522', NULL, NULL, 'node/14113919901'),
('Deen Cafe', 'Indian Muslim, Western, local', 'RM1–20', 'Halal', 'Daily 10AM–2AM', 'https://maps.google.com/maps?cid=8701528889588559235', '10:00', '02:00', NULL),
('Dude''s Cafe', 'Fusion', 'RM20–40', 'Halal', 'Mon–Thu 11AM–10PM; Fri 11AM–1PM & 3–10PM', 'https://maps.google.com/maps?cid=1492063131835843471', NULL, NULL, NULL),
('Padi House, Nadayu 99', 'Asian fusion / Western', 'RM20–40', 'Halal', 'Mon–Thu 7:30AM–12AM; Fri 7:30AM–1:30AM', 'https://maps.google.com/maps?cid=6844261267300251346', NULL, NULL, 'node/6557042814'),
('Glaze Eatery (Tamarind Sq)', 'Asian fusion / cafe', 'RM20–40', 'Muslim-friendly', 'Daily 9AM–11:30PM', 'https://maps.google.com/maps?cid=512287087631455478', '09:00', '23:30', NULL),
('10gram', 'Asian fusion / Western', 'RM20–40', 'Muslim-friendly', 'Daily 10AM–11PM', 'https://maps.google.com/maps?cid=10722659351024233363', '10:00', '23:00', NULL),
('Bakers & Steak by 10gram', 'Steakhouse', 'RM20–40', 'Muslim-friendly', 'Daily 10AM–11PM', 'https://maps.google.com/maps?cid=1675285806214790330', '10:00', '23:00', NULL),
('Duer Cafe (Tamarind Sq)', 'Malaysian / Western', 'RM20–40', 'Muslim-friendly', 'Daily 10AM–10PM', 'https://maps.google.com/maps?cid=8324165996777196860', '10:00', '22:00', NULL),
('Texas BBQ Barn', 'American BBQ', NULL, 'Non-halal', 'Daily 11AM–11PM', 'https://maps.google.com/maps?cid=4450344575887985016', '11:00', '23:00', NULL),
('Hunger Cafe', 'Fusion, pizza, pasta', 'RM20–40', 'Muslim-friendly', 'Fri 12–3PM, 6–10:30PM', 'https://maps.google.com/maps?cid=8298063736551197234', NULL, NULL, NULL),
('Mr.Mee', 'Chinese Muslim (Xinjiang)', 'RM1–20', 'Halal', 'Daily 10:30AM–10PM', 'https://maps.google.com/maps?cid=9256647824503068743', '10:30', '22:00', 'node/11338230394'),
('Homst', 'Chinese Muslim', 'RM20–40', 'Halal', 'Mon–Thu 11AM–10:30PM; Fri 11AM–11PM', 'https://maps.google.com/maps?cid=3076671842627960936', NULL, NULL, NULL),
('Restoran Jamek', 'Mamak', 'RM1–20', 'Halal', '24 hrs', 'https://maps.google.com/maps?cid=8757466271596434283', '00:00', '24:00', NULL),
('Murni Discovery', 'Mamak / kopitiam', 'RM20–40', 'Halal', 'Daily 7AM–2AM', 'https://maps.google.com/maps?cid=18216169511554286222', '07:00', '02:00', 'node/12265757359'),
('Nasi Kandar Pelita', 'Mamak', 'RM1–20', 'Halal', '24 hrs', 'https://maps.google.com/maps?cid=4501646053569643861', '00:00', '24:00', 'node/9592334817'),
('DapurMu', 'Chinese Muslim', 'RM20–40', 'Muslim-friendly', 'Mon–Fri 8AM–10PM', 'https://maps.google.com/maps?cid=11158434590590238262', '08:00', '22:00', NULL),
('Restoran SRS Maju', 'Mamak', 'RM1–20', 'Halal', '24 hrs', 'https://maps.google.com/maps?cid=17525823022128810884', '00:00', '24:00', NULL),
('Raihana One Bistro', 'Mamak / Malay', 'RM1–20', 'Halal', '24 hrs', 'https://maps.google.com/maps?cid=7903252156206455025', '00:00', '24:00', NULL),
('Pak Ngah Kopitiam', 'Malaysian / kopitiam', 'RM1–20', 'Muslim-friendly', 'Mon–Fri 7AM–3PM & 5–9:30PM (cash only)', 'https://maps.google.com/maps?cid=13495071458106856973', NULL, NULL, 'node/14306355019'),
('Giggles & Geeks', 'Western / local', 'RM20–40', 'Halal', 'Mon–Thu 11:30AM–10:30PM; Fri 11AM–11:30PM', 'https://maps.google.com/maps?cid=4730686505985701145', NULL, NULL, NULL),
('Namo Garden (Shaftsbury Sq)', 'Arabic', 'RM20–40', 'Muslim-friendly', 'Daily 12PM–12AM', 'https://maps.google.com/maps?cid=285909857724819798', '12:00', '00:00', NULL),
('D''Kunafa Cafe', 'Arabic', 'RM1–20', 'Muslim-friendly', 'Mon–Fri 7AM–7PM', 'https://maps.google.com/maps?cid=9051451606647201837', '07:00', '19:00', NULL),
('Kor.B Korean (Shaftsbury Sq)', 'Korean', 'RM1–20', 'Muslim-friendly', 'Daily 11AM–10PM', 'https://maps.google.com/maps?cid=7031210658699405901', '11:00', '22:00', NULL),
('Kung Fu Restaurant (Shaftsbury Sq)', 'Chinese', 'RM20–40', 'Non-halal', 'Daily 11AM–10PM', 'https://maps.google.com/maps?cid=9223141442521308922', '11:00', '22:00', NULL),
('KFC Edusphere DT', 'Fast food (fried chicken)', 'RM20–40', 'Halal', '24 hrs', 'https://maps.google.com/maps?cid=359167069114441480', '00:00', '24:00', 'node/8742907673'),
('McDonald''s Edusphere DT', 'Fast food (burgers)', 'RM20–40', 'Halal', '24 hrs', 'https://maps.google.com/maps?cid=6233734263003165075', '00:00', '24:00', 'way/1079882737');
