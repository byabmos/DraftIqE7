# DRAFTIQᴱ⁷ engineering roadmap

What is built, in which order, and when each step counts as done. Which of it belongs
to which release is in the [release plan](docs/release_plan.md).

Approved by the project owner on 2026-12-22. It extends `CLAUDE.md` and
`PROJECT_BRIEF.md`, which still apply.

## Now (2026-12-25)

| Version | What | State |
|---|---|---|
| 0.9.0 | Everything built so far, to try | **Used by the owner in 12 whole RTA drafts**: 4 won, 6 lost, 2 without a result. [51 findings](docs/execution/owner_feedback_0.9.md) |
| 0.9.2 | Smoother, narrow windows, updates over the old version | **Installed by the owner over 0.9.0**, runs smoothly on a 4K monitor and in small windows |
| 0.10 | Live mode, advice for the whole team, readiness and speeds from the gear ([plan](docs/execution/assignments/v010.md)) | **Used by the owner in 15 drafts** (2026-12-25): 10 won, 4 lost, 1 open. [17 findings](docs/execution/owner_feedback_0.10.md) |
| 0.11 | Warfare Rules, Battle Rules of a Mock Battle, the playstyle as the base of everything, the opponent's playstyle, reasons everywhere, Team Formation and how to play it ([plan](docs/execution/assignments/v011.md)) | **Handed to the owner** (2026-12-25), checked on Windows with a copy of their data and over 0.10.0 |
| 0.11.1 | Skills and passives count before every pick and final ban, and Ban Protection goes to the hero the team rests on ([G18 to G20](docs/execution/owner_feedback_0.10.md)) | **Used by the owner** since 2026-12-25; checked on Windows with a copy of their data and over 0.10.0. Research on how heroes are played: 109 of 394, not in the app yet |
| 0.12 | Arena mode, [new, simpler look](docs/design/redesign.md) with the startup guide and a practice draft, news, the hour of the figures, nicknames ([plan](docs/execution/assignments/v012.md)) | **Built** (2026-12-25), version 0.12.0. **Handed to the owner** (2026-12-25), checked on Windows with a copy of their data and over 0.11.1 |
| 0.12.1 | Arena by places and for Auto; every skill of every hero read; who is kept from the front; usual builds and speeds of the opponent; who moves after whom; skills maxed and awakened; suggestions thought through to the end, with a checker ([findings](docs/execution/owner_feedback_0.12.md)) | **Built** (2026-12-26), examined three times by a strict critic on the owner's own drafts: "Yes, this may go to the owner to try". **Handed over** on 2026-12-26, not yet tried by the owner |
| 0.12.2 | One report with the whole draft: every suggestion with its reasons, places and the plan, also the day after | **Handed to the owner** (2026-12-26), checked on Windows over 0.12.1 and with a copy of their data |
| 0.12.3 | Patch notes that open after every update; the tester version (reports, questions and wishes as one file, a zip to hand out: [how](docs/tester.md)) with a full-screen tutorial; a finished draft is never deleted by Undo; testers go their own way and say why (questions in and after the draft, in the Library) | **Built** (2026-12-26). Whole test run: 3,590 passed, 2 skipped, 1 over its time limit under load (alone it passed three times of three). Built on Windows (`fd1cf73`): self-check and package check passed, installer and tester zip made. Open: the update over 0.12.2 and "Why?" looked at on Windows. The owner sees it first. The advice of 0.12.2 lost two real matches and is being rebuilt ([H27](docs/execution/owner_feedback_0.12.md)); the tester version says so |
| 0.13 | All skills understood and used in every mode; the mathematics of a battle; learning from own drafts, Arena results and the own last matches; usual builds and how good the own gear is (F18, F57); RTA terms (F55) | After the tester version |
| v1.0 | What testing shows put right, "who to gear next", final check of every requirement, 14-day update trial | After that |
| Later: phones and web | Web page first, then Android and iOS, for the household only | Idea recorded, to be planned after 1.x |
| Beside the versions | The gear optimizer (M16), begun on the owner's word on 2026-12-25; it joins a version when it is good | **Engine done** (2026-12-26, [how](docs/gear.md)): stats exact on the owner's real file, a plan for ten heroes in about 7 seconds. Page still to be built |
| Later | Planner (v1.1), more analysis | [Release plan](docs/release_plan.md) |

