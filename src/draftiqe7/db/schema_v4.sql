-- Schema version 4: accounts read from another program's file, kept on this PC only.
-- An import is stored as the file had it and never edited. Builds that the player or the
-- app tries out belong in tables of their own. Roster choices stay in profile_heroes.
CREATE TABLE imports (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    format     TEXT NOT NULL,
    imported   TEXT NOT NULL
);
CREATE INDEX imports_of_profile ON imports (profile_id);

-- hero_id is NULL for a name that no hero of the installed data has. As in
-- profile_heroes it has no foreign key.
CREATE TABLE imported_heroes (
    import_id       INTEGER NOT NULL REFERENCES imports(id) ON DELETE CASCADE,
    place           INTEGER NOT NULL,
    name            TEXT NOT NULL,
    hero_id         TEXT,
    stars           INTEGER,
    speed           INTEGER,
    artifact        TEXT,
    artifact_level  INTEGER,
    imprint         TEXT,
    equipment_value TEXT,
    PRIMARY KEY (import_id, place)
);

CREATE TABLE imported_gear (
    import_id  INTEGER NOT NULL REFERENCES imports(id) ON DELETE CASCADE,
    place      INTEGER NOT NULL,
    slot       TEXT NOT NULL CHECK (slot IN (
        'weapon', 'helmet', 'armor', 'necklace', 'ring', 'boots')),
    gear_set   TEXT,
    rarity     TEXT,
    level      INTEGER,
    enhance    INTEGER NOT NULL,
    main_stat  TEXT,
    main_value INTEGER,
    locked     INTEGER CHECK (locked IN (0, 1)),
    worn_by    INTEGER,
    PRIMARY KEY (import_id, place),
    FOREIGN KEY (import_id, worn_by) REFERENCES imported_heroes(import_id, place)
        ON DELETE CASCADE
);
-- No hero wears two pieces in one slot, and a piece has one wearer at most.
CREATE UNIQUE INDEX one_piece_per_slot ON imported_gear (import_id, worn_by, slot)
    WHERE worn_by IS NOT NULL;

CREATE TABLE imported_substats (
    import_id INTEGER NOT NULL,
    gear      INTEGER NOT NULL,
    place     INTEGER NOT NULL,
    stat      TEXT,
    value     INTEGER NOT NULL,
    rolls     INTEGER,
    modified  INTEGER NOT NULL CHECK (modified IN (0, 1)),
    PRIMARY KEY (import_id, gear, place),
    FOREIGN KEY (import_id, gear) REFERENCES imported_gear(import_id, place) ON DELETE CASCADE
);

-- Builds kept in the other program. Nobody has to be wearing them.
CREATE TABLE imported_saved_builds (
    import_id       INTEGER NOT NULL,
    hero            INTEGER NOT NULL,
    place           INTEGER NOT NULL,
    name            TEXT,
    planned_changes INTEGER NOT NULL CHECK (planned_changes IN (0, 1)),
    gear            TEXT NOT NULL,
    PRIMARY KEY (import_id, hero, place),
    FOREIGN KEY (import_id, hero) REFERENCES imported_heroes(import_id, place)
        ON DELETE CASCADE
);

-- Every roster row an import changed, before and after, so that it can be undone and
-- later changes by hand can be recognised. No readiness before means: not owned.
CREATE TABLE import_changes (
    import_id          INTEGER NOT NULL REFERENCES imports(id) ON DELETE CASCADE,
    hero_id            TEXT NOT NULL,
    before_readiness   TEXT,
    before_unavailable INTEGER,
    before_speed       INTEGER,
    after_readiness    TEXT NOT NULL,
    after_unavailable  INTEGER NOT NULL,
    after_speed        INTEGER,
    PRIMARY KEY (import_id, hero_id)
);

-- What the player said about suggestions during the draft, as JSON; see coach/feedback.py.
-- It is part of the draft, so deleting the draft deletes it.
ALTER TABLE drafts ADD COLUMN feedback TEXT NOT NULL DEFAULT '';
