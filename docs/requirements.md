# Requirements register

Everything the owner asked for, decided, corrected, rejected or postponed, in one place. It says
**what** was asked, **where** it stands and **what is missing**. How each step is built and accepted
stays in the [roadmap](../ROADMAP.md), the scope of v1.0 in the [release plan](release_plan.md).

State of 2026-12-24, 04:20 UTC, development branch at `133f836`. M6, M12, M9, R3, M15 and M13A are
unfinished in separate worktrees, so they are In progress whatever their branch already holds.
Whoever finishes a step updates its line here. Lines are never deleted: a dropped one moves to
[section 6](#6-rejected-withdrawn-excluded).

**Sources.** `12-23 18:27` is a message of the owner in the first session (2026-12, UTC). `Now 7` is
point 7 of the [record of the current session](execution/assignments/session_digest.md) by the
coordinator, `Now+` what the owner added on 2026-12-24 as passed on by the coordinator. `RC` =
release criterion, `Row` = "Added acceptance criteria" in the roadmap, `Table` = its milestone
table.

**Status words**

| Word | Means |
|---|---|
| Not started, In progress | No code, or code that is not complete or not yet on the development branch |
| Implemented | Built; no automated test covers it |
| Automated tests passed | Built and covered by tests that ran |
| Built and smoke-tested | A packaged program was started and tried |
| Independently verified | Checked by somebody who did not build it. "Owner" = by hand on Windows |
| Awaiting owner | Nothing left to build; the owner's check or answer is missing |
| Blocked | Cannot be finished without something from outside |
| Not in v1.0 | Belongs to a later release |

> **State on 2026-12-24, 10:30 UTC.** M6, M9 to M12, M13A and M15 have been integrated since this register
> was made. Entries that name a branch `work/…` mean code that is in the app now. The
> [dashboard](execution/ROADMAP_EXECUTION_LOG.md) and the [roadmap](../ROADMAP.md) say what is still missing.
> The register is checked line by line before v1.0.

## 1. Requirements of v1.0

"Checked" says who, other than the builder, has verified it. "Faults found" means the independent
check of M7 and M8 on 2026-12-24, whose findings are B17 to B26 in [section
3](#3-defects-and-corrections). Test names are files in `tests/`, code is in `src/draftiqe7/`. A
name like `work/m9` is a specialist's branch, not integrated yet.

### 1.0 The features at a glance
What each does for the player. Details and tests follow in 1.1 to 1.6.

| Feature | What it does | What the player sees | Needs | Left for v1.0 |
|---|---|---|---|---|
| Profiles and roster | Keeps owned heroes, readiness, unavailability and speed per person | Roster table, profile box | Hero database | Layouts, filters (I5, J3) |
| Hero database | Facts of 394 heroes with sources and gaps | Details beside the roster | Approved sources | Icons (M13-4), 38 doubtful texts |
| Playstyle | Sets what matters more in advice | Six cards with explanations | – | Used by nothing until M10 |
| Draft and rules | Records a draft, knows the turn, refuses illegal steps | Draft screen with both teams | Confirmed rules | B17 to B26; ten real drafts |
| My drafts | Keeps drafts, results, notes, consent | List of ended drafts | Draft | Feedback (C1), layouts (I5) |
| Updates | Keeps hero data and pictures current, goes back if wrong | Updates in the settings screen | Hero database | Finish M6; 14-day trial |
| Statistics | Rates with league, sample and date | Statistics screen, charts | Updates | Finish M12 |
| Library | Counters, synergies, compositions with evidence | Library screen, review one by one | R3, the owner's review | Finish R3 and M9; review |
| Suggestions | Five explained picks from ready heroes | Cards in the draft screen | Roster, library, statistics | All (M10) |
| Ban advice | Legal pre-bans and final ban with reasons | Same place, at the ban steps | Suggestions | All (M11) |
| Fribbels import | Brings in owned heroes and gear after a preview | Import screen with undo | A real file | Finish M15; real file |
| Access keys | Opens the app only with a key for this PC | One question at first start | The owner's key maker | Finish M13A; real key pair |
| Report a Bug | Private report after a fault, a crash or a draft that made no sense: the draft with every suggestion, places, plan and own heroes | Review screen, one file | – | Nothing |
| Settings and screen shapes | One place for choices; fits every monitor | Settings screen | All screens | Most (1.4) |
| Installation | Installs, guides the first start, backs up | Installer, guidance, guide | All above | All (1.6) |

### 1.1 The 21 release criteria
Full text: [release plan](release_plan.md#v10-acceptance-criteria). RC1 to 15 come from 12-23 18:02,
16 to 18 from 18:19, 19 from 18:27, 20 and 21 from 19:50 and 20:00.

| ID | Short | Step | Where | Test | Checked | Status |
|---|---|---|---|---|---|---|
| RC1 | Ten real drafts entered, mistakes correctable | M7, M8 | `draft/`, `ui/draft_page.py` | `test_draft_ui`, `test_draft_state` | Faults found: not every mistake can be corrected (B17 to B20) | In progress: faults first, then ten drafts |
| RC2 | Rules with source, date, owner's check, both pick sides | R1, M7 | `draft/draft_rules.json` | `test_draft_rules`, `test_draft_enforcement` | Owner confirmed the rules; random use of the engine found no contradiction | Automated tests passed |
| RC3 | Never an ineligible, banned or picked hero suggested | M10 | Only the rule: `roster.py` | `test_roster` (rule only) | – | Independently verified |
| RC4 | Reasons, weakness, age, sample, unknowns | M10 | – | – | – | In progress: weaknesses and confidence being repaired |
| RC5 | Suggestions sensible in 8 of 10 drafts | M10 | – | Owner's judgement | – | In progress; then the owner judges |
| RC6 | Advice within half a second | M10 | – | – | – | Automated tests passed; the owner's PC open |
| RC7 | Updates without Python; trial passed | M6 | `work/m6` | – | – | In progress: run on Windows, then the trial |
| RC8 | Whole draft offline | M8, M10 | App has no network code yet | `test_robustness`, `test_hero_ui`; no test drives a whole draft with the network off | Owner: offline start (M4R) | Automated tests passed |
| RC9 | Fribbels import, if included | M15 | `work/m15` | On the branch, invented files | – | In progress; acceptance blocked without a current file |
| RC10 | Install, update, uninstall on Windows 10 and 11 | M13 | – | – | – | Not started |
| RC11 | Backup restored on another PC | M13 | – | – | – | Not started |
| RC12 | First use with only the guide | M13 | – | Someone from the household | – | Not started |
| RC13 | All tests on Windows and Linux; report holds the draft | All | – | 727 on Windows 11, 726 on Linux at `107399d`; `test_draft_ui`, `test_diagnostics` | – | In progress: repeated on the final build |
| RC14 | Known gaps in the guide | M13 | – | – | – | Not started |
| RC15 | No outside data in repository, program, installer; credits shown | M13 | `ui/roster_page.py` (credit) | `test_packaging` checks the repository's file names only | – | In progress |
| RC16 | Every ban suggestion legal and explained | M11 | – | – | – | Legal: independently verified. Quality: being repaired |
| RC17 | Reviewed knowledge for heroes of 90% of picks and pre-bans | R3, M9 | `work/r3`, `work/m9` | – | – | Awaiting owner: 110 proposals to review |
| RC18 | Playstyle changes order, never eligibility | M10 | – | – | – | Independently verified |
| RC19 | Works only with a key for that installation | M13A | `work/m13a` | On the branch | – | Awaiting owner: key pair |
| RC20 | Every screen in every shape and scaling | M9 to M13 | Nothing clipped; no rearranging yet | `test_visuals` (sizes, large text) | – | In progress |
| RC21 | Settings kept; nothing lost without animations | M13 | Follows Windows only | `test_motion` | – | Not started |

### 1.2 Finished steps

| ID | Requirement | Source | Where | Test | Checked | Status |
|---|---|---|---|---|---|---|
| M1 | Skeleton, database with profiles, logging, build script | Table | `db/`, `logging_setup.py` | `test_database`, `test_logging`, `test_profiles` | Owner, approved | Independently verified |
| M2 | Profiles, ownership, readiness, unavailability as a switch, six playstyles, saved settings | Table; 12-22 20:19 | `roster.py`, `ui/roster_page.py`, `ui/playstyle_page.py` | `test_profiles`, `test_roster`, `test_ui` | Owner, approved | Independently verified |
| M2-1 | Playstyle explained on hover, and kept visible while chosen | 12-22 21:03 | `ui/playstyle_page.py` | `test_ui_polish` | Owner | Independently verified |
| M2-2 | A failed save is reported; one running copy; database copied before an upgrade | 12-23 00:05 | `ui/saving.py`, `db/database.py` | `test_robustness` | Owner (M4R) | Automated tests passed |
| M3 | First Windows program | Table | `build_windows.bat` | – | Owner | Built and smoke-tested |
| M4 | Report a Bug: steps, versions, logs, crash details, optional picture, privacy filter, review, ZIP; nothing sent | Table; 12-22 20:30 | `diagnostics.py`, `privacy.py`, `ui/report_dialog.py` | `test_diagnostics`, `test_privacy`, `test_report_ui` | Owner, both crashes | Independently verified |
| M4-1 | Draft in the report, without the note | Table (M8) | `draft/report.py` | `test_draft_ui` | – | Automated tests passed |
| M4R | New name and dark look; old data copied, old folder untouched | 12-23 03:47, 03:57 | `branding.py`, `migration.py` | `test_rebrand` | Owner, all Windows checks | Independently verified |
| M5 | Checked hero format, stable IDs, skills, awakenings, search, attribution; "data not ready" | Table | `models/hero.py`, `catalog.py`, `ingest/` | `test_hero_data`, `test_ingest`, `test_hero_search` | Owner, 12-23 18:02 | Independently verified |
| M5-1 | All playable heroes and versions, no monsters or unreleased ones | 12-23 14:01 | `ingest/merge.py` | `test_ingest` | Owner | Independently verified |
| M5-2 | Artifacts, exclusive equipment, imprints, effects, enhancements; unknown ones named | Row; 12-23 06:21 | `models/hero.py`, `ui/hero_panel.py` | `test_hero_data`, `test_hero_ui` | – | Automated tests passed, with [known gaps](data_sources.md#coverage-checked-record-by-record-2026-12-23) |
| M5-3 | Portrait of every hero, by ID, cached, counted when missing | Row; 12-23 00:18 | `portraits.py`, `ui/pictures.py` | `test_hero_ui`, `test_ingest` | Owner; which heroes were compared was not named | Independently verified |
| M5-4 | One details panel for every hero, nothing left out | 12-23 15:12 | `ui/hero_panel.py` | `test_hero_ui` | Owner | Independently verified |
| M5-5 | Source, date and disagreements of every fact; profiles never touched | 12-23 14:01 | `ingest/` | `test_ingest`, `test_hero_data` | – | Automated tests passed |
| M5-6 | The player's own picture collection can be used | 12-23 14:01 | `ingest/images.py`, only with the source folder and Python | `test_ingest` | – | Automated tests passed; see C6 |
| M5-7 | New heroes arrive unowned, without reinstalling | Table | Data pack or importer; needs a restart | `test_hero_ui` | – | Automated tests passed; without a restart: M6 |
| R2 | Each source approved or refused, with evidence and terms | Table, Row | [Register](data_sources.md) | Unapproved sources are refused: `test_hero_data` | – | Implemented |
| LRN | A separate, honest learning core: consent, small samples, going back, never one match | 12-23 06:21, 14:01 | `learning/`, not used by the app | `test_learning` | – | Automated tests passed; use: v1.x |

### 1.3 Steps under way or open

| ID | Requirement | Source | Step | Where | Test | Checked | Status |
|---|---|---|---|---|---|---|---|
| R1 | Each rule with source, date, label and the owner's check | Table | R1 | [Rules](draft_rules.md) | `test_draft_rules` | Owner: recording and statement, Now 5, 8, 10 | Awaiting owner (acceptance) |
| M7-1 | Versioned rules; a draft keeps its version; unverified ones not enforced; first and second pick apart | Table | M7 | `draft/` | `test_draft_state`, `test_draft_enforcement` | Turn order and versions held; B18, B21 found | In progress |
| M7-2 | Overlapping pre-bans allowed, both count, shown twice, no warning | Now 8 | M7 | `draft/state.py` | `test_draft_enforcement`, `test_draft_warnings` | Owner confirmed the rule | Awaiting owner |
| M8-1 | Both teams, pre-bans, final bans, undo, keyboard search | Table | M8 | `ui/draft_page.py` | `test_draft_ui`, `test_draft_choices` | Owner: build, data and look of `4f26a64`; faults found since | In progress: B17 to B26, then ten real drafts |
| M8-2 | Results recorded; own history switched off and deleted | Row | M8 | `ui/draft_history.py` | `test_draft_ui`, `test_drafts_db` | – | Automated tests passed |
| M8-3 | **Feedback** recorded | Row; 12-23 06:21 | M8, M10 | Only a free note per draft | – | – | Not started, see C1 |
| M8-4 | A change of draft, ban, roster or build updates the advice at once | Row; 12-23 06:21 | M8, M10 | Roster changes already reach the list | `test_draft_ui` (list only) | – | Not started |
| M8-5 | Premium dark look, large artwork, light animations, cohesive screens | 12-23 19:00, 19:38 | M8 | `ui/theme.py`, `controls.py`, `cards.py`, `motion.py` | `test_visuals`, `test_motion` | Owner: look approved, Now 4 | Independently verified |
| POR | Portraits on every hero shown | Row; 12-23 00:22 | M8, M9, M10 | Roster, draft, My drafts done | `test_draft_ui`, `test_hero_ui` | – | In progress: library, advice |
| M6-1 | New hero with portrait appears without reinstalling, restart or Python; progress shown | Rows | M6 | `work/m6` | – | – | In progress |
| M6-2 | Four channels, each with version, data date, last check, last success, source, status | 12-22 20:36; "Updates" | M6 | `work/m6` builds the hero channel | – | – | In progress |
| M6-3 | At launch, every 6 hours, by button; on by default, can be switched off; retry after 15 minutes, 1 hour | "Updates" | M6 | `work/m6` | – | – | In progress |
| M6-4 | Never during an active draft | 12-22 20:24 | M6 | `work/m6` | – | – | In progress |
| M6-5 | Checked before use; last good release kept; going back works; older files not slipped in | Rows | M6 | Check, loss limit and last good release exist in `models/hero.py`, `ingest/` | `test_hero_data`, `test_ingest` | – | In progress |
| M6-6 | Ownership, readiness, speed, playstyles, settings identical after success, failure and going back | Rows; 12-23 00:25 | M6 | Import never opens the database | `test_ingest`, `test_hero_data` | – | In progress |
| M6-7 | 14-day trial with one real change and one broken update | Row; 12-23 18:27 | M6 | [Rules](release_plan.md#the-update-trial) | – | – | In progress; then 14 days of the owner |
| M6-8 | Rules and strategy only after the owner's approval | Rows; 12-23 00:25 | M6, M9 | Rules come with the app | `test_draft_rules` | – | In progress, see C7 |
| R3 | Counters, synergies, compositions with source, date, reason, confidence, limits; unsupported refused, old ones flagged | Table; 12-22 20:19 | R3 | `work/r3` | – | – | In progress |
| M9 | Library: search, roster filter, trust labels, corrections with history, patch flags, screens for every shape | Table, Rows | M9 | `work/m9` | On the branch | – | In progress |
| M10-1 | Uses roster, readiness, playstyle, both teams, synergy, counters, composition, likely replies, statistics | Table; 12-22 20:24 | M10 | – | – | – | Not started |
| M10-2 | Speed and turn order, where evidenced | Table; 12-22 20:24 | M10 | Own speed is stored; nothing uses it | – | – | Not started, see C8 |
| M10-3 | Five suggestions with confidence and sample; threats, replies, alternatives, full draft review; roster weaknesses | Row; 12-23 06:21 | M10 | – | – | – | Not started |
| M10-4 | Learned playstyle never overrides the chosen one | Row | M10 | Principle in [learning](learning.md) | – | – | Not started |
| M11 | Pre-ban and final-ban advice, only legal targets; likely opponent bans where evidenced | Table, Row | M11 | – | – | – | Not started |
| M12-1 | Statistics by league and season with sample, source, date, history; old ones labelled; trends only between comparable ones | Table, Row | M12 | `work/m12` | On the branch | – | In progress |
| M12-2 | First and second pick, pairs, matchups, pre-ban and ban trends, artifacts, sets, where available | Row | M12 | `work/m12` | On the branch | – | In progress |
| M12-3 | Draft sequences and player tendencies | Row; 12-23 06:21 | M12 | No permitted source found ([research](rta_research.md)) | – | – | Blocked: to be reported as not delivered |
| M12-4 | New statistics by themselves; missed ones shown as out of date | Row | M12, M6 | `work/m12` offers the check; M6 must call it | – | – | In progress |
| M12-5 | Charts as reusable parts, exact values by mouse and keyboard, gaps as gaps | Row | M12 | – | – | – | In progress |
| RNK | Found, chosen, target rank and comparison bracket kept apart; the right league's statistics | Row; 12-23 15:12 B | M10 to M12 | `work/m12` `stats/rank.py` | On the branch | – | In progress; own results against the league: see K6 |
| M13A | Separate key maker; key per installation; expiry; revocation; offline; profiles never lost | Table; 12-23 18:27 | M13A | `work/m13a` ([design](access_keys.md)) | On the branch | – | In progress |
| M15 | Fribbels file read, previewed, undone; unknown content reported; nothing chosen by hand overwritten; only tested versions named | Table, Row; 12-23 18:16 | M15 | `work/m15` | On the branch | – | In progress; acceptance blocked without a real, current `autosave.json` |
| M15-1 | Imported builds apart from experimental ones; correction by hand | 12-23 18:02 | M15 | `work/m15` | On the branch | – | In progress |
| M13-1 | Installer without administrator rights, progress, clear errors | Row; 12-23 18:02 | M13 | – | – | – | Not started |
| M13-2 | First-start guidance, help, user guide with troubleshooting | Row | M13 | – | – | – | Not started |
| M13-3 | Backup and restore of profiles | Row; 12-23 18:02 | M13 | Only a copy before an upgrade | – | – | Not started |
| M13-4 | Game icons for skills, artifacts, sets, effects, elements, classes, leagues, where available | Row; 12-23 15:12 E | M13 | Reachability seen, nothing collected | – | – | Not started |
| M13-5 | No hero lacks a permitted portrait | Row | M13 | 394 of 394 on 2026-12-23 | `test_ingest` (counts gaps) | – | In progress: repeated on the final build |
| M13-6 | Final program passes the owner's checklist on Windows 10 and 11, offline too | Table | M13 | – | – | – | Not started |

### 1.4 Every screen shape and settings
[Part I](product_vision.md#i-every-screen-shape-m10-m13-and-every-new-screen) (12-23 19:50) and
[part J](product_vision.md#j-display-and-experience-settings-m13-and-each-screen-with-filters)
(12-23 20:00). Tests that exist: `test_visuals`, `test_motion`, `test_ui`.

| ID | Requirement | Step | Today | Status |
|---|---|---|---|---|
| I1 | Nothing clipped or out of reach, any window size | All | Holds from 1000×640 to 5120×1440, large text included | Automated tests passed |
| I2 | Pictures in proportion and sharp | M8 | Never stretched or enlarged | Automated tests passed |
| I3 | Draft screen rearranged for five shapes | M10 | Two steps only: icons, preview | Automated tests passed |
| I4 | Library and statistics made for every shape | M9, M12 | On the branches | Automated tests passed |
| I5 | Roster, details, playstyle and My drafts rearranged | M13 | One layout each | Not started |
| I6 | Cards and text larger on large displays | M10, M13 | Space goes to more heroes | Not started |
| I7 | Side panels can be folded away | M10, M13 | Hero details can be closed | Not started |
| I8 | 100, 125, 150, 200% scaling on real monitors | M13 | 150% looked at | Not started |
| I9 | Full keyboard use kept | All | Draft and roster | Automated tests passed |
| J1 | Animations System, On, Off; every sign stays | M13 | Follows Windows | Not started |
| J2 | Comfortable and Compact, at once, still legible | M13 | One density; many sizes stand outside `theme.py` | Not started |
| J3 | Roster filters: readiness, rarity | M13 | Name, element, class, owned exist | Not started |
| J4 | Draft filters: element, class; **never filtered at the start** | M10 | None | Automated tests passed |
| J5 | Library and statistics filters | M9, M12 | On the branches | Automated tests passed |
| J6 | Useful filters remembered per profile and screen; always visible; one step to clear | M9 to M13 | Nothing remembered | Not started |
| J7 | Restore defaults touches no roster, playstyle, draft, note or consent | M13 | – | Not started |
| J8 | An unreadable setting falls back; the app still starts | M13 | Only for the last profile and window size | Not started |
| J9 | One settings screen, begun in M6 | M6, M13 | `work/m6` | Automated tests passed |

### 1.5 Found only in the conversation or in older versions
Each has a proposed home. None of them changes an existing criterion.

| ID | Requirement | Source | Step | Today and what is missing | Status |
|---|---|---|---|---|---|
| C1 | The player can say whether a suggestion was helpful, and the app keeps it | 12-23 06:21; the M8 row still says "results **and feedback**" | M10 | `learning.md` was reworded from "feedback" to "notes" in `2414545`. Missing: one click per suggestion, stored with the draft | Automated tests passed |
| C2 | The trial has a defined start; its count survives restarts, reinstalling and upgrades; a changed clock or damaged file is safe | Now 16 | M6 | In the specialist's task, not in the release plan | In progress |
| C3 | Runs well with 4 GB memory (8 recommended), old dual-core processors, integrated graphics | Now 17; 12-23 06:21, 19:38 | M13 | No document names the figures, no test measures memory or start | Not started |
| C4 | Updates screen also shows updates that are ready, why one failed, whether a source is reachable, and **Update now** | 12-22 20:24 | M6 | The roadmap lists only status and "Check for Updates" | In progress |
| C5 | A visible sign while something loads | 12-23 19:38 | M6 | Import shows a waiting cursor only | Automated tests passed |
| C6 | Own pictures can be added from the packaged app | 12-23 14:01 | M6 | Works only with `--pictures-from` and Python | Not started |
| C7 | A file of rules or knowledge signed by the owner can be opened in the app | 12-22 20:36 | M6, M9 | `work/m13a` can check one; nobody loads it into rules or library | Not started |
| C8 | Advice respects own speed, Warfare Rules and Support Heroes, or says it does not | Table M10; [rules](draft_rules.md#unknown-or-not-built-in) | M10 | Missing in the task of M10 | Automated tests passed: it says it does not consider them |
| C9 | The installer finds an older installation, a running copy and too little space | 12-23 18:02 | M13 | In the release plan, not in the criteria | Not started |
| C10 | Main dashboard | 12-23 19:00 | M12A | Placed with analytics, since it needs real matches | Not in v1.0 |

### 1.6 Installation (12-23 18:02, Now+)

| ID | Wish | v1.0 or later | Today and what is missing | Status |
|---|---|---|---|---|
| IN1 | System check: Windows version, 64-bit, free space, running copy, older version | v1.0, M13 | Only a second copy is refused at start | Not started |
| IN2 | Prerequisites found, and installed only when needed | v1.0 needs none: Python, Qt and the C++ runtime are inside the program | To confirm on a Windows PC that never had development tools. Installing parts from the internet: later, only if one is ever needed | Not started |
| IN3 | No Python for the player | v1.0, M6 | True for the program; collecting hero data still needs it | In progress |
| IN4 | First-start guidance | v1.0, M13; offering the hero data: M6 | A line of text when no data is there | Not started |
| IN5 | Safe creation and upgrade of the database | v1.0, done | All or nothing, copy before an upgrade: `test_database`, `test_robustness` | Automated tests passed |
| IN6 | Updating over an older version and uninstalling keep the profiles | v1.0, M13 | Data stands apart from the program | Not started |

## 2. Confirmed decisions

| ID | Decision | Date and source |
|---|---|---|
| D1 | Name DRAFTIQᴱ⁷; repository, program, folder `DraftIqE7`; code `draftiqe7`; no hyphens; data of "Abmos RTA Coach" keeps working | 12-23 03:47 |
| D2 | Logo and name are original and never replaced by game artwork | 12-23 15:12 E |
| D3 | A focused draft coach: roster, heroes, draft help. Concept pictures are inspiration, not a list of features | 12-23 01:23 |
| D4 | Private, not commercial, only the owner's household. No friends, sale or public release | 12-23 18:27 |
| D5 | Python 3.11+, PySide6, SQLite, versioned JSON, PyInstaller; no other libraries, except `cryptography` for M13A | `CLAUDE.md`, Now 1 |
| D6 | Hero facts, statistics, rules and strategy stay separate layers | `CLAUDE.md` |
| D7 | Dark only: near-black, gold = player, purple = opponent or focus; colour never the only sign | 12-23 03:57, 19:00 |
| D8 | Artwork central, never stretched or blurred, shown only from files on the PC | 12-23 19:00 |
| D9 | Animations light, never block typing, follow reduced motion | 12-23 19:38 |
| D10 | Order 1-2-2-2-2-1, five picks each; third pick protected; one final ban each | Now 10, [rules](draft_rules.md) |
| D11 | Two pre-bans each in every league; the same hero may be pre-banned twice and is shown twice; nobody can pick it | Now 8, 10 |
| D12 | A hero picked by one side cannot be picked by the other | Now 10 |
| D13 | A publisher's text makes a rule Official; only the owner's check makes it Verified; only Verified is enforced | Now 5, `107399d` |
| D14 | Saved drafts keep their rules version; released versions are never edited | `107399d` |
| D15 | Only owned, Ready heroes are suggested; Built only if switched on; never In progress, Planned, Unavailable | 12-22 20:19 |
| D16 | Unavailable is a switch; the earlier readiness comes back | 12-22 20:19 |
| D17 | Six playstyles, combinable; they change the order, never hide heroes | 12-22 20:19 |
| D18 | Real heroes only; sample heroes only in tests | 12-23 14:01 |
| D19 | Popularity or win rate alone never proves a counter | 12-22 20:24 |
| D20 | Claude researches counters, the owner reviews each entry; unsupported stays unknown | 12-22 20:19 |
| D21 | Learning: on the PC, with consent, explained, reversible, never from one match | 12-23 06:21 |
| D22 | No universal statistics for all ranks | 12-23 15:12 B |
| D23 | Fullest data that private use allows; a source is dropped only for a named restriction; no barrier bypassed | 12-23 18:27 |
| D24 | Others' data and artwork never in the repository, program, installer or outside the household | 12-23 18:27, Now 1 |
| D25 | Permitted hero data and statistics update by themselves; rules and strategy need the owner | 12-23 00:25 |
| D26 | Updates on by default, can be switched off, wait for the end of a draft, never touch profiles | 12-22 20:36 |
| D27 | 14-day trial, days counted as in the release plan | 12-23 18:27 |
| D28 | One key per installation, made only by the owner in a separate program; no licence server | 12-23 18:27 |
| D29 | Everything stays on the PC; nothing is ever sent, no reports either | 12-22 20:30 |
| D30 | Input by hand only; gear in the game is never changed | `CLAUDE.md`, 12-23 15:12 D |
| D31 | Fribbels optional; its import is in v1.0 only if it passes with real files; the player picks the file | 12-22 20:52, 12-23 18:16, Now 18 |
| D32 | Whole-roster gear optimiser in v1.1 | 12-23 18:16 |
| D33 | Windows 10 and 11, 64-bit; works offline; one self-contained installer per user | 12-23 18:02, 18:27 |
| D34 | Milestones are never renumbered, criteria never weakened | 12-23 18:27 |
| D35 | Guild War is separate from RTA, after the release | 12-23 06:21 |
| D36 | Commits and pushes to the development branch are allowed since 2026-12-24; never `main`, no force-push, no history rewriting, no release | Now 12 |
| D37 | On the owner's PC only the project folder; no search in personal folders; the real database is never a test database | Now 13 |
| D38 | Passwords, tokens and private keys are never asked for or stored in the repository | 12-22 20:40 |

### 2.1 The owner as a player (Now+)
Starting points from the owner's earlier description, **not rules**: never written into the code, always
changeable per profile. They were not in any document or in the first session.

| ID | Point | Step | Today and what is missing | Status |
|---|---|---|---|---|
| P1 | Late game, PvP and RTA first, standard playstyle, decent gear, little very fast gear | M10, M13 | Playstyle and speed can be entered. Suggestions must not count on speed the player has not entered | Not started |
| P2 | Hero roles: opener, damage dealer, bruiser, tank, support, debuffer, crowd control; **a hero may have several** | R3, M9, M10 | `work/m9` holds one free text per hero and entry. Missing: this fixed list, several per hero, reviewed like other knowledge | Not started |
| P3 | The app teaches why: kits, counters, synergies, drafting | M9, M10 | Skill texts and playstyle explanations exist | In progress |
| P4 | Account first: the player's own heroes decide | M10 | One eligibility rule in `roster.py`; nothing uses it for advice yet | Not started |
| P5 | Sources named: Epic7Tools, Epic7RTAStats | R2 | Checked, both not used: the first forbids copying into an app, the second offers no data access ([register](data_sources.md)) | Implemented |

## 3. Defects and corrections

| ID | Reported | Problem | Fixed | Tested | Checked, accepted |
|---|---|---|---|---|---|
| B1 | 12-23, audit | Failed saves unnoticed; start-up crash without message; two copies at once; no copy before an upgrade | `1e31112` | `test_robustness` | Owner (M4R) |
| B2 | 12-23 01:29 review | Privacy filter missed secrets and paths, was slow, changed text on a second pass | `e428aa0` | `test_privacy` | Owner (M4) |
| B3 | 12-23 03:07 owner | Qt warnings after a forced crash | No fault; explained in the README, `da6684a` | `test_diagnostics` | Owner |
| B4 | 12-23 03:57 owner | A light theme existed | `602a7aa` | `test_ui_polish` | Owner |
| B5 | 12-23 14:01 owner | Invented sample heroes shown as the roster | `8b5c63e` | `test_hero_data` | Owner |
| B6 | 12-23 15:12 owner | A different large pop-up per hero; checks limited to a few heroes | `9e48e37` | `test_hero_ui`, `test_ingest` | Owner |
| B7 | 12-23, comparison | 232 skill texts out of date | `9e48e37`. **Open:** 38 texts are doubtful and say so | `test_ingest` | Not accepted singly |
| B8 | 12-23 20:41 owner | Windows build stopped: window too wide with large text (real defect), three tests assumed animations | `4f26a64` | `test_visuals`, `test_motion` | Owner built it, Now 4 |
| B9 | 12-24 owner's test drafts | Only three warnings shown, oldest first | `a99cbfd` | `test_draft_warnings` | Not yet seen by the owner |
| B10 | 12-24, same | Protected mark lost after a ban | `a99cbfd` | `test_draft_warnings` | As B9 |
| B11 | 12-24, same | "No hero fits" instead of the reason; wrong text out of turn | `a99cbfd` | `test_draft_warnings` | As B9 |
| B12 | 12-24, same | A similar name was marked for a refused hero | `a99cbfd` | `test_draft_warnings` | As B9 |
| B13 | 12-24, same | Window grew when a draft ended | `a99cbfd` | `test_draft_ui` | As B9 |
| B14 | 12-24 owner | "Protected heroes can't be banned": a ban was only warned about | `107399d`, new drafts refuse it | `test_draft_enforcement` | As B9 |
| B15 | 12-24 owner | One pre-ban below Champion, from a fan page | Two everywhere, `107399d` | `test_draft_rules` | Owner confirmed the rule |
| B16 | 12-22 audit | "Not owned" erases speed and unavailability, with no way back | **Open**, never decided | – | – |
| B17 | 12-24 independent check, serious | After a mouse click on Undo, the spaces of the next typed name undo more picks; the league box can swallow a name | `0ed9f74` | `test_draft_corrections` | Checked with the reviewer's scripts; not seen by the owner |
| B18 | Same, serious | Two heroes entered on the wrong sides cannot be exchanged in new drafts | `0ed9f74` | `test_draft_corrections` | Checked with the reviewer's scripts; not seen by the owner |
| B19 | Same, serious | An opponent's hero missing from the data stops the draft unless a wrong one is entered | `0ed9f74` | `test_draft_corrections` | Checked with the reviewer's scripts; not seen by the owner |
| B20 | Same, serious | Correcting a step widens a small window for many real names; it stays wide | `0ed9f74` | `test_draft_corrections` | Checked with the reviewer's scripts; not seen by the owner |
| B21 | Same | "Remove it" is often refused for an earlier extra pick | `0ed9f74` | `test_draft_corrections` | Checked with the reviewer's scripts; not seen by the owner |
| B22 | Same | A double click enters two heroes | `0ed9f74` | `test_draft_corrections` | Checked with the reviewer's scripts; not seen by the owner |
| B23 | Same | Ctrl+Z after a wrong correction removes the newest pick instead | `0ed9f74` | `test_draft_corrections` | Checked with the reviewer's scripts; not seen by the owner |
| B24 | Same | A failed save during a draft is not reported | `0ed9f74` | `test_draft_corrections` | Checked with the reviewer's scripts; not seen by the owner |
| B25 | Same | A late pre-ban looks like a broken rule to the end | `0ed9f74` | `test_draft_corrections` | Checked with the reviewer's scripts; not seen by the owner |
| B26 | Same, small | Misleading text for pre-banned or picked; ended drafts cannot be corrected; tight layout at 1000×640 and with 150% text; a damaged saved draft can stop the start | `0ed9f74`; **open:** the tight layout (M13) | `test_draft_corrections` | Checked with the reviewer's scripts; not seen by the owner |
| B27 | 12-24, second check | Undoing an ended draft that was opened again could overwrite or delete it | `8805eaa` | `test_draft_corrections` | Checked with the reviewer's scripts |
| B28 | 12-24, check of M12 | Heroes with about a dozen matches could lead the win rates; league rates were read against 50% | `22e76a5` | `test_stats`, `test_stats_page` | By its author; a second look comes with the final check |
| B29 | 12-24, check of M9 | An unreviewed text could appear as "Approved by you" | `51cf7a3` | `test_knowledge` | As B28 |
| B30 | 12-24, check of M13A | A damaged file ended a valid key for good | `51cf7a3` | `test_access_keys` | As B28 |
| B31 | 12-24, check of M15 | A broken backup file stopped every start; a good one could be replaced | `51cf7a3` | `test_builds_db` | As B28 |
| B32 | 12-24, check of M10, M11 | Advice ignored harm to the own team and the size of an effect; two ways to enter a wrong hero from the panel; roles wrong for 10 of 40 common heroes | **Open**, being repaired | – | – |

B17 to B26 come from the independent check of `107399d`. They count as accepted only when the owner
has used the corrected screen.

The ten saved drafts with broken rules were a deliberate test (Now 6). They are not the ten real
drafts of RC1 and are never changed.

## 4. After v1.0, and ideas

The owner's larger vision, checked against the records. "Recorded" links to the full wish.

| Item | Home | Recorded |
|---|---|---|
| Guild War assistant: two enemy defences in, two attack teams out, no hero twice; buildings, rounds, history | M14, rules in R4 | [F](product_vision.md#f-guild-war-intelligence-m14), [rules](guild_war.md) |
| RTA match history from STOVE; checking and changing the link; matches beyond the last 100 | M12A | [A](product_vision.md#a-account-and-match-history-m12a) |
| Personal pick, ban and win rates; analytics with six named charts | M12A | [H](product_vision.md#h-performance-analytics-m12-m12a) |
| Rank found by itself; own results against the league | M12A | [B](product_vision.md#b-rank-aware-rta-intelligence) |
| Meta trends | v1.0 in M12 for one season; more later in M12 | [H](product_vision.md#h-performance-analytics-m12-m12a) |
| Learning from own drafts; judging past suggestions | **v1.2**, wished by the owner on 12-24 ([task](execution/assignments/learning.md)); larger models later | [Learning](learning.md) |
| More from the Fribbels file: gear and account analysis | M16, on M15 | [C](product_vision.md#c-fribbels-and-aria-importing-m15) |
| Aria and other files | Rest of M15, each with a real file and the owner's agreement | [C](product_vision.md#c-fribbels-and-aria-importing-m15) |
| Account optimisation, gear competition between heroes, regear lists | M16 | [D](product_vision.md#d-whole-roster-gear-optimiser-m16) |
| Judging readiness from real gear | M16 (targets), M17 (in advice). The player's mark stays the player's | [G](product_vision.md#g-one-connected-intelligence-system-m17), only in part |
| Everything connected | M17 | [G](product_vision.md#g-one-connected-intelligence-system-m17) |
| Screen shapes and display settings | v1.0, see 1.4 | [I](product_vision.md#i-every-screen-shape-m10-m13-and-every-new-screen), [J](product_vision.md#j-display-and-experience-settings-m13-and-each-screen-with-filters) |
| Diagnostics | v1.0, done in M4 | Section 1.2 |
| League points, promotion, decay | R5, for M12A | [B](product_vision.md#b-rank-aware-rta-intelligence) |
| Season bans, time limits and timeouts in the draft | Idea, once their rules are known | [Rules](draft_rules.md#unknown-or-not-built-in) |
| In-progress heroes in advice, as an experiment | Idea, no milestone | 12-22 20:19 |
| Coaching text by a language model; video analysis; mobile apps; advanced machine learning | Idea, no milestone | [Release plan](release_plan.md#releases) |

### 4.1 Ideas from comparing with E7 RTA Bot (12-24)
Seen on its public pages at the owner's wish ([comparison](rta_research.md#benchmark-e7-rta-bot)). **The owner
decided on 2026-12-24: implement most of them, and be clearly better.** Later the same day the owner left
the order to the Director, so that v1.0 does not become a mess. They come in **v1.1**, after the owner has
used the app ([task](execution/assignments/planner.md), [releases](release_plan.md#releases)).

| ID | Idea | Home |
|---|---|---|
| Q1 | Quick analysis: enter both finished teams at once and read what speaks for and against each | **v1.1** |
| Q2 | Which owned hero to gear next, and which gap of the roster that closes | **v1.1**, without gear data; the full form in M16 |
| Q3 | Where to place each hero after the bans | Idea, not in v1.0: no evidence about positions yet |
| Q4 | What a hero the player does not own would bring to this roster | **v1.1**. Never advice to spend |
| Q5 | Favourite heroes | **v1.1** |
| Q6 | What a suggestion would lead to in the next turn | **v1.1** |
| Q7 | A playstyle that fits the account: ready heroes, speeds, imported gear, later own results. An offer, never a change by itself (owner, 12-24) | **v1.1**, with the planner; the linked account data (M12A) makes it better |
| Q8 | Strength of each hero from its real gear, artifact and exclusive equipment, used in the advice (owner, 12-24) | **v1.1** as the first step of M16 |
| Q9 | A pick is judged by what it adds to the whole team, not hero against hero (owner, 12-24) | **0.9**, part of M10 |
| Q10 | Opening the installer again: update an older version, repair or uninstall the same one (owner, 12-24) | **0.9.1** |
| Q11 | The app updates itself (owner, 12-24). It stays private, so there is no public place to load from. Way chosen: the app looks into a folder the owner names, for example a synchronised cloud folder of the household, accepts only an installer signed with the owner's key, and offers **Update now**; then it installs over itself and opens again | **v1.0**, after 0.9 was tried; needs the owner's key pair (M13A) |

## 5. What needs the owner

| What | For |
|---|---|
| Look at the corrected warnings; accept R1, M7, M8, once B17 to B26 are dealt with | R1, M7, M8 |
| Ten real drafts, five as first pick and five as second | RC1, later RC5 and RC16 |
| Mark the real heroes as owned and ready; the database holds only two invented ones (Now 14) | M10 can suggest nothing before |
| One current Fribbels `autosave.json` | M15 |
| Review of the counters and synergies, one by one | R3, M9, RC17 |
| 14 days of normal use after the updates are in | M6, M13 |
| Make and keep the key pair, passphrase and offline copy | M13A |
| A Windows **10** PC (the owner's is Windows 11), a second PC or clean account, someone new to the app, the monitors in the house | RC10 to RC12, RC20 |
| Do a hero and their Specialty Change version count as one? Today they are two | R1 |
| Which heroes are banned this season, from the hero list in World Arena | R1, M11 |
| Coaching sentences: rules and figures (planned), or a language model? | M12A |

## 6. Rejected, withdrawn, excluded

| What | Why, when |
|---|---|
| Light theme and theme choice | Asked 12-22 21:03, withdrawn 12-23 03:57 |
| Friends as users | Planned 12-23 14:01 and 18:16, withdrawn 18:27, not to be reopened |
| Public release, sale, public data repository, publishing job with its own signing key | Follows from 12-23 18:27; parked in the roadmap |
| Game automation: playing for the user, reading game traffic, contact with the game | `CLAUDE.md`, 12-23 15:12 |
| Getting around logins, paywalls, encryption or technical barriers; unpacking game files | 12-23 14:01, 18:27 |
| Epic7Tools, E7 RTA Bot, slendy.gg, asset ripper, e7codex, gacha-data as data sources | Specific reasons in the [register](data_sources.md) |
| CeciliaBot's API | Forbidden without permission; only its public files are used |
| Other players' match histories | Privacy, [vision A](product_vision.md#a-account-and-match-history-m12a) |
| Aria in v1.0 | No file to study |
| Six bundled sample heroes | Replaced by real data, 12-23 14:01 |
| The ChatGPT workflow files | They belong to another project and are not missing requirements (Now+) |
| Epic7RTAStats as a data source | No data access offered. Its start page is evidence for one draft rule only |
| Scores without a shown calculation | [Vision H](product_vision.md#h-performance-analytics-m12-m12a) |

## 7. Conflicts, and what is unclear

| ID | Conflict | Resolved by |
|---|---|---|
| K1 | "The app does not train itself" (12-22) against learning as a core requirement (12-23 06:21) | The later one: transparent statistics with consent; rules and strategy still only by review |
| K2 | "Do not scrape without permission" (12-22) against the fullest private data (12-23 18:27) | The later one, D23 |
| K3 | "No push without approval" against the permission of 2026-12-24 | The later one, D36. The roadmap's standing rule still has the old text |
| K4 | Animations: "no unnecessary ones" (12-22) against a premium animated look (12-23 19:38) | Both: short, meaningful, can be switched off |
| K5 | Rows for M6 and M13 ask for a check before publishing and a two-week run of the publishing job, which is parked | The in-app trial stands in. This is a conclusion from "no public release", **not the owner's own words** |
| K6 | The roadmap wants own results compared with the league in M10 to M12, the release plan only after v1.0 | **Open.** Release plan is newer and approved; the roadmap row should name M12A for this part |
| K7 | Feedback: criterion of M8, but no code and reworded in `learning.md` | **Open**, C1. The criterion stands |
| K8 | "AI-generated coaching" (12-23 19:50) against nothing leaving the PC and nothing invented | **Open**, the owner decides |
| K9 | Heroes In progress: excluded by D15, while an import proposes In progress for new heroes | No conflict: imported heroes stay out of advice until marked ready |

**Could not be recovered**
- Points 1 to 9 of the owner's message of 12-23 15:12. Only point 10 arrived; Claude asked twice.
- Pictures of monitor layouts named on 12-23 19:50. All ten pictures received show statistics.
- The current session's own text: access was refused, so it is known only through the coordinator.

## 8. In the code without a request of their own
Small helpers, none of them a new feature. Listed so that nothing is hidden.

| What | Why it exists |
|---|---|
| Redo, swapping two picks, entering out of turn in older drafts | Correcting mistakes, RC1 |
| Free note per draft | Stands where feedback was asked, C1 |
| `DRAFTIQE7_REDUCED_MOTION`, `DRAFTIQE7_DATA_DIR`, `DRAFTIQE7_FORCE_CRASH` | Tests and support |
| `--allow-less`, `--offline`, `--refresh-pictures` of the importer | Maintenance of the data |
| Data pack for a second household PC | Household use, D4 |
