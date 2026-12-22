-- Schema version 1. User data only; game data is stored separately.
CREATE TABLE profiles (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    name_key      TEXT NOT NULL UNIQUE,
    include_built INTEGER NOT NULL DEFAULT 0 CHECK (include_built IN (0, 1))
);

-- A row means the hero is owned. hero_id has no foreign key on purpose, so a
-- content update can never delete a player's choices.
CREATE TABLE profile_heroes (
    profile_id  INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    hero_id     TEXT NOT NULL,
    readiness   TEXT NOT NULL
                CHECK (readiness IN ('ready', 'built', 'in_progress', 'planned')),
    unavailable INTEGER NOT NULL DEFAULT 0 CHECK (unavailable IN (0, 1)),
    speed       INTEGER CHECK (speed IS NULL OR speed > 0),
    PRIMARY KEY (profile_id, hero_id)
);

CREATE TABLE profile_playstyles (
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    playstyle  TEXT NOT NULL CHECK (playstyle IN (
        'standard', 'tank_turn_two', 'aggressive_tempo', 'control',
        'counterattack_bruiser', 'flexible')),
    PRIMARY KEY (profile_id, playstyle)
);
