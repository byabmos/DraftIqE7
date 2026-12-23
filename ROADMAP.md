# DRAFTIQᴱ⁷ roadmap

Approved by the project owner on 2026-12-22. It extends `CLAUDE.md` and
`PROJECT_BRIEF.md`, which still apply.

## Status (2026-12-23)

| Step | State |
|---|---|
| M1 | Approved; tests pass on Linux and Windows |
| M2 | Approved, including the draft screen design; tests pass on Linux and Windows |
| R1 | Not started: needs official or in-game evidence |
| R2 | Done for private use: 8 sources in use, 4 refused ([register](docs/data_sources.md)) |
| M3 | Complete: EXE builds, starts, saves settings and works offline (owner's Windows checks) |
| M4 | Complete: forced crashes diagnosable from the ZIP, private details filtered, nothing sent (tests and owner's Windows checks) |
| M4R Rebrand | Complete: repository renamed; 216 tests pass on Linux and Windows; EXE builds and launches, existing data carried over, all Windows checks passed (owner's checks) |
| M5 Hero database | **In progress:** 394 of 394 playable heroes with stats, skills and portraits; every skill text compared with a second source; one details panel for all heroes. **Open:** this version on Windows, and spot checks against the game |
| Learning foundation | Built and tested on simulated matches; not connected to the app |
| M6 to M17 | Not started |

## Implemented and planned

| Area | State |
|---|---|
| Profiles, roster, readiness, speed, playstyles | Implemented; tested on Linux and Windows |
| Failed-save warnings, database backup before upgrade | Implemented; automated tests pass on Linux and Windows |
| Privacy filter for reports | Implemented; tests passed on Linux and Windows; cannot catch every private detail |
| Report a Bug: crash capture, review screen, app screenshot, ZIP export, forced-crash test | Implemented; tested on Linux and Windows |
| DRAFTIQᴱ⁷ name, logo, icon, dark-only interface, copying data from the old folder | Implemented; tested on Linux and Windows |
| Draft history in reports | **Planned (M8). Not implemented** |
| Hero data format, validation, loader, last-good fallback, search, filters, hero details panel, portrait checks | Implemented (M5); tested on Linux only |
| Learning from matches | Foundation only ([details](docs/learning.md)); no data, not used by the app |
| Real hero data and portraits | Imported by hand on each PC ([how](docs/hero_import.md)); none in the app or repository |
| Automatic and manual updates, Updates screen | **Planned (M6). Not implemented** |
| Statistics | **Planned (M12).** Format, checks and one adapter tested on real season data; not used by the app |
| Rules, draft, library, recommendations, bans | **Planned (M7-M11). Not implemented** |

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
- Every item is labelled **Verified** (official or checked in game),
  **Community-sourced**, **Uncertain** or **Unknown**. Strategy entries also get
  High, Medium or Low confidence.
- Nothing is invented. Pick or win rates alone never prove a counter.
- No scraping or redistribution without permission. Unavailable data is shown as
  unavailable.
- Updates never overwrite profiles or change anything during a draft.
- Draft input is manual. The app never controls the game.
- The app may learn from permitted match results and, with consent, the player's own
  (owner's decision 2026-12-23, replacing "the app does not train itself"). It uses
  transparent statistics, stays on the PC, never reacts to a single match, and every
  version can be undone. Rules and strategy still improve only through reviewed updates.
- Planned file changes are shown before each milestone; exact test results after.
- Nothing is pushed or published without the owner's approval. Once the owner has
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
- Private and non-commercial, for one household (owner's decision 2026-12-23). Public
  resources may be used on that basis. Where no licence exists this is the owner's
  choice, not a permission, so nothing collected may be published. Sources whose terms
  forbid the use are not used.
- Built first for one user, with independent profiles for more.
- Fribbels is optional, never required: integrate only for a real need we cannot
  reasonably meet ourselves, and only with permission.
- Recording your own heroes' speed is optional. Opponent speed stays unknown
  unless entered.
- Only one copy of the app runs at a time.
- Dark interface only: charcoal, gold and subtle purple. The light theme and its
  selector were removed in M4R (owner's decision, replacing "light and dark
  themes"). The draft screen design approved in M2 was drawn in light colours:
  its layout stands, and it is built dark.
- Automatic updates are on by default, with an off switch.
- Nothing is ever sent from the app as a bug report automatically.

## Hero portraits (added 2026-12-23)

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

No single source is required. A refusal or silence moves the work to the next
one ([findings](docs/data_sources.md)):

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
| M13 Release | Consistent layout, screen scaling, empty and error states, documentation, final EXE | M1-M12, missing data declared | Automated tests and owner's checklist pass on Windows 10 and 11 x64, including offline |
| M14 Guild War Assistant | Separate from RTA: manual entry of both enemy defence teams, attack teams with alternatives and explanations, no hero reused between the two attacks, building and fortress priorities, round and hero availability tracking, history and results | M5, M10, M13, R4 | Verified rules only, including recovery and draws; owned and ready heroes only; both attacks never share a hero; popularity, hold rates and solutions appear only from licensed data; RTA and Guild War data never mix |
| M15 Account import | Reading Fribbels `autosave.json` and Aria Importer exports: heroes, gear, sets, stats, artifacts, builds, locks ([details](docs/product_vision.md#c-fribbels-and-aria-importing-m15)) | M5, a real export of each | Each format has its own checked reader; bad or unknown data is refused or reported; an import is previewed and never overwrites readiness unasked |
| M16 Whole-roster gear optimiser | Sharing the account's real gear between several heroes, with priorities, targets, alternatives and a swap list ([details](docs/product_vision.md#d-whole-roster-gear-optimiser-m16)) | M15 | No item is ever given to two heroes; locks and restrictions hold; gains and losses are shown and explained; RTA and Guild War stay separate; nothing is changed in the game |
| M17 Connected intelligence | All parts of the vision working together ([details](docs/product_vision.md#g-one-connected-intelligence-system-m17)) | M10, M12A, M14, M16 | No recommendation of a hero the player does not own, cannot gear or has not marked ready; playstyle, rank and game mode count; missing parts are named, and advice still works without them |

M12A, M15, M16 and M17 were added on 2026-12-23 without changing earlier numbers. They
do not hold up the release (M13). The full vision, with every requirement:
[docs/product_vision.md](docs/product_vision.md).

M1 and M2 together complete the first milestone in `CLAUDE.md`.

## Added acceptance criteria

These add to the milestone table; nothing there is removed.

| Step | Also accepted only when |
|---|---|
| R2 | Each permission states whether automated fetching is allowed, how often, and whether data and images may be cached and redistributed |
| M5 | Portraits are matched by ID, cached and reported when missing, proven with test images. Every available permitted portrait matches the game on a sample. Format and loader work with sample data, so later milestones can be built before a source is approved |
| M6 | A test adds a new hero with its portrait to a test server and the app shows it without reinstalling or any manual step; profiles are byte-for-byte unchanged; each category, including portraits, shows its last update; **Check for Updates** works; a failed update keeps the previous data |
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
| Neither or unknown | No connection; "source unavailable" with the reason |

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

## Open blockers

| Blocker | Affects |
|---|---|
| Publisher's rules read: unapproved programs may count as unauthorized, and unmodified artwork is not covered. Needs Smilegate's answer | Portraits, name, public repository, release |
| Draft rules unverified | M7, M8, M11 |
| Match statistics are totals, not single matches | Learning, M12 |
| No current Fribbels or Aria export to study | M15, M16 |
| Official match history is undocumented and keeps 100 matches | M12A |
| Guild War rules mostly unverified | M14 |
| Public data repository not yet created | Live updates |
| Windows testing needs the owner's PC | M13 |
| Unsigned EXE may trigger Windows warnings | M13 |