## Status (reconciled 2026-12-24)

Three kinds of evidence, kept apart:
- **Tests**: 3,412 automated tests at 0.12.2. On Linux 3,410 passed and 2 were skipped. On the owner's
  Windows 11 PC 1,308 passed at 0.9.1; the display tests did not finish there and 0.9.2 was not repeated.
- **Package**: built with an installer on the owner's Windows 11 PC, checked there and started
  with a copy of their data.
- **Owner**: checks the owner did by hand on Windows and reported.

| Step | Status | Evidence |
|---|---|---|
| M1 Foundation, M2 Profiles and roster | Implemented and verified | Tests; Owner; approved |
| M3 Early Windows build | Implemented and verified | Owner: starts, saves, works offline |
| M4 Report a Bug | Implemented and verified | Tests; Owner: export, filter, masking, both forced crashes |
| M4R Rebrand | Implemented and verified | Tests; Owner: all Windows checks |
| M5 Hero database | Implemented and verified, with [known data gaps](docs/data_sources.md) | Tests; Package; Owner: Windows executable launched, hero data reviewed, checks finished (reported 2026-12-23; the build and heroes checked were not named) |
| R2 Data sources | Done for private use; permission to publish: none | [Register](docs/data_sources.md) |
| R1 Draft rules | Core rules done, not accepted yet: official evidence for all eight, and all confirmed by the owner (2026-12-24). Heroes banned for a season stay unknown | [Register](docs/draft_rules.md) |
| R4 Guild War, R5 Leagues | In progress: community leads only, nothing verified | [Vision](docs/product_vision.md), [Guild War](docs/guild_war.md) |
| R3 Knowledge base | 110 proposals in the app, **none reviewed by the owner** yet. 38 of the 43 heroes behind 90% of picks and pre-bans have a counter and a synergy proposed, most of them on weak evidence | [Proposals](docs/knowledge/README.md); a checker and two readings against the skill texts |
| M6 Updates | Built for hero data, not accepted. Missing: a run on Windows, the 14-day trial, signed files for rules and strategy (publishing is parked) | [Guide](docs/updates.md); Tests; real sources read twice; 394 heroes with 788 pictures collected |
| M7 Draft rules engine | Built, not accepted. New drafts refuse steps against the confirmed rules, older ones keep their rules and warn. **Waits for the owner's review** | Tests, both pick sides and all leagues; Owner: recording and statement |
| M8 Live draft screen, with the [visual system](docs/design/visual_system.md) | Built, not accepted. Used in 12 real drafts (2026-12-24): complete and stable, but **too much on the screen for a running match**. Live mode is being built (0.10) | Tests; Owner: 12 drafts, one bug report from inside the app |
| M9 Knowledge library | Built, not accepted. **Waits for the owner's review** of the entries | [Guide](docs/knowledge.md); Tests; independent check, repaired |
| M13A Access keys | Built, not accepted. Missing: the owner's key pair and a try on Windows. Until then the app asks for no key | [Guide](docs/access_keys.md); Tests; independent check, repaired |
| M15 Account import | Fribbels reader used by the owner in the app on Windows: 77 heroes, 871 pieces. Not accepted: speeds were not taken by default, and heroes without gear became Ready. Being repaired (0.10) | [Guide](docs/account_import.md); Tests; compared with the real file by a separate program; undo exact; Owner |
| M10 Recommendations, M11 Ban assistance | Built, not accepted. The real drafts showed an empty list once, no plan for the whole team, and a playstyle that hardly counts. Being repaired (0.10) | [How it works](docs/coach.md); Tests; 96 matches of the owner's record: 0.63, guessing is 0.5; Owner: 12 drafts |
| M12 Statistics | Built, not accepted: current figures of top players and all nine leagues, with date and matches where known. Not available: draft sequences and player tendencies | [Guide](docs/statistics.md); Tests; one full real reading; independent check, repaired |
| M13 Release | In progress. Display settings, backup, guide as a document and **installer with update, repair and uninstall** built; the owner has updated 0.9.0 to 0.9.2. The app's own updates are built but off, and never tried on Windows. Missing: guide inside the app, redesign, game icons, clean Windows account, 14-day trial | Tests; Package; Owner: install and update |
| M12A, M14, M16, M17 | Planned, after v1.0 | Research only |

