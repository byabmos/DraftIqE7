# Command dashboard

The one place that says where the work on v1.0 stands. What counts as done is in the
[roadmap](../../ROADMAP.md) and the [release plan](../release_plan.md); how the work is organised is in
[specialists](specialists.md). **Updated 2026-12-24, 12:30 UTC.**

| | |
|---|---|
| Version | 0.1.0, on the way to v1.0 |
| Branch | `claude/nifty-mayer-9yttyt`; `main` is not touched |
| Order | `R1 → M7 → M8 → M6 → M12 → R3 → M9 → M10 → M11 → M15 → M13A → M13` |
| Position | All milestones are in the app in their first form. Version 0.9 for the owner to try comes next |
| v1.0 milestones | 12 in the order: 12 integrated, the last one (M13) without game icons, **0 accepted** |
| Every requirement | [Requirements register](../requirements.md) |
| Not in v1.0 | M12A, M14, M16, M17 |

## Milestones
Words: Not started, In progress, Implemented, Tested, Verified (by someone else), Integrated,
Awaiting Abmos, Blocked, Accepted.

| Milestone | Status | Commit | Independent review |
|---|---|---|---|
| R1, M7 Draft rules | Integrated, verified, awaiting Abmos | `107399d` | Met for the eight core rules |
| M8 Draft screen | Integrated, repaired twice, awaiting Abmos | `a99cbfd`, `0ed9f74`, `8805eaa` | Two rounds; all serious faults repaired |
| M6 Updates | Integrated, tested | `94c2f66` | By the Director; the final check covers it |
| M12 Statistics | Integrated, repaired | `22e76a5`, `9bc369f` | 4 serious faults, repaired |
| R3 Research | Integrated: 104 proposals, awaiting Abmos | `51cf7a3` | 4 of 47 wrong; all read again and corrected |
| M9 Library | Integrated, repaired, awaiting Abmos | `51cf7a3` | 2 serious faults, repaired |
| M10, M11 Advice and bans | Integrated, **being repaired** | `51cf7a3` | Always legal; not good enough yet |
| M15 Fribbels import | Integrated, repaired. Blocked without a real file | `51cf7a3` | No data loss |
| M13A Access keys | Integrated, repaired, awaiting the key pair | `51cf7a3` | No forgery, no leak |
| M13 Release | In progress in three parts | – | – |

## Tasks

| ID | Task | Specialist, model | Status |
|---|---|---|---|
| T10 | [Repair M10 and M11](assignments/m10.md) | Coach, Opus | Integrated `50dfd27` |
| T13a | [Display settings and layouts](assignments/m13a_display.md) | Display, Sonnet | Integrated `786109b` |
| T13b | [Backup, first start, guide](assignments/m13b_care.md) | Care, Sonnet | Integrated `9256cd6` |
| T13c | [Installer, package check, weak PCs](assignments/m13c_installer.md) | Installer, Sonnet | Integrated `df8e3f1`; tried on Windows 11 |
| T15 | [Planner](assignments/planner.md): team check, who to gear next, next turn, first to act, favourites (owner, 2026-12-24) | Coach, Opus | v1.1 |
| T16 | [Five researchers](assignments/research.md): data, how strong players draft, other tools, first use and live use, unknown rules (owner, 2026-12-24) | Sonnet; the RTA expert Opus | Done |
| T17 | [Learning from own drafts](assignments/learning.md) (owner, 2026-12-24) | Opus | v1.2 |
| T18 | [Draft screen improvements](assignments/polish.md) from the research | Sonnet | Collecting; waits for T10, T13a |
| T13d | Game icons where the sources allow them | – | Queued |
| T9 | Integrate, build and try on Windows | Director | Goes on |
| T14 | Final check: every requirement, whole journeys in the packaged app, offline, privacy | Reviewers | Queued |

## Quality

