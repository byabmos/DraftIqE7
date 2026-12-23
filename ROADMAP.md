# Abmos RTA Coach roadmap

Approved by the project owner on 2026-12-22. It extends `CLAUDE.md` and
`PROJECT_BRIEF.md`, which still apply.

## Status (2026-12-23)

| Step | State |
|---|---|
| M1 | Built and audited; awaiting approval |
| M2 | Built and audited; draft screen design awaiting approval |
| R1 | Not started: needs official or in-game evidence |
| R2 | First pass done; no source approved |
| M3 onwards | Not started. Nothing has been run on Windows |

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
- The app does not train itself. Knowledge improves through reviewed updates.
- Planned file changes are shown before each milestone; exact test results after.
- Nothing is pushed or published without the owner's approval.

## Decisions

- Only Ready heroes are recommended, plus Built if the player enables it.
  In progress, Planned and Unavailable heroes are excluded. An experimental
  setting for In progress may come later.
- Unavailability is a switch, so switching it off restores the earlier readiness.
- Six playstyles (standard, tank/turn two, aggressive/tempo, control,
  counterattack/bruiser, flexible) can be combined. They change priorities and
  never hide heroes.
- Built first for one user, with independent profiles for more.
- Fribbels is optional, never required: integrate only for a real need we cannot
  reasonably meet ourselves, and only with permission.
- Recording your own heroes' speed is optional. Opponent speed stays unknown
  unless entered.
- Only one copy of the app runs at a time.
- Light and dark themes; the choice is remembered.
- Automatic updates are on by default, with an off switch.
- Nothing is ever sent from the app as a bug report automatically.

## Hero portraits (added 2026-12-23)

- Every hero shows its real portrait wherever heroes appear: roster, hero
  selection, live draft, recommendations and counter library.
- Portraits match by stable hero ID, never by name. Alternate versions and
  specialty changes have their own images.
- Images are cached in the user data folder, work offline, are checked for
  integrity and update through the hero channel without reinstalling.
- No invented or placeholder art is presented as a portrait. A missing image
  shows an empty "No portrait" frame.
- Images are used only with permission, and never in the repository, EXE or
  update packages unless redistribution is allowed.
- Profile data is never touched by image updates.

Delivered in M5 (storage, roster, search), M6 (updates), M8 (draft), M9 (library)
and M10 (recommendations). **Release (M13) is blocked until portraits are
permitted and complete, unless the owner waives this.**

CeciliaBot / E7Tools has been investigated ([findings](docs/data_sources.md)).
It is integrated only with permission, and only for what it can reliably provide.

## Research (alongside development)

| Step | Delivers | Depends on | Accepted when |
|---|---|---|---|
| R1 Draft rules | Evidence for pick sequence, first/second pick, protected picks, pre-bans, final bans, rank differences | Official or in-game evidence, including screenshots | Each rule has source, date, trust label and the owner's check |
| R2 Data sources | [Register](docs/data_sources.md) of access, reliability, licence, attribution, redistribution; draft requests | Site access, provider replies | Each source is approved, refused or pending, with evidence |
| R3 Knowledge base | Reviewed counters, synergies, compositions, balance changes, new heroes, trends, with source, date, patch, explanation, confidence, limitations | R2, M5 format | Unsupported entries are rejected; outdated ones flagged |

## Milestones

| Step | Builds | Depends on | Accepted when |
|---|---|---|---|
| M1 Foundation | Skeleton, hero model, profile-aware database, labelled sample heroes, logging, requirements, README, build script | Approval | Saving, filtering and profile separation tests pass |
| M2 Profiles and roster | Window, profile switching, ownership, readiness, unavailability, playstyles, saved settings, draft screen design | M1 | Choices survive restarts; profiles never mix; design approved |
| M3 Early Windows build | First EXE | M2, owner's PC | Starts, saves data, works offline |
| M4 Report a Bug | Reproduction steps, app/Windows/data versions, logs, crash diagnostics, optional app screenshots, privacy filter, review screen, ZIP export | M1-M3 (draft history in M8) | Forced crash is diagnosable from the ZIP; planted private details removed; nothing sent |
| M5 Hero database | Versioned format, stable IDs, skills, awakenings, elements, classes, portraits, attribution, fast search | M2, R2 | Bad data refused; spot checks match; new heroes arrive unowned without reinstalling; without permission shows "data not ready" |
| M6 Updates | Four channels, schedule, Updates screen, offline cache, signing, rollback | M5; hosting for live use | See "Updates" below |
| M7 Draft rules engine | Versioned rules for picks, protection, bans, ranks, undo | R1, M1 | Each verified scenario tested, first and second pick separately; a draft keeps its starting rules version; unverified rules are not enforced |
| M8 Live draft screen | Both teams, first/second pick, pre-bans, final bans, undo, keyboard search | M5, M7 | Real drafts can be replayed quickly and mistakes corrected. With unverified rules, picks can still be recorded and are labelled |
| M9 Knowledge library | Searchable counters, synergies, compositions; roster filter; additions, corrections, withdrawals, patch history | R3, M5, M6 | Evidence and trust labels show; balance changes flag entries; corrections keep history |
| M10 Recommendations | Roster, readiness, playstyle, both teams, synergy, counters, composition, likely responses, statistics, speed and turn order where evidenced | M2, M8, M9 (M12 adds statistics) | One eligibility check runs before scoring; each suggestion shows reasons, weaknesses, alternatives and information used; missing data named |
| M11 Ban assistance | Explained pre-ban and final-ban advice | R1, M9, M10 | Only legal final-ban targets; no rank-specific advice without verified rules |
| M12 Statistics and trends | Permitted connectors, rank, season, sample size, source, time, snapshot history | R2 permission, M6 | Old or missing figures labelled; trends only between comparable snapshots. Without permission, reported as not delivered |
| M13 Release | Consistent layout, screen scaling, empty and error states, documentation, final EXE | M1-M12, missing data declared | Automated tests and owner's checklist pass on Windows 10 and 11 x64, including offline |

M1 and M2 together complete the first milestone in `CLAUDE.md`.

## Updates (M6)

Channels: hero database, RTA statistics and trends, verified draft rules,
strategy knowledge. Each shows version, data date, last checked, last successful
update, source and status.

- Check at launch (in the background), every 6 hours while open, and on
  **Check for Updates**. After a failure retry at 15 minutes, then 1 hour.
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
- At first the owner signs releases on their own PC. The private key is
  passphrase-protected, backed up offline and never enters GitHub or chat.
- Only if a permitted daily source exists: a second key, limited to hero and
  statistics data, held as a GitHub Actions environment secret the owner adds.
  Main branch only, never exposed to pull requests, minimal permissions,
  third-party actions pinned to exact versions.

## Open blockers

| Blocker | Affects |
|---|---|
| No data source approved | M5, M12 |
| Publisher's rules on fan tools, artwork and names unread | Portraits, public repository, release |
| No permitted source of hero portraits | M5, M8-M10, M13 |
| Draft rules unverified | M7, M8, M11 |
| Public data repository not yet created | Live updates |
| Windows testing needs the owner's PC | M3, M13 |
| Unsigned EXE may trigger Windows warnings | M13 |
