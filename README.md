# DRAFTIQᴱ⁷

A Windows desktop Epic Seven RTA drafting assistant.

## Current status
Version 0.1.0. The roster and the hero database work: milestones **M1 to M5** are
complete. The draft rules (M7) and the draft screen (M8) are built and await the owner's
checks. **There is no counter library, ban advice or recommendation yet.**

- [Engineering roadmap](ROADMAP.md): status with evidence, milestones, blockers
- [User guide](docs/user_guide.md): everything a player needs
- [Requirements](docs/requirements.md): every wish, decision and fault, and where it stands
- [Release plan](docs/release_plan.md): what v1.0 will be, and what comes later
- [Product brief](PROJECT_BRIEF.md): purpose and fixed decisions

In place:
- a window with independent player profiles
- roster screen: ownership, readiness, temporary unavailability, optional speed,
  name search, element and class filters, and whether each hero can be recommended
- [account import](docs/account_import.md): heroes, gear, speeds and readiness from the
  Fribbels Optimizer's save file, with one question and undo
- skill texts as in World Arena: maxed and after the third awakening, collected slowly on each PC;
- [suggestions that are thought through](docs/thinking.md) to the end of the draft, with a checker
  against contradictions;
- [every skill read as facts](docs/skills.md) (`tools/skill_coverage.py` counts what is understood)
  and used by the advice; what is not understood is said;
- [usual builds and speeds](docs/statistics.md) of heroes in your league, from the publisher's Hero
  Analysis, a few heroes each day;
- the Arena with the defenders at their places and advice for Auto ([how](docs/arena.md));
- the engine of the [gear optimizer](docs/gear.md), not yet in the app (`tools/gear_plan.py`);
- a validated [hero data format](docs/hero_data_format.md) with skills,
  awakenings, sources and portraits, and the data's version, date and credit
  shown on the roster screen
- hero details beside the list: click any hero, or press Enter, for skills, build,
  portrait and sources in one fixed layout, with gaps marked unknown
- a [learning foundation](docs/learning.md), tested on simulated matches only and
  not connected to the app
- a startup guide: your heroes, who is ready, playstyle and league, a practice draft
- a practice draft against an invented opponent, never saved or counted
- a dark-only interface in charcoal, gold and subtle purple, with the heroes' artwork
- local database, saved settings and error logging
- one running copy at a time, a warning if a change cannot be saved, and a
  backup of the database before any upgrade
- **Report a Bug**: crash recording and a privacy-filtered report you save yourself
- **draft screen**: see below. Built after an approved [layout](docs/design/draft_screen.png), in the
  look described in the [visual system](docs/design/visual_system.md)
- **Mock Battle**: the [Battle Rules](docs/mock_battle.md) of a room with friends, round by round, with the
  score and the heroes who are gone
- **Arena**: enter the four defenders and see a team of your Ready heroes with its places and reasons; keep
  Won or Lost ([Arena](docs/arena.md))
- **real hero data**, imported by you: see below. The app itself contains none

## Hero data
On the first start press **Collect hero data** (about 140 MB). The app collects the heroes and
their pictures from [public sources](docs/data_sources.md) onto your PC, for private use only,
and then keeps them current by itself. **Settings, Advanced, Updates** shows how current each kind of data
is, and has the off switch and the way back to the version before: [docs/updates.md](docs/updates.md).

New versions of the app itself can come from a folder that you name there, once the owner has set up
signing: [docs/installation.md](docs/installation.md#the-app-updates-itself-t24). Not yet tried on Windows.

A data pack brings the same data to another PC in your own household
([data policy](docs/data_sources.md)). Making one, and using your own pictures:
[docs/hero_import.md](docs/hero_import.md).

## Entering a draft
On **Home** press the gold button. A match takes the whole window; **Leave** goes back and keeps it.
Live mode says in large words what to do now, and a tap on a picture enters the
hero. Typing part of a name and pressing Enter works at every step; element and class beside it
narrow the list. Your playstyles, one or several, are ticked at the top. A tap on a hero in the
two rows says why it is there. After the bans comes the plan for the fight, then Won or Lost.
**Details** shows everything at once, with these ways:

| To | Do |
|---|---|
| Choose another match | Arrow keys, or click a hero |
| Take a step back or forward | Ctrl+Z, Ctrl+Y |
| Change an earlier step | Click its place in the team, then enter the right hero. Naming a hero who is already picked swaps the two |
| Enter a hero who is not in the list | Type the whole name, then **Enter as typed** or Ctrl+Enter |
| Correct a finished draft | **My drafts**, choose it, **Correct selected**. **Leave unchanged** puts it back as it was |
| Leave out pre-bans | **Go to the picks** |
| Enter their pre-bans first | Click the empty place first |
| Leave a change | Esc |

For your own picks, ready heroes come first; the others say why they do not. A step against a
[rule](docs/draft_rules.md) confirmed in the game is refused, with the reason. Rules that are not
confirmed only give a warning. A draft keeps the rules it was begun with.

Every step is saved at once. **Won** or **Lost** ends a draft and moves it to **My drafts** (on Home:
**All**), where you can change the result, write a note or delete it. Drafts stay on your PC, and nothing learns from them.

Opening your data with this version upgrades its database; a copy is made first. Older
versions of the app cannot open the upgraded one.

Movement in the app follows Windows unless you choose otherwise in Settings: switch off **Animation effects** (Settings, Accessibility,
Visual effects) and nothing moves.

## Report a Bug
Press **Report a Bug**, or **Report this draft** in the list of your drafts. Say what is wrong, read
everything, take out what you like, then **Save the file**. You get one ZIP containing:

- `report.txt`: what you wrote
- `about.txt`: versions, Windows and how old the data is
- `draft.txt`: the chosen draft with what the app suggested at each own step and why, and the plan
  for the fight; without your note
- `heroes.txt`: your heroes with readiness and Speed
- `log.txt`: the recent app log and the details of hard crashes
- `picture.png` or `.jpg`: only if you chose one. A picture of the app's window has the profile name
  and your draft note painted over

The app sends nothing. The texts pass through a privacy filter, and the window shows exactly what
will be saved. The filter cannot recognise every private detail, and none in a picture, so check
before you share the file. `tools/read_report.py FILE` prints a report and refuses any other ZIP.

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
`user.db.v3.bak`. Backups are never replaced: a second one gets a number. If no copy can be made,
the app says so, changes nothing and does not start.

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
it starts, and the hero data. `build_installer.bat` then
makes an installer that needs no administrator rights ([installation](docs/installation.md)). A build made on Linux or macOS
is not a Windows executable.

## Data integrity
Every hero shows which source each part came from, and where sources disagree. Hero
data and pictures belong to Smilegate and others: never publish, commit or pass them on.
