# Product brief

## Product
DRAFTIQᴱ⁷ — a roster-aware Epic Seven Real-Time Arena draft assistant.

## Status
Milestones M1 to M4R are complete, including the rebrand to DRAFTIQᴱ⁷, checked on Windows.
**M5, the hero database,** has all 394 playable heroes and portraits once imported; Windows and
in-game checks remain. Its requirements and all later milestones are in [ROADMAP.md](ROADMAP.md).

## Use
Private and non-commercial, for one household. Data stays on each PC; an external server is
never needed during a match.

## Identity
- Product name: **DRAFTIQᴱ⁷**
- Repository, executable and data folder: `DraftIqE7`
- Technical names: `draftiqe7`
- No hyphens in any of these.
- Dark interface only: charcoal background, elegant gold accents and subtle purple highlights.
  There is no light theme or theme selector.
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
Planned, not built.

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
Windows 10/11 x64 desktop application, packaged with PyInstaller after the Python app is tested.
