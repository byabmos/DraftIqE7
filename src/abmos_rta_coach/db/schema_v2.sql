-- Schema version 2: installation-wide settings such as the last profile used.
CREATE TABLE app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
