# Current skill texts: read the balance notices (T19)
Needed for the version to try (0.9). Done by the data checker (W1) in worktree wt/w1, branch work/w1.
Found on 2026-12-24: 53 heroes hold at least one skill text from before a balance change, 13 of them among
the 60 most picked. Notes: scratch folder tmp_w1/REPORT.md.

Decided by the Director under the data policy (docs/data_sources.md):
- **First source: the publisher's own notices through Steam's public news service**
  (`https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=5019180&count=100&maxlength=0`, one request
  a day at most). It holds the update notices since October 2026 with Before and After tables.
- **For older notices: E7Baron's `/news` pages**, a mirror of the publisher's notices. Its robots.txt allows
  them and its credits page names no restriction on this use. That is no permission; if it objects, it stops.
  Only the six notices named in the report, once per PC, slowly, kept in the import cache.
- The notices are read on each PC. Their texts never go into the repository or the program.

Build:
1. A step after the merge in `ingest/`: for each hero and skill in a notice, use "After" if our text matches
   "Before" (ignoring spaces, punctuation and numbers written differently); leave it if it matches "After";
   otherwise keep it and mark it "changed on <date>, please check in the game". In order of date, so that a
   skill changed twice ends right. Awakened, soulburn, enhancement and exclusive equipment lines too, where
   the notice has them. Provenance and date on every changed text; the hero's `changes` get the date.
2. Remove the date test in `ingest/adapters.py` that can lose the notes.
3. A notice that cannot be read, or whose form is new, changes nothing and is reported; the loss check stays.
4. The update channel of M6 uses it, so later patches arrive by themselves within a day.
5. The app says honestly how current the skill texts are: the date of the last notice that was applied, not
   the date of the file.
6. `docs/data_sources.md`: both sources with reason, date and limits; `updates/revision.py` renewed.
Tests with invented notices only. Then one real run in the scratch folder: how many of the 53 are right now,
which are not, and which entries of `docs/knowledge/proposals.json` rest on a text that changed.
