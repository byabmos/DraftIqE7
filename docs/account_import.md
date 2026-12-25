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
3. The app asks **Take these heroes?** and says how ready they are by their gear and how many
   speeds it fills in. Heroes are grouped into **Used in RTA now** and **Others**, each with who
   is geared and who is not. Nothing has been stored yet.
4. Press **Yes, take them**. To look closer or change something first, press **Change details**:
   all ticks, one readiness for all or for a single hero, speeds, and notes about the file.
5. **Undo this import…** takes the last import back in one step. **Show the gear** lists what an
   imported hero wears.

## What a new import says
After each import, and later under **What changed** beside the last import, the app says how
many heroes are **new** (added to your heroes), have **changed gear**, **changed speed** or
**changed readiness**, are **not in the file any more** (they stay yours), and what **could not be
read**. A tap on a line shows who. Each profile has its own; the first import of a profile has
nothing to compare with. Undoing an import brings the summary of the one before it back.

- The file gives a piece of gear no number that lasts, so worn gear is recognised by what it is:
  slot, set, rarity, level, enhancement, main stat and substats. The order in the file never
  matters. A piece swapped for one alike in all of these is not noticed.
- Changed speed compares what the two files say. Where your heroes keep another number, it says
  so.
- Heroes are compared by the hero the app recognised. After an update of the hero data, a name
  that was unknown before counts as a new hero.

| Choice under Change details | Preset | Effect |
|---|---|---|
| Tick on a new hero | On | Adds the hero. Untick any you do not own: the file does not prove it |
| Tick on a hero you own | On, off if you set its readiness yourself | Readiness follows the gear |
| Ticked heroes are | As their gear says | Or one readiness for all of them |
| Readiness of one hero | As the gear says | Yours then: no later import changes it by itself |
| Speeds, for all heroes in the file | Fill in my gaps | May instead replace yours too, or take none |

"Fill in my gaps" also updates a speed that is still exactly what the last file said, so that a
new file is followed. A speed you typed stays.

A hero set aside ("I can't use this hero right now", in its details on the Roster page) stays
set aside. Every import belongs to the profile it was made in. If you edited an imported hero
afterwards, undoing asks whether those edits stay.

## Readiness from the gear
One table (`account/readiness.py`). A hero who is in the file more than once counts with the
copy that is furthest.

| Worn pieces | Proposed |
|---|---|
| None | Planned: never suggested |
| 6, at least four of them +15 and none below +12 | Ready |
| 6, none below +9, but not the row above | Built |
| 6 with one below +9, or 1 to 5 pieces | In progress |

- The reason is shown with it, for example "6 pieces, all +15" or "No gear".
- The optimizer's importer leaves out gear below +6 by default, so "No gear" can mean that.
- **What you set by hand is never changed by gear.** On the Roster page the hero's details say
  what the gear suggests and offer to take it. The app notes per profile who set what; where it
  cannot tell, it counts as yours.
- Without gear and without a speed of your own, the Roster shows the base speed of the hero
  data as "107 no gear". Nothing of that is stored, and nothing is added for artifact,
  imprint or exclusive equipment.
- "Used in RTA now" is the fewest heroes who together make up nine of ten picks in your league,
  by the statistics on this PC; without figures for it, the top players'. It says how often a
  hero is picked, not how good it is.

## Accounts imported with 0.9
There the gear is stored, but no speed reached the roster and readiness was chosen for all at
once. After the update a strip above the pages asks once: **Set your heroes from their gear?**
**Show** lists what would change. **Yes, do it** first writes a checked safety copy (without one
nothing changes), then sets readiness from the gear and fills empty speeds. Speeds you entered
stay. Readiness you changed yourself after the import stays unless you tick
**Also change the … I set myself**. **Undo** takes it all back in one step; it is also on the
Import page, until the next import. What you edit after the repair survives the undo.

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
  from the game. They fill empty speeds only, unless you choose otherwise.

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
| `account/readiness.py` | The table of readiness from gear |
| `account/groups.py` | Who is used in RTA now |
| `db/builds.py` | Storing, reading and undoing imports |
| `account/changes.py` | What a new file changed, compared with the one before |
| `db/repair.py` | The one-time repair and its undo |
| `db/gear_state.py` | Who set each readiness, in the setting `gear:<profile>` |
| `ui/gear_repair.py` | The offer above the pages |
| `ui/import_page.py`, `ui/gear_view.py` | The page, and the gear of one imported hero |
| `ui/import_changes.py` | The summary on the page |

Another format needs its own reader in `READERS`, a real file, a passed test and the owner's
agreement. Two formats are never assumed to be alike.

**Database format 4** adds six tables and changes none. The upgrade first copies the old file
to `user.db.v3.bak`, or to `user.db.v3.2.bak` and so on if that name is taken: a backup is never
replaced, and without a checked copy there is no upgrade: the app says so and changes nothing. The
upgrade is one transaction. Imported gear and builds are stored as read and
never edited; builds that the player or the app tries out must get tables of their own. The last
two imports of a profile are kept, so that undoing one brings the one before it back. Every
roster row an import changed is stored with its values before and after.
The repair, the notes of who set what and the summary of the last import need no new format:
they are one entry per profile in `app_settings`, carried by backups. A database of 0.9 has no such entry; there the record each
import keeps for its undo tells what the app set.