| Built, but not reachable in the app | Status |
|---|---|
| [Learning core](docs/learning.md) | Tests on simulated matches only. Never used with real ones |

**Limits worth knowing**
- Suggestions need heroes marked as ready and reviewed entries. Until the owner has reviewed some,
  only the statistics of top players can support a suggestion, if switched on.
- Permission to learn from own drafts can be given in My drafts, but nothing learns yet.
- The guide is a document and not yet inside the app.

## Automation (added 2026-12-23)

Two kinds of update, kept separate:

| Kind | Content | Approval | Checks before release |
|---|---|---|---|
| **Automatic** | Permitted hero data, portraits and RTA statistics | None per release | Automated validation |
| **Verified** | Draft rules, counters, synergies, strategic guidance | Owner verifies each release | Automated validation and evidence |

For both: data is validated before it is published and again before it is
installed; a failure keeps the last working version; and no update writes to
ownership, gear readiness, speed, playstyles or settings. Data that fails
validation is never published just because no approval is needed.

Goal: the owner never types in heroes or updates statistics by hand.

| Category | How it stays current | Owner's part |
|---|---|---|
| Heroes, versions, skills, awakenings, elements, classes, balance changes | Automatic from a permitted source | None after setup |
| Portraits and unit images | Automatic with the hero channel | None after setup |
| Statistics and trends | Automatic from a permitted source | None after setup |
| Draft rules | Changes researched and drafted, then reviewed | Approve |
| Counters, synergies, strategies | Changes researched and drafted, then reviewed | Approve |

- Without a permitted source a category shows "unavailable". It is not filled by
  hand or by scraping.
- Scheduling the research for rules and strategy is set up only when the owner asks.
- The publishing job rejects suspicious data (for example missing heroes, broken
  images or a sharp drop in records), keeps the last release and reports the
  failure.

## Standing rules