| Check | State |
|---|---|
| Tests on Linux | `4d9e40b` and the change after it: 1,713 passed, 1 only for Windows (3.13); `51cf7a3` the same on 3.11 |
| Tests on Windows 11 | `4d9e40b` and `19acee2`: 1,674 passed, none failed. `test_draft_ui` runs out of time beside other work and is repeated |
| Speed on the owner's PC | The window opens in 0.5 s with 394 heroes |
| Known faults | [Register](../requirements.md#3-defects-and-corrections), B32 above all |
| Build | `19acee2` on Windows 11: window after 2.5 s, 184 MB of memory, checked for hero updates by itself without Python, closed cleanly. `8788014` slimmed to 76 MB: self-check of all screens passed, nothing forbidden inside |
| Installer | 25 MB. Installed silently into a test folder, checked, removed again on Windows 11; saved data stayed. By hand, on Windows 10 and over an older version: open |
| Data | Checked at 11:23 UTC: SHA-256 begins `a3d9460489e72206`, unchanged. A copy was upgraded to format 4: same content, ten drafts open the same |

## Forecast (10:30 UTC, provisional)

| | Best case | Likely | Cautious | Confidence |
|---|---|---|---|---|
| M10, M11 repaired; M13 parts built | 1 hour | 2 hours | 5 hours | Medium |
| Integrated, checked, installer tried on Windows | 2 hours | 4 hours | 8 hours | Medium |
| Release candidate | 24 December, evening | 25 December | 27 December | Medium |
| v1.0 accepted | 8 January | Middle to end of January | February | Low: depends on the owner's steps |

A usage limit adds up to 5 hours each time. The 14 days start with a build on the owner's PC whose
updating code no longer changes.

## Only Abmos can do

| What | For | Possible now |
|---|---|---|
| Ten real drafts, five from each pick side; a look at the corrected screen | M8 | After pulling and building on the PC |
| Mark the real heroes as owned and ready | M10 | After importing the hero data |
| Approve or reject the counters and synergies | R3, M9 | Once the library is integrated |
| One current Fribbels `autosave.json`, picked by Abmos | M15 | Once the import is integrated |
| 14 days of normal use | M6, M13 | Once the updates are integrated |
| Create the key pair | M13A | Once access keys are integrated |
| Windows 10, a clean account, someone new to the app | M13 | With the release candidate |

Decisions, none urgent: does a hero and their Specialty Change version count as one? Should "Not
owned" keep speed and unavailability?

## Going on after an interruption
**Checkpoint, 2026-12-24, 12:30 UTC.** Everything but T18 is merged and pushed. Next, in this order:
1. Take over T18 (faster entry, nicknames): worktree `wt/w4`, branch `work/w4`; read the handover, merge,
   run the whole suite in parts (`suite.sh` in the scratch folder).
2. Set the version to 0.9.0 (`src/draftiqe7/__init__.py`), write "what changed" (About), run the suite.
3. On the PC, only in `build\claude\<commit>`: tests in small parts, build, slim down, self-check, package
   check, installer (commands in `docs/installation.md`; Inno Setup is installed for this user).
4. Start the build with a **copy** of the data; let it collect the skill texts live for the first time (T19 has
   never read its two sources live) and the statistics; compare the real database's SHA-256.
5. Give the owner the installer and a short list to try: import the optimizer file, mark ready heroes, review
   the strong entries for own heroes, enter a few drafts. **The owner's own data is upgraded at that first
   start; a checked copy is made first.** Say so beforehand.
6. Nothing new before the owner has tried 0.9. Then v1.0, v1.1 (match history by link, planner), v1.2.

Private files, only in the session's scratch folder, never in the repository: the owner's optimizer file,
96 anonymous matches, collected hero data. The owner plays in Master, so Warfare Rules do not concern them.

After a usage limit one word from the owner ("continue") is needed. Everything in a commit survives. In a new
session the `work/…` branches are gone: build what is not merged from the assignments again.

## Limits on the owner's PC (owner, 2026-12-24)
- Only the project folder. Test copies go to its `build\claude\`, which Git ignores: fetch, then
  `git archive <commit>` into `build\claude\<commit>`. The checkout itself is not changed.
- No other personal files, no search through user folders, nothing uploaded, no security setting
  changed. The app's data folder is only read or copied, for integrity checks.
- Never the real database in a test. No force-push, nothing on `main`, no release.

## Journal
- **2026-12-24** M8 and M7 committed separately and pushed. Six builders and a reviewer started, each
  in its own worktree from `107399d`.
- **2026-12-24** Build of `107399d` started on the owner's PC with a copy of the database. The 34 illegal
  steps of the ten drafts still only warn there; new drafts use rules `2026-12-24.3`.
- **2026-12-24** The app stopped all seven after a few minutes, before any had reported. Replacements
  go on from the files they left.
- **2026-12-24** The continuity auditor started as the eighth.
- **2026-12-24** Command structure set up: the main session is the Engineering Director. The ChatGPT workflow
  files belong to another project; the owner does not need them here.
- **2026-12-24** 01:12 to 04:20 UTC: the usage limit stopped all eight. All were resumed, nothing was lost.
- **2026-12-24** The review of M7 and M8 found the rules right and the draft screen faulty: two ordinary
  mouse actions damaged a draft, and four kinds of slip could not be corrected. Repaired in `0ed9f74`
  with `tests/test_draft_corrections.py`.
- **2026-12-24** The statistics host `e7api.onstove.com` allows automated reading in its robots.txt.
- **2026-12-24** A Windows run failed one test because its own temporary folder lay inside the copy. Never
  put one there.
- **2026-12-24** 04:58 to 09:21 UTC: the second pause at the usage limit. Nothing was lost.
- **2026-12-24** M6, M12, R3, M9, M15, M13A, M10 and M11 integrated. M15 and M13A came before their place in
  the order, because M10 needed the database format and finished work on a branch can be lost.
- **2026-12-24** Decided by the Director: without a checked copy, saved data is not upgraded. Heroes in a
  Fribbels file start unticked, because the file does not prove ownership.
- **2026-12-24** Windows tests now use the real Windows fonts. Before, text was measured twice as wide.
- **2026-12-24** `cryptography` was installed into the project's `.venv` on the PC, as `build_windows.bat` does.
- **2026-12-24** Inno Setup 6.7.3 installed on the PC for this user with `winget`, allowed by the owner. The
  installer's first real compile found one unreadable line; repaired in `4743201`.
- **2026-12-24** The owner added features to v1.0 after the comparison with E7 RTA Bot (T15). No milestone was
  renumbered and no criterion changed.
- **2026-12-24** The owner added learning from own drafts to v1.0 (T17).
- **2026-12-24** The owner: the Director decides the order and the number of specialists, and does not say yes
  to everything. Decided: a version **0.9 to try** comes first, with nothing new added. T15 goes to v1.1
  and T17 to v1.2. No new specialists until the owner has tried the app; those at work finish.
- **2026-12-24** `tools/check_advice.py`, 1,000 simulated drafts: against random heroes the first suggestion is
  clearly better, against the most picked hero **no gain is shown yet**. The expert found why: heroes
  suggested first who are only good as late answers. Being repaired.
- **2026-12-24** Openers and pre-bans repaired (`3124895`). In 60 rosters each, a hero hardly ever opened was the first
  suggestion 50 and 60 times before, now never. Against the most picked hero there is still no proven gain.
- **2026-12-24** T20, the fair test: advice made from the figures up to 22 December is judged on the matches
  counted after that day (newer figures minus those). The daily update of the app delivers them; no other
  access is needed. Attaching the source's project to look into its history was refused, and is not needed.
- **2026-12-24** 53 heroes had skill texts from before a patch (T19). Repair in progress, before 0.9.
- **2026-12-24** The owner gave a real `autosave.json`. All heroes, pieces, substats, sets, wearers, speeds and
  artifacts were read the same as a separate program reads them, every name was recognised, and undoing
  left the test database as before. The file stays private in the session's scratch folder. Speeds are
  Fribbels' own figures. Its version is still to be asked, so no version is named as tested yet.
- **2026-12-24** T13a (display) and T19 (skill texts) integrated; 2,032 tests passed on Linux.
- **2026-12-24** The owner gave the link to their match record. Two requests, for this record only. 96 complete
  matches confirm all draft rules ([table](../draft_rules.md#checked-against-real-matches-2026-12-24)).
  Stored privately in the scratch folder without opponents' names or numbers; the raw answer was deleted.
- **2026-12-24** T21: judge the advice on these real drafts (what it would have said, and the results), before 0.9.
- **2026-12-24** The owner's optimizer is a fork of Fribbels; its name is still to come.
- **2026-12-24** T21 done: on 96 real matches the scores tell winners from losers (0.63, guessing is 0.5);
  popularity does not (0.45). Judging for the whole team is slightly better than hero by hero, so it went in
  (`50dfd27`). Adding up plain win rates does as well (0.62): room to improve ([table](../coach.md)).
- **2026-12-24** The import names its tested version: `1.12.11-offline`, RexQian's continuation of Fribbels.
- **2026-12-24** Version 0.9.0 (`25adaaa`) built and tried on the owner's Windows 11 with a copy of the data: window
  after 2.5 s, skill texts and all statistics fetched live by the packaged app, player data unchanged, 1,324
  tests passed there; 2,077 on Linux. Handed to the owner in `build\0.9.0 to try\`. The owner is trying it.
  A copy of their data from before is in `build\safety_before_0.9.0\`.
- **2026-12-24** Wish of the owner: installing and updating must be effortless, always over the old version,
  without losing data. To do for 0.9.1: try the update over an installed 0.9.0 with a copy of real data. An
  update that fetches itself needs a private place to load it from; proposed for v1.0, not decided.
- **2026-12-24** The owner's screens: a 1080p monitor turned upright, and a 4K monitor. Resizing is made smoother
  (T22); ordinary monitors come first.
- **2026-12-24** 0.9.0 is installed on the owner's PC and opened without errors; not yet used in a draft.
- **2026-12-24** 0.9.1 (`dc69f69`, installer script of `8b8be9d`) built on Windows; installer in
  `build\0.9.1 to try\`. With separate test installers on Windows 11: 0.9.1 went over 0.9.0 in the same folder,
  a damaged installation was repaired, and choosing Uninstall removed it. Those runs were silent: the question
  "Repair or Uninstall" itself has not been looked at yet. 1,308 tests passed there, all 40 of the draft screen
  among them; `test_display` did not finish within the time limit (30 passed, none failed) and has to be
  repeated. On Linux 0.9.0 and 0.9.1 are equally fast in the same tests.
- **2026-12-24** T24, the app's own updates, merged after reading the code. Does nothing until a public key is in
  the app and a folder is named. Never run on Windows. The same public key also turns on access keys: tell the
  owner before they make it. T23, narrow windows, is being worked on.
- **2026-12-24** 0.9.2 (`156b540`): T23 merged, windows fit down to 640 wide, all five suggestions in view where a
  narrow window is high enough. Linux: 2,188 passed, 2 skipped. **To do when the owner is at the PC:** build
  0.9.2; repeat `test_display`; look at the question "Repair or Uninstall"; compare the speed with 0.9.0; try the
  app's own update with a test key. Then wait for the owner's first real drafts before adding anything.
- **2026-12-24** 0.9.2 (`156b540`) built on Windows and handed to the owner in `build\0.9.2 to try\`: self-check and
  package check passed, window after 2.6 s with a copy of the data, and a test installer went over 0.9.0 in the
  same folder. Still to do there: the test suite for 0.9.2 with `test_display`, the question "Repair or
  Uninstall" by eye, speed against 0.9.0, the app's own update with a test key.
- **2026-12-24** The owner installed 0.9.2 over 0.9.0 on their own PC: it opens and works; on the 4K monitor and in
  small windows it is smooth ("very smooth"). Not yet said: whether Repair/Uninstall was offered.
- **2026-12-24** The owner has finished the drafts with 0.9.0 and released the work. Version 0.10 begun in three parts
  (`assignments/v010.md`), with the redesign prepared beside it (`assignments/redesign.md`).
- **2026-12-25** 0.10.0 (`d013460`) handed to the owner in `build\0.10 to try\`. Linux: 2,294 passed, 2 skipped. On the owner's
  Windows 11: self-check and package check passed; a test installer went over 0.9.2 in the same folder and refused
  while the app was open; with a copy of the real data the repair set 61 speeds and 16 heroes without gear to Planned,
  left every draft alone, and its undo was exact. A copy of the data from before is in `build\safety_before_0.10\`.
  Not run there: the test suite of 0.10.0, `test_display`, the question "Repair or Uninstall" by eye.
- **2026-12-25** Found before the hand-over: the word "Health" counted as healing, so 11 heroes were called healers who do
  not heal. Repaired, all 49 healers compared with their skill texts.
- **2026-12-25** To do: with the full statistics the packaged app needs 6 to 9 seconds to open on the owner's PC, 0.9.2 as
  long as 0.10.0; from source 2 seconds with the same data. Find out whether it is the virus scanner or the reading.
- **2026-12-25** 0.11.0 (`3548bd1`) built on the owner's Windows 11, not handed over yet. Linux: 2,585 passed, 2 skipped.
  On Windows: self-check and package check passed. The build before it (`69fbc2f`) ran as a packaged app with a copy of the
  data (window after 7.3 s, closed cleanly), but its draft page never got the season's Warfare Rules; repaired in
  `3548bd1`, and with the same copy, from its source, all four rules of the season then stood in Live. **The installer in
  `build\claude\69fbc2f` has the fault and must not be given to anybody.** To do: installer from `3548bd1`, safety copy, test
  installer over 0.10.0 with the app closed. Not run there: the test suite, `test_display`. The app still says 2026-12-24 as
  its date.
- **2026-12-25** The owner asks for skills and passives to count before the pick, and for Ban Protection to go to the hero the
  team depends on most (G18, G19). First after 0.11.
- **2026-12-25** 0.11.0 (`3548bd1`) handed to the owner in `build\0.11 to try\` (SHA-256 begins cb7c910c). With the owner's app closed, a
  test installer of 0.11.0 went over 0.10.0 in a test folder: exit 0, no file of the old version left, self-check passed, the real
  database the same to the byte; the test installation is removed. The packaged app with a copy of the data left all 12 tables as
  they were. A copy from before is in `build\safety_before_0.11\`. **Slow start:** the window came after 36.7 s the first time and after
  10.6 to 12.5 s in the next three starts, slower than the 6 to 9 s of 0.10.0. The cause is not known.
- **2026-12-25** Research on how heroes are really played begun by four agents, 79 heroes in round 1 (G20).
- **2026-12-25** Skills and passives before the pick, and Ban Protection by what the team rests on (G18, G19). The log of the app now
  says how long each step of the start took. From source the app opens in about 1.5 s on Linux with one group of statistics, so the slow start on the
  owner's PC comes from the packaged program, Windows or the full data: read the new line in the log of the next build there.
- **2026-12-25** 0.11.1 (`06fd69b`) handed to the owner in `build\0.11.1 to try\` (SHA-256 begins 26e0b266), to be installed in place of 0.11.0.
  Linux: 2,596 passed, 2 skipped. Windows 11: self-check and package check passed; a test installer went over 0.10.0, no old file
  left, real database unchanged; with a copy of the data only the position of the window changed. Safety copy in
  `build\safety_before_0.11.1\`. Not run there: the test suite, `test_display`.
- **2026-12-25** Start on the owner's PC: 2.6, 3.1 and 2.6 s in three starts of the packaged 0.11.1 with a full copy of the data, about 2 s of
  it for the window. The 10 to 37 s of the night before were not seen again. What was different then is not known; the
  log now says "Opening took", so a slow start of the owner's own app can be read there.
- **2026-12-25** 0.12 in progress (`6afb78a`): 2,766 passed, 2 skipped on Linux. Tried early from source on the owner's Windows 11 with a fresh copy of the
  data (`e32d937`): format 4 became 5, none of the 11 old tables changed, the safety copy was made; Home, Arena, the suggested defence, News and Settings looked at with the
  real artwork. Found and repaired there: figures on Home were cut off in straight lines. From source it opened in 7.4 and 10.4 s, slower than the 2.6 to 3.1 s of the packaged
  0.11.1: measure again with the package. No package of 0.12 has been built yet.
- **2026-12-25** The owner uses 0.11.1: the three drafts finished since it was installed were all won. Too few to say anything.
- **2026-12-25** 0.12.0 (`c7bc0c8`) built on the owner's Windows 11, **not handed over yet**. Linux: 2,894 passed, 2 skipped. On Windows: self-check and package
  check passed, installer made (SHA-256 begins 35f1c4b0), all pages looked at with the real artwork and a copy of the data; format 4 became 5 and no old table changed but the window's
  place. To do: safety copy, test installer over 0.11.1 with the owner's app closed. Earlier builds of 0.12.0 (`dc53a55`, `0f23c59`) must not be given to anybody.
- **2026-12-25** Start: the PC was slower in the evening than at noon, also for 0.11.1. In turn, at the same moment: 0.11.1 10.0 and 9.7 s, 0.12.0 5.8 and 6.9 s. What helped: faces of the
  list, the version before and the skills are read only when needed, and no clean-up of memory while the window is built. The owner's limit is 10 s on a slow PC. What is left is Qt putting
  2,300 parts together; the next step would be to build pages only when they are opened.
- **2026-12-25** 0.12.0 (`c7bc0c8`) handed to the owner in `build\0.12 to try\` with the update check as a PDF. With the owner's app closed a test installer went over 0.11.1:
  exit 0, no old file left, 115 of 115 files, self-check passed, real database unchanged. The updated app then opened a copy of the newest data (26 drafts): format 4 became 5, its own safety
  copy made, all tables the same but the app's settings. Safety copy in `build\safety_before_0.12\`; the test installation is removed. Not run there: the test suite, `test_display`; the question
  "Repair or Uninstall" not seen by eye.
- **2026-12-26** 0.12.1 (`0dbb0dd`) handed to the owner in `build\0.12.1 to try\` with the update check as a PDF (SHA-256 of the installer begins 0bd07183). Linux: 3,322 passed, 2 skipped, 1 failed:
  `test_statistics_follow_the_league_if_the_player_says_so` looked at pick 2, where the thought-out list may hold a counter back for the protected third pick; it depended on which list was there first. Looked
  into before correcting the test: in 35 steps of real drafts the first hero left the list 8 times, each time clearly weaker by the look ahead.
  On the owner's Windows 11: self-check and package check passed; a test installer went over 0.12.0 (exit 0, no old file left, 116 of 116 files, self-check passed, real database unchanged); a copy of the
  newest data opened with all 32 drafts, only the app's settings changed. 413 tests of the new parts run there: 412 passed; `test_it_can_be_stopped_and_keeps_its_time` failed twice with 0.49 s against its 0.4 s
  (the limit for a slow PC is 1.5 s). **Found there and repaired:** the list of all hero pages (4.4 MB) was larger than the app took, so no awakened skill arrived; after it, 113 pages came in 8 minutes. The
  build before it (`c39df2d`) must not be given to anybody. Not done there: the whole suite, a draft by hand, the screens by eye, all 394 pages to the end. Safety copy in `build\safety_before_0.12.1\`.
- **2026-12-26** 0.12.2 (`0e3fb5d`) handed to the owner in `build\0.12.2 to try\` (SHA-256 of the installer begins 31777ffc). Linux: 3,410 passed, 2 skipped. On the owner's Windows 11, with their app closed by them:
  self-check and package check passed; a test installer went over 0.12.1 (exit 0, no old file left, 116 of 116 files, real database unchanged); a copy of the newest data opened in 2 s with all 32 drafts, only the app's
  settings changed. 222 tests of reports, privacy and tester parts run there: 221 passed, one compared `/` with `\` and was corrected in the test. The program and the tester zip were searched for account data: none. The tester zip
  made from this build is not to be handed out: the tutorial (H22) comes with 0.12.3. Not done there: the whole suite, a report made by hand, "Show the file" by eye, an installation from the zip. Safety copies in
  `build\safety_before_0.12.2\`.
- **2026-12-26** A board for the owner shows the agents' progress and the roadmap (private page on claude.ai, nothing of the repository's code in it).
- **Next, once the owner has tried 0.10:** 0.11 by `docs/design/redesign.md`, usual builds (F18, F57), plan for the fight
  (F48), placing (F47), RTA terms and nicknames (F55, F56).
