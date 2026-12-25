# How the app keeps its game data current

Built in M6. Settings in the app: **Settings, Advanced, Updates**. The importer that you can still run by
hand is described in [hero_import.md](hero_import.md).

## The kinds of data

| Kind | Now | How it changes |
|---|---|---|
| Heroes and pictures | Updated by the app itself, straight from the [approved sources](data_sources.md) to each PC | Automatic |
| RTA statistics | Updated by the app itself, at most once a day unless you ask: [statistics](statistics.md) | Automatic |
| [Skill texts](data_sources.md#skill-texts-as-in-world-arena-hero-pages) | One hero page every 4 seconds, own geared heroes first, until all are here; then nothing for 60 days | Automatic, beside the others: nothing waits for it |
| [Usual builds](statistics.md#usual-builds-and-speed) | Sets and Speed of 30 heroes a day, for your league; waits until a league is chosen | Automatic |
| [Warfare Rules](warfare_rules.md) | Read from the notices that the hero data brings; no request of their own | Automatic, after each check of the heroes |
| Draft rules | Come with the app | Only after the owner's review |
| Counters and synergies | Join with M9 | Only after the owner's review |

For each kind the settings show the version, the date of the data, the last check, the last
successful check, the sources and the state. A problem also puts a mark on the Settings tab. A
check is successful only if every source answered.

## When it checks

| Situation | The app checks |
|---|---|
| It starts | A few seconds later, in the background |
| It stays open | Every 6 hours |
| A source is asked | Once a calendar day at most. Unchanged files are not sent again |
| A check failed | After 15 minutes, then after 1 hour, then every 6 hours |
| You press **Check for updates** | At once |
| Automatic updates are switched off | Never, unless you press the button |

About 85 small requests make a check. Pictures already stored are asked about once in 13 days,
some each day, so that a changed one is noticed. Your own pictures are left alone.

**The first collection** is about 140 MB and waits until you press **Collect hero data**. It can
be stopped, and goes on where it was. It needs 400 MB of free space on the way.

## What happens in an update
1. The files of all sources are read. If one source is down, its last usable files stand in for
   it, the app says so and tries again. Without the official list nothing happens.
2. Only new, missing and changed pictures are downloaded.
3. The result must pass the [format checks](hero_data_format.md), name approved sources only,
   have all its pictures, and lose no more than 2% of heroes or of any kind of fact. While a
   source is down it may lose nothing at all.
4. If the facts are the same as before, nothing is installed. Otherwise the release is laid
   ready. **It waits while a draft has steps** or a question is open, also over a restart.
5. Two files are renamed and all screens show the new data. No restart is needed. Your profile,
   searches, filters, open hero and unsaved note stay.
6. The profiles, readiness, playstyles, settings and drafts are read before and after, and both
   checksums are written to the log.

Nothing is ever half installed. Cancelling, closing the app or losing power leaves the data in
use as it was.

**Going back.** The version before is kept. **Go back to the previous version** uses it; the
same button then says **Use the newest again**. The version you went back from does not return by
itself, even if the sources offer it every day. Something newer may.

**A broken update on purpose.** **Try a broken update** makes four damaged releases from your
data (cut off, half of the heroes, a source that is not approved, a missing picture) and sends
them through the same check. All must be refused.

## The two-week trial
The [release plan](release_plan.md#the-update-trial) asks for 14 days in which the app manages
alone. The app counts them by the table there.

**It begins** when the owner presses **Start the trial** in Settings. That is possible in the
built Windows app, with hero data and with automatic updates on. The first day that counts is the
first on which the app then checks by itself.

| Event | Effect in the app |
|---|---|
| A check by the app itself, all sources answered | The day counts, once |
| The app is not opened | Nothing |
| A source, or all of them, cannot be reached | The day waits, and counts at the next check by the app itself in which all sources answer |
| A release is refused because its data is bad | The day does not count unless a later check succeeds. No reset |
| **Try a broken update** | No effect on the days |
| **Go back** and **Use the newest again** | No effect on the days |
| **Check for updates**, a data pack, or the importer outside the app | Back to day 0. The buttons ask first |
| An update lost something that was known | Back to day 0 |
| An update changed the player's data, or a broken one was not refused | Back to day 0 |
| **I found a wrong value** | Back to day 0 |
| The updating code changed | Back to day 0, also after a passed trial. Other changes of the app do not matter |

After a return to day 0 counting goes on with the next day, and everything else has to be shown
again too. The settings list every return with its reason.

**Passed** means: 14 counted days, one real change of the game that arrived by itself (a new
hero, or a balance change with a new date), the broken update refused, and going back tried. If
no real change comes, the trial goes on.

**The clock.** A day counts only if a source's server confirms the PC's time within 3 hours. A
clock that was set back adds no days, no day counts twice, and a wrong clock is named on the
screen. Correcting the clock puts everything right.

**What the owner still judges.** Whether the values are right. The app notices lost values, not
wrong ones.

## Where it is kept
In the user data folder, `%LOCALAPPDATA%\DraftIqE7`, so it survives updates and reinstalling of
the app, and has nothing to do with the format of the database:

| File | Holds |
|---|---|
| `updates\state.json` | Last checks, what waits, what was given up |
| `updates\log.json` | The last 300 entries |
| `updates\trial.json` | The trial |
| `updates\warfare.json` | What the publisher's notices said about the Warfare Rules |
| `hero_data\heroes.json`, `heroes.previous.json` | The version in use and the one before |
| `hero_data\heroes.next.json` | A checked version that waits |
| `import_cache\` | Last usable files of the sources |

A damaged file is renamed to `….damaged.json`, a new one is begun, and the settings say so. The
switch for automatic updates is a setting in the database.

## For developers
- **A new kind of data** is a class with the methods of `updates.channel.Channel`. Put it in the
  place of its `Included` in `MainWindow._channels`. Slow work belongs in `find`, which runs in the
  background; `activate` must be instant. Say in `MainWindow._use` which screen shows it.
- **A channel that reads another one's files** names it in `follows`. It is then checked after every check of that one
  as well, whatever came of it.
- **A new screen** is one line in `MainWindow._add_pages`:
  `self.add_page("Library", lambda: LibraryPage(self._repo, self.catalog, self.pictures, ...))`.
  After an update it is made again. Methods it may have: `load`, `show_profile`, `state`,
  `restore`. A screen that can take new data itself is given with `renew=`.
- **A new section in the settings** is one line:
  `self.settings_page.add_section("Display", ...)`.
- **After any change to** `updates/`, `ingest/` (except `rta.py`), `data_pack.py` or
  `models/hero.py` run `python -m draftiqe7.updates.revision` with `src` on the path. A test
  fails otherwise. The checksum tells a running trial that the code has changed.
- **A new source** also needs its address in `ADDRESSES` in `ingest/fetch.py`. Any other address
  is refused, also when an approved server points to it.

## Not built
The signed route: a public data repository, a publishing job and its second key. They were
[parked](../ROADMAP.md#updates-m6) with the public release. Checking a file signed by the owner is
part of M13A.
