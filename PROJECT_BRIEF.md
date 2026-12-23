# Product brief

## Product
DRAFTIQᴱ⁷ — a roster-aware Epic Seven Real-Time Arena draft assistant.

## Purpose
Help a player make better RTA draft decisions with the heroes they own, as they are built,
in the style they play. Status is in [ROADMAP.md](ROADMAP.md), the releases and the scope of v1.0
in [docs/release_plan.md](docs/release_plan.md).

## Fixed decisions
- Recommend only heroes the player owns and has ready. Owning a hero is not being ready.
- Never invent skills, rules, statistics or counters. Say what is unknown.
- Hero facts, statistics, rules and strategy stay separate layers.
- Input is manual. The app never controls the game or changes gear.
- Personal data stays on the PC. Updates never overwrite the player's choices.
- v1.0 is a strong, complete draft coach, not a bare first version. Guild War, AI coaching,
  video analysis and mobile apps stay apart from it.

## Use
Private and non-commercial, for the owner's household only, on the owner's authorised PCs. Data
stays on each PC; an external server is never needed during a match. The fullest data that
personal use allows: [data policy](docs/data_sources.md). Each installation needs a key that only
the owner can make: [access keys](docs/access_keys.md) (planned).

## Identity
- Product name: **DRAFTIQᴱ⁷**
- Repository, executable and data folder: `DraftIqE7`
- Technical names: `draftiqe7`
- No hyphens in any of these.
- Dark interface only: charcoal background, elegant gold accents and subtle purple highlights.
  There is no light theme or theme selector.
- Look and components: [visual system](docs/design/visual_system.md). The heroes' own artwork is
  central to it, shown only from the files on the user's PC.
- Logo and icon are original artwork and use no game assets.
- Formerly "Abmos RTA Coach". Data saved under that name must keep working.

## User journey
1. Select owned heroes from a verified complete hero database.
2. Mark gear readiness for each owned hero.
3. Choose one or more playstyles.
4. Start a draft and choose whether the player or opponent has first pick.
5. Tap heroes as each side picks.
6. Receive recommendations based on owned heroes, readiness, team synergy, opponent threats, draft order, and protected-slot rules.
7. Receive pre-ban and final-ban suggestions with explanations.
8. Browse counters to any opponent hero, filtered to the player's roster and readiness.

## Learning
Learns from permitted match results and, with consent, the player's own. Local first,
explained, honest about small or old samples, reversible, and never swayed by one match.
See [docs/learning.md](docs/learning.md).

## Full vision
Account and match history, rank-aware advice, gear importing and optimising, authentic game
assets, Guild War, and all of them connected: [docs/product_vision.md](docs/product_vision.md).
Planned, not built. What belongs to which release: the release plan.

## Guild War
A separate assistant follows the release (M14). It shares the roster, not RTA's rules or data.

## Data layers
- Hero catalogue: identity, element, class, skills, awakenings, release/version, portrait reference.
- Meta snapshots: rank band, season/patch, pick/ban/win rates, sample size, source, timestamp.
- Strategy knowledge: counters, synergies, draft roles, caveats, confidence, evidence/source.

These layers must not be conflated.

## Reliability requirements
- Offline cached data.
- Online update checks.
- Signed or hash-verified update manifests.
- Data rollback on failed update.
- User profile data preserved during updates.
- Clear “unknown / unavailable” states instead of fabricated values.

## Packaging target
Windows 10/11 x64 desktop application, packaged with PyInstaller after the Python app is tested,
and installed by one self-contained installer for v1.0.
