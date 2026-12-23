-- Schema version 3: the player's own drafts, kept on this PC only.
ALTER TABLE profiles ADD COLUMN learn_from_drafts INTEGER NOT NULL DEFAULT 0
    CHECK (learn_from_drafts IN (0, 1));

CREATE TABLE drafts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    started    TEXT NOT NULL,
    ended      INTEGER NOT NULL DEFAULT 0 CHECK (ended IN (0, 1)),
    record     TEXT NOT NULL,
    result     TEXT CHECK (result IS NULL OR result IN ('won', 'lost')),
    note       TEXT NOT NULL DEFAULT ''
);

-- Each profile has at most one draft in progress.
CREATE UNIQUE INDEX one_running_draft ON drafts (profile_id) WHERE ended = 0;
