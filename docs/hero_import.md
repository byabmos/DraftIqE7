# Importing hero data

The app contains no hero data. **It collects and updates it by itself**: see
[updates.md](updates.md). This page is about the importer behind it, which can also be run by
hand from the source folder.

## By hand on Windows
After `build_windows.bat` has run once, close the app and run:

```
.\import_hero_data.bat
```

The first run downloads about 140 MB. Then reopen the app. During the
[two-week trial](updates.md#the-two-week-trial) this puts the trial back to day 0.

### For other PCs in the household
```
.\import_hero_data.bat --pack DraftIqE7-hero-data.zip
```
Copy the ZIP and choose **Import a data pack** in the app there (Settings, Advanced, Updates). No restart is
needed. Packs contain other people's data and
artwork: use them only between PCs in your own household
([data policy](data_sources.md)).

### Options

| Option | Effect |
|---|---|
| `--pack ZIP` | Also write a data pack |
| `--pictures-from FOLDER` | Use your own pictures first: `c1144.png` or `Abigail.png` for a portrait, `c1144_s.png` or `Abigail_icon.png` for an icon |
| `--refresh-pictures` | Download pictures again |
| `--no-pictures` | Data only |
| `--offline` | Use only what was downloaded before |
| `--allow-less` | Accept data that has fewer heroes or facts than before |

## How the data is joined
1. **Smilegate's own hero list decides who is playable.** Monsters, unreleased
   heroes and test entries elsewhere are left out and reported.
2. Heroes are matched by the game's code, or by exact name (ignoring case and
   punctuation) where a source has no codes. A name that matches nothing is reported.
3. For each field the first source that has it is used: Fribbels, e7meta,
   EpicSevenBuilds, EXCOFF, Sidekick, CeciliaBot, Meowtoko.
4. Every hero records which source each field came from. Disagreements are kept as
   notes and shown in hero details.
5. Every skill text is compared with a newer collection and updated where the match is
   certain; doubtful cases are kept and noted. Effects are recognised in the texts.
   Rules and results: [data_sources.md](data_sources.md).
6. The publisher's [balance notices](data_sources.md) are applied in order of date: a text
   that is still the old one gets the new one, one that already is the new one stays, and any
   other is marked to be checked in the game. Awakened, soulburn, enhancement, cooldown and
   exclusive equipment lines too, where the notice has them. The update screen says up to which
   notice the texts follow.

Awakening bonuses are worked out from class and zodiac sign. Checked against
published stats, 359 of 394 heroes match exactly and the other 35 only exceed it.

## Safety
- A notice that cannot be read changes nothing and is listed in the report.
- One broken source is skipped by this command. The app itself uses the source's last usable
  files instead. Without the official list nothing is installed.
- Data that loses more than 2% of its heroes or of any kind of fact is refused.
- Only the addresses of approved sources are read.
- Everything passes the [format checks](hero_data_format.md) before it is installed,
  and the last good release is kept.
- Pictures are checked, stored unmodified, and named by checksum. Missing,
  unreadable and duplicated ones are listed.
- The user's database is never opened.
- `hero_data\import_report.json` lists coverage, gaps and disagreements.

## Adding a source
Write an adapter in `src/draftiqe7/ingest/adapters.py`, add it to `ADAPTERS`, add its
ID to `APPROVED_SOURCES` and its address to `ADDRESSES` in `ingest/fetch.py`, and record
its terms in [data_sources.md](data_sources.md).