- Hero facts, meta statistics, draft rules and strategy knowledge stay separate.
- Every item is labelled **Verified**, **Official** (the publisher's own text),
  **Community-sourced**, **Uncertain** or **Unknown**. Strategy entries also get
  High, Medium or Low confidence. A draft rule is verified only after the owner's check in
  the game; an official text alone is not enough ([labels](docs/draft_rules.md#what-the-labels-mean)).
- Nothing is invented. Pick or win rates alone never prove a counter.
- Collecting and passing on data follow the [data policy](docs/data_sources.md). Nothing
  from others is redistributed without permission. Unavailable data is shown as
  unavailable.
- Updates never overwrite profiles or change anything during a draft.
- Draft input is manual. The app never controls the game.
- The app may learn from permitted match results and, with consent, the player's own
  (owner's decision 2026-12-23, replacing "the app does not train itself"). It uses
  transparent statistics, stays on the PC, never reacts to a single match, and every
  version can be undone. Rules and strategy still improve only through reviewed updates.
- Planned file changes are shown before each milestone; exact test results after.
- Since 2026-12-24 commits and pushes to the development branch are allowed. Nothing goes to `main`, and nothing is released or published, without the owner's approval. Once the owner has
  approved the publishing job, its releases of permitted hero and statistics data
  need no approval each time. Code, rules and strategy still do.

## Decisions

- Only Ready heroes are recommended, plus Built if the player enables it.
  In progress, Planned and Unavailable heroes are excluded. An experimental
  setting for In progress may come later.
- Unavailability is a switch, so switching it off restores the earlier readiness.
- Six playstyles (standard, tank/turn two, aggressive/tempo, control,
  counterattack/bruiser, flexible) can be combined. They change priorities and
  never hide heroes.
- Private and non-commercial, for the owner's household only (owner's final decision
  2026-12-23). Nothing is designed or limited for a public release. What this means for
  data is in the [data policy](docs/data_sources.md).
- The v1.0 plan is approved with its criteria and its order of work. Two criteria,
  on screen shapes (20) and settings (21), were added the same day at the owner's request.
- Every installation needs its own access key, made only by the owner with a separate
  program ([design](docs/access_keys.md)).
- Built first for one user, with independent profiles for more.
- Fribbels import (M15) belongs to v1.0 if it passes tests with real export files. Aria and
  other formats come only after the same tests and the owner's agreement. The whole gear
  optimiser (M16) belongs to v1.1.
- Automatic game-data updates go through a two-week unattended trial before v1.0.
- Fribbels is optional, never required: integrate only for a real need we cannot
  reasonably meet ourselves, and only with permission. Reading a player's own save
  file (M15) is planned at the owner's request and stays optional.
- Recording your own heroes' speed is optional. Opponent speed stays unknown
  unless entered.
- Only one copy of the app runs at a time.
- **Every new or rebuilt screen is designed for all screen shapes from the start** (owner,
  2026-12-23): [part I](docs/product_vision.md#i-every-screen-shape-m10-m13-and-every-new-screen).
  The draft screen follows when M10 adds the suggestions, since its layout changes then
  anyway. M13 checks all screens.
- Display and experience settings (animations, density, remembered filters, restore defaults)
  belong to M13; each filter comes with its screen:
  [part J](docs/product_vision.md#j-display-and-experience-settings-m13-and-each-screen-with-filters).
  One settings screen, which may begin in M6 with the switch for automatic updates.
- Performance analytics belongs to M12A, on charts begun in M12, and comes after v1.0:
  [part H](docs/product_vision.md#h-performance-analytics-m12-m12a). No extra milestone.
- Every screen follows the [visual system](docs/design/visual_system.md), begun in M8. It also
  lists which later screen belongs to which milestone.
- Dark interface only: charcoal, gold and subtle purple. The light theme and its
  selector were removed in M4R (owner's decision, replacing "light and dark
  themes"). The draft screen design approved in M2 was drawn in light colours:
  its layout stands, and it is built dark.
- Automatic updates are on by default, with an off switch.
- Nothing is ever sent from the app as a bug report automatically.

## Hero portraits (added 2026-12-23)

**Now:** all 394 are collected from Smilegate's server onto each PC, for private use.

- Every hero shows its real portrait wherever heroes appear: roster, hero
  selection, live draft, recommendations and counter library.
- Portraits match by stable hero ID, never by name. Alternate versions and
  specialty changes have their own images.
- Images are cached in the user data folder, work offline, are checked for
  integrity and update through the hero channel without reinstalling.
- No invented or placeholder art is presented as a portrait.
- An empty "No portrait" frame is only a temporary state, for example when an
  image fails to download. The app counts and reports these and retries.
- Images are used only as their terms or a permission allow, and never in the
  repository, EXE or update packages unless redistribution is allowed.
- Profile data is never touched by image updates.

Delivered in M5 (storage, roster, search), M6 (updates), M8 (draft), M9 (library)
and M10 (recommendations).

**Portraits are a release requirement, not a development blocker.** M1-M12 go
ahead without them, using test images and temporary frames. Only the release
(M13) needs every hero's portrait.

**Parked with the public release.** Publishing portraits would need permission. No single
source is required. A refusal or silence moves the work to the next one ([findings](docs/data_sources.md)):

1. Smilegate, the artwork's owner: ask for unit portraits and the right to cache,
   resize and redistribute them.
2. CeciliaBot / E7Tools: only with its permission, and only if the rights to the
   artwork are also covered.
3. Smilegate's official media gallery: partial coverage, personal and
   non-commercial use with credit, unmodified. Not enough on its own.
4. Any other source that shows it has the right to grant this use.

If every route fails, the release stays open and the owner is asked to choose
what to do. Nothing is taken from game files or a site without permission.

## Research (alongside development)

| Step | Delivers | Depends on | Accepted when |
|---|---|---|---|
| R1 Draft rules | Evidence for pick sequence, first/second pick, protected picks, pre-bans, final bans, rank differences | Official or in-game evidence, including screenshots | Each rule has source, date, trust label and the owner's check |
| R2 Data sources | [Register](docs/data_sources.md) of access, reliability, licence, attribution, redistribution; draft requests | Site access, provider replies | Each source is approved, refused or pending, with evidence |
| R3 Knowledge base | Reviewed counters, synergies, compositions, balance changes, new heroes, trends, with source, date, patch, explanation, confidence, limitations | R2, M5 format | Unsupported entries are rejected; outdated ones flagged |
| R4 Guild War rules | Evidence for format, attacks, recovery, draws and buildings ([started](docs/guild_war.md)) | Official or in-game evidence | Same as R1 |
| R5 RTA leagues | Current leagues, points, promotion, decay, pre-bans per league ([started](docs/product_vision.md)) | Official or in-game evidence | Same as R1 |

## Milestones

| Step | Builds | Depends on | Accepted when |
|---|---|---|---|
| M1 Foundation | Skeleton, hero model, profile-aware database, labelled sample heroes, logging, requirements, README, build script | Approval | Saving, filtering and profile separation tests pass |
| M2 Profiles and roster | Window, profile switching, ownership, readiness, unavailability, playstyles, saved settings, draft screen design | M1 | Choices survive restarts; profiles never mix; design approved |
| M3 Early Windows build | First EXE | M2, owner's PC | Starts, saves data, works offline |
| M4 Report a Bug | Reproduction steps, app/Windows/data versions, logs, crash diagnostics, optional app screenshots, privacy filter, review screen, ZIP export | M1-M3 (draft history in M8) | Forced crash is diagnosable from the ZIP; planted private details removed; nothing sent |
| M4R Rebrand to DRAFTIQᴱ⁷ | Product name, `DraftIqE7` repository, executable and data folder, `draftiqe7` package and identifiers, logo, icon, dark-only charcoal/gold/purple interface, safe copy of existing data | M4 | Old name remains only where old data or logs need it; data from an earlier build appears unchanged, with the old folder untouched; tests pass; the Windows build passes its tests, shows the name and icon and keeps the user's data; repository renamed |
| M5 Hero database | Versioned format, stable IDs, skills, awakenings, elements, classes, portraits, attribution, fast search | M2, R2 | Bad data refused; spot checks match; new heroes arrive unowned without reinstalling; without permission shows "data not ready" |
| M6 Updates | Four channels, schedule, Updates screen, offline cache, signing, rollback | M5; hosting for live use | See "Updates" below |
| M7 Draft rules engine | Versioned rules for picks, protection, bans, ranks, undo | R1, M1 | Each verified scenario tested, first and second pick separately; a draft keeps its starting rules version; unverified rules are not enforced |
| M8 Live draft screen | Both teams, first/second pick, pre-bans, final bans, undo, keyboard search | M5, M7 | Real drafts can be replayed quickly and mistakes corrected. With unverified rules, picks can still be recorded and are labelled |
| M9 Knowledge library | Searchable counters, synergies, compositions; roster filter; additions, corrections, withdrawals, patch history | R3, M5, M6 | Evidence and trust labels show; balance changes flag entries; corrections keep history |
| M10 Recommendations | Roster, readiness, playstyle, both teams, synergy, counters, composition, likely responses, statistics, speed and turn order where evidenced | M2, M8, M9 (M12 adds statistics) | One eligibility check runs before scoring; each suggestion shows reasons, weaknesses, alternatives and information used; missing data named |
| M11 Ban assistance | Explained pre-ban and final-ban advice | R1, M9, M10 | Only legal final-ban targets; no rank-specific advice without verified rules |
| M12 Statistics and trends | Permitted connectors, rank, season, sample size, source, time, snapshot history | R2 permission, M6 | Old or missing figures labelled; trends only between comparable snapshots. Without permission, reported as not delivered |
| M12A Account and match history | Linking the player's own STOVE match history, checking and changing the link, saved matches beyond the last 100, personal performance ([details](docs/product_vision.md#a-account-and-match-history-m12a)) | M5, M12 | The player confirms the profile and can unlink or change it; every item in part A is shown with date and sample size or named as unavailable; data stays on the PC; no other player's history is collected |
| M13A Access keys | Key check in the app; a separate key maker for the owner; revocation list ([design](docs/access_keys.md)) | M2 | A valid key for this installation opens the app, offline; a copied, changed, expired or revoked key does not, and the app says why; profiles are never locked away or lost; no build of the app contains the key maker or the private key |
| M13 Release | Consistent layout, screen scaling, empty and error states, documentation, final EXE | M1-M12, missing data declared | Automated tests and owner's checklist pass on Windows 10 and 11 x64, including offline |
| M14 Guild War Assistant | Separate from RTA: manual entry of both enemy defence teams, attack teams with alternatives and explanations, no hero reused between the two attacks, building and fortress priorities, round and hero availability tracking, history and results | M5, M10, M13, R4 | Verified rules only, including recovery and draws; owned and ready heroes only; both attacks never share a hero; popularity, hold rates and solutions appear only from licensed data; RTA and Guild War data never mix |
| M15 Account import | Reading Fribbels `autosave.json` and Aria Importer exports: heroes, gear, sets, stats, artifacts, builds, locks ([details](docs/product_vision.md#c-fribbels-and-aria-importing-m15)) | M5, a real export of each | Each format has its own checked reader; bad or unknown data is refused or reported; an import is previewed and never overwrites readiness unasked |
| M16 Whole-roster gear optimiser | Sharing the account's real gear between several heroes, with priorities, targets, alternatives and a swap list ([details](docs/product_vision.md#d-whole-roster-gear-optimiser-m16)) | M15 | No item is ever given to two heroes; locks and restrictions hold; gains and losses are shown and explained; RTA and Guild War stay separate; nothing is changed in the game |
| M17 Connected intelligence | All parts of the vision working together ([details](docs/product_vision.md#g-one-connected-intelligence-system-m17)) | M10, M12A, M14, M16 | No recommendation of a hero the player does not own, cannot gear or has not marked ready; playstyle, rank and game mode count; missing parts are named, and advice still works without them |

M12A, M13A, M15, M16 and M17 were added on 2026-12-23 without changing earlier numbers. Of
these M13A belongs to v1.0, and of M15 the Fribbels part; if that fails its tests with
real files, v1.0 goes ahead without it. No v1.0 milestone depends on M16. The full
vision, with every requirement:
[docs/product_vision.md](docs/product_vision.md).

**Order.** Numbers are names, not a schedule; the "Depends on" column decides. The order
approved for v1.0 is R1 with M7, M8, M6, M12, R3 with M9, M10, M11, M15, M13A, M13. It breaks no
dependency. Compared with counting upwards, M7 and M8 come before M6, and M12 before M9
so that real results can guide the knowledge review.

M1 and M2 together complete the first milestone in `CLAUDE.md`.

## Added acceptance criteria

These add to the milestone table; nothing there is removed.

| Step | Also accepted only when |
|---|---|
| R2 | Each permission states whether automated fetching is allowed, how often, and whether data and images may be cached and redistributed |
| M5 | Portraits are matched by ID, cached and reported when missing, proven with test images. Every available permitted portrait matches the game on a sample. Format and loader work with sample data, so later milestones can be built before a source is approved |
| M6 | A test adds a new hero with its portrait to a test server and the app shows it without reinstalling or any manual step; profiles are byte-for-byte unchanged; each category, including portraits, shows its last update; **Check for Updates** works; a failed update keeps the previous data |
| M6 | The packaged app updates its own hero data and pictures, without Python or the source folder, shows progress, and uses the new data without a restart |
| M6 | **Unattended trial, two weeks** on the owner's Windows PC, as defined in the [release plan](docs/release_plan.md#the-update-trial). It ends before M13 can be accepted |
| M15 | For v1.0: the Fribbels reader passes with real, current files. The guide and the app name exactly the formats and program versions tested, and nothing else |
| M8, M9, M10 | Portraits appear on every hero shown |
| M6 | (updates, continued) Invalid data is rejected both before publishing and before installing; permitted hero and statistics releases need no approval; rules and strategy cannot be published without it; ownership, readiness, speed, playstyles and settings are unchanged after success, failure and rollback |
| M5 | Artifacts, exclusive equipment, imprints, stats, skill enhancements, buffs, debuffs and mechanics are supported, and the app says which are unknown |
| M8 | Any change to a draft, ban, roster or build updates the advice at once. The player can record results and feedback, switch the use of personal history off, and delete it |
| M10 | Five explained suggestions with confidence and sample size, enemy threats, likely replies, alternatives and a full draft review. Roster weaknesses are named. Learned playstyle never overrides the chosen one |
| M11 | Predicts likely opponent bans where evidence allows |
| M12 | Statistics by rank and season, first and second pick, pairings, matchups, pre-ban and post-ban trends, draft sequences, player tendencies, artifacts and sets, each only where licensed |
| M12 | New statistics arrive on schedule with no owner action; missed updates are shown as out of date |
| M10, M11, M12 | Rank-aware: found, chosen and target rank and the comparison bracket are kept apart; statistics of the right league are used, never one dataset for all; the player's own results are compared with that league |
| M13 | Authentic game icons for skills, artifacts, sets, effects, elements, classes and leagues where available, under the same rules as portraits. The DRAFTIQᴱ⁷ identity stays original |
| M14 | Records enemy teams seen, tracks heroes and restrictions across attacks, refuses teams the rules do not allow, and learns from the player's past attacks |
| M9, M10, M11, M12, M12A | Their screens rearrange themselves for small, standard, wide, very wide and portrait windows, each with a layout made for the shape, as set out in [part I](docs/product_vision.md#i-every-screen-shape-m10-m13-and-every-new-screen). M10 includes the draft screen. Each brings the filters that [part J](docs/product_vision.md#j-display-and-experience-settings-m13-and-each-screen-with-filters) names for it |
| M12 | Its charts are parts that M12A can reuse: exact values by mouse and keyboard, gaps shown as gaps, date and number of matches always visible |
| M12A | Everything in [part H](docs/product_vision.md#h-performance-analytics-m12-m12a), first from the drafts recorded by hand, then from the linked history. Every figure leads to its matches or its calculation; too few matches give no percentage; the two origins are never counted twice |
| M13 | All screens pass on 16:9, 21:9, 32:9, 4K, portrait and small laptop windows at 100, 125, 150 and 200% scaling: nothing clipped, overlapping, out of reach, blurred, stretched or unreadably small, no large empty areas, in both densities, and a whole draft possible by keyboard. Checked by tests, and by the owner on the monitors available |
| M13 | Settings as in [part J](docs/product_vision.md#j-display-and-experience-settings-m13-and-each-screen-with-filters): animations System, On and Off; Comfortable and Compact; choices survive a restart; restoring defaults changes no roster, draft or consent. With animations off, tests show that every state is still visible |
| M13 | Installer, first-start guidance, profile backup and restore, and a user guide, as set out in the [release plan](docs/release_plan.md) |
| M13 | No hero lacks a permitted portrait; the publishing job has run unattended for two weeks and reported a deliberately caused failure |

## Updates (M6)

Channels: hero database, RTA statistics and trends, verified draft rules,
strategy knowledge. Each shows version, data date, last checked, last successful
update, source and status.

- Check at launch (in the background), every 6 hours while open, and on
  **Check for Updates**. After a failure retry at 15 minutes, then 1 hour.
- No source is checked more often than it changes or than its terms allow. Sources
  updated daily are checked at most daily; the 6-hour check then only looks at our
  own signed channels. Statistics always show their date and are never called live.
- With automatic updates off, nothing is checked or installed unless asked.
- Installation waits until an active draft ends.
- Data needing a newer app says so and keeps the old version. Older files cannot
  be slipped back in; an approved rollback works.
- New heroes and balance changes need no reinstall. New mechanics or data formats
  may need a new app version.

### Routes by permission

| Permission | Route |
|---|---|
| Redistribution allowed | Signed package in a separate public data repository |
| Access allowed, redistribution not | Direct connection to the provider; cached only if permitted; not signed by us, so HTTPS and data validation |
| Private use only ([data policy](docs/data_sources.md)) | From the approved source straight to each PC, as the importer does now. Never passed on, so no signing or hosting |
| Neither, and terms that forbid the use | No connection; "source unavailable" with the reason |

Unpermitted data never goes into either repository, the EXE or report ZIPs. A
publication gate refuses items without recorded redistribution permission.
Withdrawn permission disables the connector by signed notice and removes cached
data if required. Provider keys are held in Windows Credential Manager.

### Signing

- The app contains only public keys. Each channel has its own signed manifest.
- Rules and strategy: the owner signs releases on their own PC. The private key
  is passphrase-protected, backed up offline and never enters GitHub or chat.
- Heroes, portraits and statistics, once a source permits redistribution: a
  second key, limited to these, held as a GitHub Actions environment secret the
  owner adds, so publishing needs no owner action. Main branch only, never
  exposed to pull requests, minimal permissions, third-party actions pinned to
  exact versions.
- GitHub pauses scheduled jobs in a public repository after 60 days without
  activity, so M6 includes a check that reports a stalled publishing job.

**Parked.** The publishing job, its second key, the public data repository and M13's
two-week run of that job assumed data for the public. By the owner's decision there is no
public release, so they are not built. The 14-day trial of the in-app updates takes their
place. Rules and strategy reviewed by the owner come with the app or as a signed file.

## Open blockers

| Blocker | Affects |
|---|---|
| Heroes banned for a season are unknown ([register](docs/draft_rules.md)) | Naming them in M7; advice in M11 |
| No reviewed counters or synergies, and no source chosen | M9, M10, M11 |
| No current Fribbels export to test with | M15, so Fribbels import in v1.0; M16 |
| No Aria export to study | Aria support, after v1.0 unless agreed |
| Smilegate: unapproved programs may count as unauthorized | A risk for every user's game account |
| Match statistics are totals, not single matches | Learning |
| Official match history is undocumented and keeps 100 matches | M12A |
| Guild War rules mostly unverified | M14 |
| Windows checks need the owner's PC | Every milestone's acceptance; M13 |
| Unsigned program: Windows may warn when it is installed or started | M13; explained in the guide |
