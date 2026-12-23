# Abmos RTA Coach

A Windows desktop Epic Seven RTA drafting assistant.

## Current status
Milestones **M1 and M2** of the [roadmap](ROADMAP.md) are approved. **M4, Report a
Bug**, is built but still needs checking on Windows. There is no draft tracker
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
- **Report a Bug**: crash recording and a privacy-filtered report you save yourself
- a [draft screen design](docs/design/draft_screen.png), approved; nothing on it works yet
- **sample heroes only** (`Sample Hero A` and so on). They are invented
  placeholders, not Epic Seven data. No data source is approved yet; see
  [data sources](docs/data_sources.md).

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
Set `ABMOS_FORCE_CRASH` to `error` (a handled failure) or `native` (the app dies)
before starting it, in PowerShell:

```
$env:ABMOS_FORCE_CRASH="native"; .\dist\AbmosRTACoach\AbmosRTACoach.exe
```

Remove it afterwards with `Remove-Item Env:ABMOS_FORCE_CRASH`.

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
name. The files on disk are not filtered, so share a report ZIP rather than the
log files.

## Packaging
`build_windows.bat` runs the tests and builds with PyInstaller. The owner reports
that the EXE builds and launches on Windows; saving and offline use are not yet
confirmed (milestone M3). Report a Bug has not been run on Windows. A build made on Linux or macOS is not a
Windows executable.

## Data integrity
Do not treat sample data as the complete Epic Seven hero roster. Real hero and
RTA data must be sourced, licensed, versioned, and attributed before being used
for recommendations.
