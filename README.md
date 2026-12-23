# Abmos RTA Coach

A Windows desktop Epic Seven RTA drafting assistant.

## Current status
Milestones **M1 and M2** of the [roadmap](ROADMAP.md) are approved and M4 has
started. There is no draft tracker
or recommendation yet.

In place:
- a window with independent player profiles
- roster screen: ownership, readiness, temporary unavailability, optional speed,
  name search, and whether each hero can be recommended
- playstyle screen with plain-language explanations
- light and dark themes, remembered between starts
- local database, saved settings and error logging
- one running copy at a time, a warning if a change cannot be saved, and a
  backup of the database before any upgrade
- a privacy filter for future problem reports. Nothing in the app uses it yet
  (Report a Bug has no screen), and it cannot recognise every private detail
- a [draft screen design](docs/design/draft_screen.png), approved; nothing on it works yet
- **sample heroes only** (`Sample Hero A` and so on). They are invented
  placeholders, not Epic Seven data. No data source is approved yet; see
  [data sources](docs/data_sources.md).

## Development setup
Requires Python 3.11 or newer.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
python -m abmos_rta_coach
```

Run the tests with `python -m pytest`. On Linux the interface tests also need
the system libraries `libegl1`, `libgl1` and `libxkbcommon0`.

## Your data
On Windows it is stored in `%LOCALAPPDATA%\AbmosRTACoach` (database and logs),
separate from the program, so replacing or deleting the program folder keeps it.
Set `ABMOS_DATA_DIR` to use another folder.

Before upgrading an older database the app saves a copy beside it, for example
`user.db.v1.bak`.

When running from source, Python installed from the Microsoft Store may redirect
this folder elsewhere, so the source and EXE versions could see different data.

Logs stay on your PC. They may contain file paths that include your Windows user
name; review them before sharing. A privacy filter exists, but nothing applies it
to the logs until Report a Bug (M4) is finished. The filter works from patterns
and known names, so always read a report before sharing it: it can miss, for
example, an unlabelled password or your name in a custom folder.

## Packaging
`build_windows.bat` runs the tests and builds with PyInstaller. The owner reports
that the EXE builds and launches on Windows; saving and offline use are not yet
confirmed (milestone M3). A build made on Linux or macOS is not a
Windows executable.

## Data integrity
Do not treat sample data as the complete Epic Seven hero roster. Real hero and
RTA data must be sourced, licensed, versioned, and attributed before being used
for recommendations.
