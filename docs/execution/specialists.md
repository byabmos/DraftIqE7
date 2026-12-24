# Working with specialists

The shared context for everyone who works on DRAFTIQᴱ⁷, and how work is handed over. The state of
the work is on the [dashboard](ROADMAP_EXECUTION_LOG.md); each task is in [assignments](assignments/).

## Who decides
**The owner gives ideas; the Director thinks them through.** Not every idea belongs into the next version,
and not every wish needs a new specialist. Say so, place the idea, and keep it (owner, 2026-12-24).
**Abmos owns the product and decides.** The Engineering Director is the main Claude session: it
assigns, reviews, integrates and reports. Specialists are temporary helpers of that session; they
end with it, so only what is committed lasts. They report to the Director, never to the owner.

Since 2026-12-24 there is no outside reviewer: the owner no longer uses ChatGPT, so reports carry no
section for it. The Director turns the owner's raw thoughts into tasks, and a specialist who did not
build a part reviews it. Reports are short, in plain words, and written for the owner alone.

| Level | Example | What happens |
|---|---|---|
| 1 Routine | Failing test, screen fault, regression | Fixed and tested; the owner is not asked |
| 2 Across parts | Shared files, database format, speed | The Director plans the repair; named in the next report |
| 3 Owner | Conflicting wishes, changed approved behaviour, scope, anything that cannot be undone, privacy | Only that decision waits; the rest goes on |

Danger to data, privacy or the repository is reported to the owner at once.

## Read first
`CLAUDE.md` (binding), the milestone's rows in `ROADMAP.md`, `docs/release_plan.md`,
`docs/data_sources.md`, parts I and J of `docs/product_vision.md`, `docs/design/visual_system.md`,
`docs/requirements.md` once it exists, then the code beside your own.

## Rules for every task
- **Isolation.** Work in your own worktree and branch. Touch only the files the assignment names.
  Never push, merge, or use the owner's computer. Ask for changes elsewhere in your handover.
- **Truth.** Never invent heroes, skills, rules, statistics, tests or acceptance. Unknown stays
  unknown. Hero facts, statistics, rules and strategy are separate layers.
- **Data.** No third-party data, database, cache, secret or personal detail in a commit. Tests use
  invented heroes and temporary folders. Only M15 may change the database format.
- **Refusals.** A host that refuses automated access is left alone. No disguise, no login.
- **Code.** Small modules, plain docstrings, lines up to 100 characters. No new dependency except
  `cryptography` for M13A.
- **Screens.** Colours from `theme.py`, parts from `controls.py`; gold is the player, purple the
  opponent or focus; colour is never the only sign; everything by keyboard; nothing wider than
  1000x640 allows; a layout on purpose for small, standard, wide, very wide and portrait. Render
  the screen and look at it.
- **Tests.** Your own while working, the whole suite once at the end. Never weaken a test or a criterion.
- **Limits.** After two failed tries with one approach, change the approach. Commit after every
  working part.

## Which model for which task (owner, 2026-12-24)
Use the lightest model that does the task well, so that the shared usage limit lasts longer.

| Task | Model | Effort |
|---|---|---|
| Recommendation logic, database upgrades, access keys, hard faults, final checks | Opus | High |
| Screens, settings, installer, tests, repairs with a clear description, guides, most reviews | Sonnet | Medium, high if tricky |
| Listing, counting, comparing files, checking links, collecting test results | Haiku | Low |

- If a lighter model fails twice at a task, the next stronger one takes over with its notes.
- What a lighter model builds is tested and reviewed like everything else.
- A specialist at work keeps its model: starting again would cost more than it saves.
- Few specialists at a time once the critical path allows it. Never Max.

## Known traps
- Windows test runs have no fonts: text is about twice as wide and drawn as boxes.
- Timing tests fail when several suites run at once. Repeat them alone before judging.
- `DRAFTIQE7_REDUCED_MOTION=1` in the environment makes four movement tests fail.
- A released set of draft rules is never edited; a test compares its fingerprint.
- The window shares one smallest width between all pages, also hidden ones.

## What the team has learned
Each was a real mistake. Add new ones here, so that nobody repeats them.
- **A new file can hold old data.** 53 heroes had skill texts from before a patch, because a source never
  read a hero twice. Compare with the publisher's patch notes, not with the date of the file.
- **Legal is not good.** The first advice never broke a rule and still suggested heroes who hurt the own
  team. Judge results as a player would, not only against the criteria.
- **A small sample can lead a list.** Never rank by a rate without a known number of matches, and never
  compare a league with 50%: leagues average between 27% and 67%.
- **The size of an effect counts**, not only that there is one.
- **An unreviewed text must never look approved**, not even in a list of changes.
- **Backups, codes and saved choices can be damaged too.** Never replace a good one, never block the start.
- **Test with the control that has the focus**, with double clicks, and with long real names.
- **Correcting is part of a rule.** Enforcing one is only done when every slip can still be put right.
- **Try on real Windows early.** The installer's script had a line no text check could find.
- **A second look finds what the builder's own tests miss**: it did so in every part so far.

## Handover
Task · what was built · files · decisions · tests run with exact results · evidence (pictures, runs)
· each acceptance criterion as met, not met or needs the owner · known faults · what was not
checked · blockers · changes wanted elsewhere, with the exact code · next step · commits.

A handover is a claim. The Director reads the diff, repeats the tests and checks the criteria
before anything is integrated; another specialist reviews it.

## Assignments
Written for the session of 2026-12-24, so their folder names (`wt/…`, `tmp_…`, `herodata`, `assign/…`)
mean its scratch folder. In a new session: make a worktree per task, collect hero data with
`python -m draftiqe7.ingest --output <private folder> --no-pictures`, and never commit it.
