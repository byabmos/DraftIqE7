# DRAFTIQᴱ⁷

A Windows desktop Epic Seven RTA drafting assistant.

## Current status
Version 0.1.0. The roster and the hero database work: milestones **M1 to M5** are
complete. **There is no draft tracker, counter library or recommendation yet.** The
draft rules engine (M7) exists underneath, without a screen yet.

- [Engineering roadmap](ROADMAP.md): status with evidence, milestones, blockers
- [Release plan](docs/release_plan.md): what v1.0 will be, and what comes later
- [Product brief](PROJECT_BRIEF.md): purpose and fixed decisions

In place:
- a window with independent player profiles
- roster screen: ownership, readiness, temporary unavailability, optional speed,
  name search, element and class filters, and whether each hero can be recommended
- a validated [hero data format](docs/hero_data_format.md) with skills,
  awakenings, sources and portraits, and the data's version, date and credit
  shown on the roster screen
- hero details beside the list: click any hero, or press Enter, for skills, build,
  portrait and sources in one fixed layout, with gaps marked unknown
- a [learning foundation](docs/learning.md), tested on simulated matches only and
  not connected to the app
- playstyle screen with plain-language explanations
- a dark-only interface in charcoal, gold and subtle purple
- local database, saved settings and error logging
- one running copy at a time, a warning if a change cannot be saved, and a
  backup of the database before any upgrade
- **Report a Bug**: crash recording and a privacy-filtered report you save yourself
- a [draft screen design](docs/design/draft_screen.png), approved; nothing on it works yet
- **real hero data**, imported by you: see below. The app itself contains none

## Hero data
After building, run `.\import_hero_data.bat` once, then reopen the app. It collects
394 heroes and their pictures from [public sources](docs/data_sources.md) onto your PC,
for private use only. This needs the source folder and Python; the packaged app
can only open a data pack made that way. Data packs are for PCs in your own household
([data policy](docs/data_sources.md)). Details, and using your own
pictures: [docs/hero_import.md](docs/hero_import.md).

## Report a Bug
Press **Report a Bug**, describe what happened, read each tab, then **Save
report…**. You get a ZIP containing:

- `report.txt`: your steps and the app, system and data versions
- `log.txt`: the recent app log
- `crash.txt`: details recorded during hard crashes
- `screenshot.png`: only if you tick it. It shows the app window as it was when
  you opened the report, with the profile name painted over

The app sends nothing. The text files pass through a privacy filter, and the
review screen shows exactly what will be saved. The filter cannot recognise
everything (for example an unlabelled password, or your name in a custom folder),
so read a report before sharing it. The screenshot is not text-filtered: look at
it before ticking it.

If something fails while the app is running it offers to make a report. After a
crash, the next start shows a notice. If the app cannot start at all, the error
box has a **Save** button that opens the report screen.

### Testing a crash on purpose
Set `DRAFTIQE7_FORCE_CRASH` to `error` (a handled failure) or `native` (the app dies)
before starting it, in PowerShell:

```
$env:DRAFTIQE7_FORCE_CRASH="native"; .\dist\DraftIqE7\DraftIqE7.exe
```

Remove it afterwards with `Remove-Item Env:DRAFTIQE7_FORCE_CRASH`.

### Qt warnings after a forced hard crash
`log.txt` may show `QThreadStorage: entry … destroyed before end of thread` in a
session that ended in a hard crash. In the owner's Windows reports they appear
only in the session with the forced segmentation fault, about a second after it
started, and in no normally closed session. The likely explanation is that the
dying process unloads Qt without shutting it down first. They are not a fault of
normal shutdown. If they ever appear after a normal close, report it.

## Development setup
Requires Python 3.11 or newer.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
python -m draftiqe7
```

Run the tests with `python -m pytest`. On Linux the interface tests also need
the system libraries `libegl1`, `libgl1` and `libxkbcommon0`.

## Your data
On Windows it is stored in `%LOCALAPPDATA%\DraftIqE7` (database and logs),
separate from the program, so replacing or deleting the program folder keeps it.
Set `DRAFTIQE7_DATA_DIR` to use another folder.

### Coming from Abmos RTA Coach
On its first start DraftIqE7 copies your database, backups and logs from
`%LOCALAPPDATA%\AbmosRTACoach`. Close the old app first. The old folder is left
untouched; changes made in the old app after that are not copied again. If the
copy fails, the app says so and does not start with an empty roster. If you set
`ABMOS_DATA_DIR`, that folder is still used as it is. Once you are satisfied, you
can delete the old program and folder.

Before upgrading an older database the app saves a copy beside it, for example
`user.db.v1.bak`.

When running from source, Python installed from the Microsoft Store may redirect
this folder elsewhere, so the source and EXE versions could see different data.

Logs stay on your PC. They may contain file paths that include your Windows user
name. The files on disk are not filtered, so share a report ZIP rather than the
log files.

## Packaging
`build_windows.bat` runs the tests and builds `dist\DraftIqE7\DraftIqE7.exe` with
PyInstaller. The owner has checked the built app on Windows: after the rebrand (M4R)
offline start, existing data carried over, normal shutdown, Windows sign-out, report
export with privacy filtering, screenshot masking and both forced crashes; for M5, that
it starts, and the hero data. There is no installer yet. A build made on Linux or macOS
is not a Windows executable.

## Data integrity
Every hero shows which source each part came from, and where sources disagree. Hero
data and pictures belong to Smilegate and others: never publish, commit or pass them on.
