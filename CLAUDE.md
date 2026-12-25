# DRAFTIQᴱ⁷ — Project Instructions

## Mission
Build a reliable Windows desktop application for Epic Seven Real-Time Arena (RTA) drafting. It is a private, non-commercial project for the owner's household only; do not design or restrict it for a public release. It must work for any player account, recommend only heroes the player owns and has marked sufficiently geared, and support offline use with transparent data updates.

## Product principles
- Accuracy over confident guesses. Never invent hero skills, draft rules, statistics, counters, or pick rates.
- Keep hero facts, meta statistics, and strategic counter/synergy knowledge as separate data layers.
- Show data source, season/patch context, and last-updated time wherever relevant.
- Always work with current data. Judge how current it is by the publisher's newest patch notes, never by the date of a file or by what a source claims about itself. Data that may be out of date says so.
- Preserve player ownership, readiness, playstyle, and settings across data updates.
- Recommendations must respect ownership and readiness filters.
- The app is a draft coach, not an automated game client. Draft input is manual tap/click only.
- Use the fullest data that personal local use allows, following the data policy in `docs/data_sources.md`. Assess each source yourself. Drop one only for a specific restriction on this use, name it, and find an alternative. Never bypass an access control or describe a missing license as permission.
- Third-party data and artwork never go into the repository, the app or the installer, and never leave the household.
- The key maker for access keys and its private key stay separate from the app, the installer and the repository.
- Record provenance, license, credit and date for every data source.
- Call everything by the game's own name, exactly as the game writes it (owner, 2026-12-25): the list is in `docs/game_terms.md`.

## Planned stack
- Python 3.11+
- PySide6 desktop UI
- SQLite for local user data and cached state
- Versioned JSON for hero, meta, and strategy data; third-party data is collected on each PC, never packaged
- PyInstaller for Windows packaging

## Core features
1. Account setup: select owned heroes from the complete verified hero database.
2. Gear readiness per owned hero:
   - Ready / fully geared
   - Built / usable but improvable
   - In progress
   - Planned / not geared
   - Unavailable
3. Multi-select playstyle profile: standard, tank/turn-two, aggressive/tempo, control, counterattack/bruiser, flexible.
4. Live manual draft tracker: first-pick selection, actual current RTA pick sequence, player/opponent picks, and protected third-slot handling as verified against current in-game rules.
5. Pick recommendations: owned + eligible heroes only; explain fit, synergy, threat coverage, and trade-offs.
6. Pre-ban and post-draft ban assistance, respecting rank-specific rules and protected picks.
7. Counter library filtered by ownership and readiness.
8. Separate hero-data and RTA-meta update channels with offline cache, integrity checks, versioning, and visible update timestamps.

## Critical implementation rules
- Verify the current RTA pick/ban order and protected-slot rule before implementing the state machine. Do not infer the full sequence from memory.
- Verify rank-specific pre-ban rules before hardcoding them.
- Do not seed a fake or incomplete “full roster.” Without hero data, show an explicit data-not-ready state. Invented sample heroes exist only in the tests.
- Do not treat pick rate as a counter relationship. Meta popularity and matchup knowledge are different.
- Never recommend a hero marked Planned or Unavailable for a live draft. Built may be included only if the user enables it.
- Make all draft state transitions testable independently of the UI.
- Validate incoming update manifests, hashes, schema versions, and rollback behavior.
- Do not overwrite user-owned roster/readiness data during content updates.

## Development workflow
- Work in small, testable milestones.
- Before implementing a feature, inspect the existing project and report the files you intend to change.
- Add or update tests for every draft-rule or recommendation change.
- Run tests and report exact results. Do not claim tests passed unless they were run.
- Keep the README current.
- Keep `ROADMAP.md` true (owner, 2026-12-24): whoever merges a part or hands over a version updates its table "Now" and the status rows in the same step. A test checks that the current version stands there; the independent check before each hand-over reads the rest.
- Do not make a Windows EXE claim from a non-Windows build environment. Use a Windows build script and validate the executable on Windows 10/11 x64.

## Current milestone
The first milestone is finished. `ROADMAP.md` holds the status, order and acceptance criteria of all milestones; `docs/release_plan.md` holds the scope of v1.0. The v1.0 plan is approved: work through its order without asking again for decisions already made, document assumptions, and never weaken an acceptance criterion. Do not renumber milestones.

Never implement speculative live draft rules or fabricate meta/counter data.
