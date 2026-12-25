-- Schema version 5: what the player enters about the Arena, kept on this PC only.
-- A team is a JSON list of four hero IDs. In the first and third table it is sorted, so that
-- the same four are the same team in any order. No ID has a foreign key, as in profile_heroes.
CREATE TABLE arena_battles (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    fought     TEXT NOT NULL,
    defense    TEXT NOT NULL,
    team       TEXT NOT NULL,
    result     TEXT NOT NULL CHECK (result IN ('won', 'lost'))
);
CREATE INDEX arena_battles_of_defense ON arena_battles (profile_id, defense);

-- How the own Defense Team did, by the Monday of the week. No numbers: the question was left.
CREATE TABLE arena_weeks (
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    week       TEXT NOT NULL,
    won        INTEGER CHECK (won >= 0),
    lost       INTEGER CHECK (lost >= 0),
    PRIMARY KEY (profile_id, week),
    CHECK ((won IS NULL) = (lost IS NULL))
);

-- What the player read in the game's Attack Guide. The win rate is in tenths of a percent.
CREATE TABLE arena_guide (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    entered    TEXT NOT NULL,
    defense    TEXT NOT NULL,
    team       TEXT NOT NULL,
    win_rate   INTEGER NOT NULL CHECK (win_rate BETWEEN 0 AND 1000),
    matches    INTEGER NOT NULL CHECK (matches > 0),
    UNIQUE (profile_id, defense, team)
);

-- The own Defense Team: Front, Top, Bottom, Back. An empty place is null in the list.
CREATE TABLE arena_defenses (
    profile_id INTEGER PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
    team       TEXT NOT NULL
);
