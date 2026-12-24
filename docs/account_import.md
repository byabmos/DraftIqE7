# Importing an account (M15)

The **Import** page reads the save file of the
[Fribbels Epic 7 Optimizer](https://github.com/fribbels/Fribbels-Epic-7-Optimizer) and
offers its heroes and gear to one profile. It is optional: the app works without it.

**State: tested with one real, current file** (2026-12-24), written by version `1.12.11-offline`, RexQian's
continuation of the Fribbels optimizer. A separate program read the same file: every hero, piece, substat,
set, wearer, speed and artifact agreed, and undoing was exact. Files of other versions are read by the same
rules, but nobody has tried one. The file itself does not name its version.

## For the player
1. In the optimizer, bring heroes and gear up to date. It saves by itself.
2. In the app, open **Import**, press **Choose file…** and pick `autosave.json`. It is usually
   in `Documents\FribbelsOptimizerSaves`; the app never looks for it itself.
3. Check what was found. Nothing has been stored yet.
4. Tick the heroes you own, choose their readiness, and press **Import**. Nothing is ticked for
   you, because the file does not prove ownership. **Tick all new heroes** ticks all at once.
5. **Show the gear** lists what an imported hero wears, to compare with the optimizer.
6. **Undo this import…** takes the last import back in one step.

| Choice | Preset | Effect |
|---|---|---|
| Tick on a new hero | Off | Adds the hero with the chosen readiness |
| Tick on a hero you own | Off | Replaces your readiness with the chosen one |
| Ticked heroes are | In progress | No file says how ready a hero is, so you decide |
| Speeds, for all heroes in the file | Take no speeds | May instead fill in gaps, or replace yours too. Ticks do not matter here |

"Unavailable" is never changed. Every import belongs to the profile it was made in. If you
edited an imported hero afterwards, undoing asks whether those edits stay.

## What the file holds
Read on 2026-12-24 in the program's repository, whose code calls itself 1.10.0.

| Taken | Where the source code writes it | Limits |
|---|---|---|
| Gear: slot, set, rarity, level, enhancement, main stat, substats with rolls | `Item.java`, `Stat.java`, `Set.java`, `StatType.java`, `Rank.java`, `Gear.java` | 24 sets. A level of 0 means unknown |
| Who wears a piece | `Item.equippedById` and `Hero.equipment` | Taken only where both agree |
| Lock | `Item.locked` | The optimizer's own lock, not the game's |
| Hero: name, stars, speed | `Hero.java` | The program works out the speed itself |
| Artifact name and level, imprint value, exclusive equipment value | `Hero.java`, filled in by hand in `dialog.js` | The kind of bonus is not named |
| Saved builds | `Hero.builds`, `HeroStats.java` | Six pieces; planned gem changes are only noted |

**Never in the file:** readiness, awakening, skill enhancements, the kind of an imprint, locks
set in the game, heroes never entered in the optimizer, and gear its importer left out (by
default everything below +6, `app.html`).

Three consequences:
- The file carries **no version number**. A newer file is noticed only by contents the reader
  does not know. These are listed by name.
- Heroes in it are those entered in the optimizer, which does not prove they are owned.
- Its speeds count full awakening and, by default, reforged level 85 gear. They can differ
  from the game, so none is taken unasked.

## What is checked
- Refused whole, with the reason: no text, cut off, damaged, empty, another program's file,
  the importer's `gear.txt`, over 32 MB, over 3,000 heroes, 20,000 pieces or 20,000 saved
  builds, or more than five and a fifth of the entries not understood.
- Depth (32 levels) and number of entries (400,000 lists and objects, 2 million values) are
  counted before anything is built from the file, because tiny entries need many times their
  size in memory.
- Left out and counted: single entries, speeds and star numbers that make no sense.
- Listed: unknown sets, stats and fields, names no hero or artifact has, names two heroes share,
  heroes listed twice, gear the file contradicts itself about, a file older than two weeks.
- Names are compared without case, accents and punctuation, as the hero importer does. On
  2026-12-24 all 394 heroes of the installed data had their counterpart in the optimizer's
  hero list; its two extra names are monsters.
- Nothing in the file is run, and no path or address in it is used.

## Check a file without importing it
```
set PYTHONPATH=src
.venv\Scripts\python.exe -m draftiqe7.account check "C:\path\to\autosave.json"
```
It prints numbers and technical terms only: no hero names, stats or paths. Nothing is stored.

## When may a version be called tested?
Only when a real, current file of the owner's account has passed all of these:
1. The check command accepts it. Every line under "Remarks" is understood, and the reader
   covers it or the guide states it as a limit.
2. The numbers of heroes and pieces equal what the optimizer shows.
3. Five heroes compared by hand agree: worn pieces, sets, main stats, substats, artifact.
   Use **Show the gear** for this.
4. Import and undo in the app leave the roster as it was.

Then the version shown in the optimizer goes into `TESTED_VERSIONS` in
`src/draftiqe7/account/fribbels.py`. The page and the command then name exactly that. The file
itself never enters the repository.

## For developers

| File | Holds |
|---|---|
| `account/model.py` | Heroes, gear and choices in the app's own words, for any format |
| `account/reading.py` | Safe opening, limits, and `Reader`: what a format must provide |
| `account/fribbels.py` | The one reader |
| `account/preview.py` | What an import would do, and `after`, the one rule for a hero |
| `db/builds.py` | Storing, reading and undoing imports |
| `ui/import_page.py`, `ui/gear_view.py` | The page, and the gear of one imported hero |

Another format needs its own reader in `READERS`, a real file, a passed test and the owner's
agreement. Two formats are never assumed to be alike.

**Database format 4** adds six tables and changes none. The upgrade first copies the old file
to `user.db.v3.bak`, or to `user.db.v3.2.bak` and so on if that name is taken: a backup is never
replaced, and without a checked copy there is no upgrade: the app says so and changes nothing. The
upgrade is one transaction. Imported gear and builds are stored as read and
never edited; builds that the player or the app tries out must get tables of their own. The last
two imports of a profile are kept, so that undoing one brings the one before it back. Every
roster row an import changed is stored with its values before and after.
