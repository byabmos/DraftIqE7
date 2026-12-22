# Abmos RTA Coach — Project Instructions

## Mission
Build a reliable Windows desktop application for Epic Seven Real-Time Arena (RTA) drafting. It must work for any player account, recommend only heroes the player owns and has marked sufficiently geared, and support offline use with transparent data updates.

## Product principles
- Accuracy over confident guesses. Never invent hero skills, draft rules, statistics, counters, or pick rates.
- Keep hero facts, meta statistics, and strategic counter/synergy knowledge as separate data layers.
- Show data source, season/patch context, and last-updated time wherever relevant.
- Preserve player ownership, readiness, playstyle, and settings across data updates.
- Recommendations must respect ownership and readiness filters.
- The app is a draft coach, not an automated game client. Draft input is manual tap/click only.
- Do not scrape sites or reuse datasets unless their terms and license permit it. Record provenance and licensing for every data source.

## Planned stack
- Python 3.11+
- PySide6 desktop UI
- SQLite for local user data and cached state
- Versioned JSON for packaged hero, meta, and strategy data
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
- Do not seed a fake or incomplete “full roster.” If a complete licensed dataset is not yet available, ship a clearly labelled development dataset and show an explicit data-not-ready state.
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
- Do not make a Windows EXE claim from a non-Windows build environment. Use a Windows build script and validate the executable on Windows 10/11 x64.

## First milestone
Create a clean Python project skeleton with:
- app entry point and minimal PySide6 window
- SQLite schema and persistence layer
- hero data model and explicitly marked sample data only
- ownership/readiness setup screen
- playstyle profile screen
- unit tests for database persistence and roster filtering
- requirements.txt, README.md, and build_windows.bat

Do not implement speculative live draft rules or fabricate meta/counter data in this milestone.
