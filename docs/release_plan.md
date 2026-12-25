# Product release plan

What each release means for the player. How it is built is in the
[engineering roadmap](../ROADMAP.md). **The plan for v1.0 was approved by the owner on
2026-12-23.** Releases are planning categories, not dates.

## Purpose
DRAFTIQᴱ⁷ helps an Epic Seven player make better RTA draft decisions with the heroes
they really own, as they are really built, in the style they like to play. Anything that
does not serve this waits.

**DRAFTIQᴱ⁷ is a private project for the owner's household only.** It is not sold, published
or given to anyone else, and nothing is designed or limited for a public release. The
quality is that of a finished product all the same.

## Releases

| Release | For the player | Milestones |
|---|---|---|
| **0.9, to try** | Everything built so far in one installer: draft with suggestions, roster, library, statistics, updates, backup. The owner uses it and says what is wrong. **Nothing new is added before that** | M6 to M13A as they are, the main parts of M13 |
| **0.10, to try** | What ten real drafts with 0.9 showed ([list](execution/owner_feedback_0.9.md)): a simple live mode, never an empty list, advice for the whole team, playstyle that counts, readiness from the real gear. | M10, M11, M13, M15 |
| **0.11, to try** | [What 0.10 showed](execution/owner_feedback_0.10.md): Warfare Rules from Champion on, the playstyle as the base of everything, the opponent's playstyle, a reason under every hero, the plan for the fight with places; Mock Battles with friends | M7, M10, M11, M12 |
| **0.12, to try** | A new, simpler look with the guide inside; Arena mode, news, fresher figures, usual builds, and how good the own gear is for the way a hero is played (F57). The owner sees pictures before it is built | M10, M12, M13 |
| **Tester version** | A second edition of 0.12 ([difference](execution/assignments/v012.md)), with what the owner still finds in the normal one, as a zip with installer and readme, for people of the household; reports and wishes from inside the app | M13 |
| **v1.0** | A dependable coach for a whole RTA draft, from pre-bans to the last ban. 0.9 with what the owner found put right, "who to gear next" (F36, moved here from v1.1), the rest of M13 and the 14-day trial | M6 to M12, Fribbels part of M15, M13A, M13 |
| v1.1 | The player's own match history by link: the last 100 matches with picks, bans and results, on this PC only, opponents without names; what works for this player. Then the [planner](execution/assignments/planner.md): check of two whole teams, what a new hero would bring, a playstyle that fits the account, the next turn, favourites; how strong each hero is by its real gear ([step 1](product_vision.md#d-whole-roster-gear-optimiser-m16)) | Addition to M10 |
| v1.2 | [Learning from own drafts](execution/assignments/learning.md). It needs about 30 matches per finding; the match history brings the first 100 | More of M12 |
| v1.3 | The whole-roster gear optimiser | M16 |
| v1.x | [Performance analytics](product_vision.md#h-performance-analytics-m12-m12a): first from the drafts recorded in the app, then from the linked match history; results compared with one's league; learning from own drafts | M12A, more of M12 |
| Later | Guild War assistant; everything connected | M14, M17 |
| Later: phones and web | The coach beside the game on a phone: web page first, then Android, then iOS (F54). For the household only | New project; shares logic, rules and data |
| Ideas, no milestone yet | Advanced AI coaching, video battle analysis | To be defined first |

**How new ideas are handled** (owner, 2026-12-24: "it doesn't mean everything I'm saying should be pumped
into version 1"). Every idea is kept. The Director places it by three questions: does it help within a
draft, does it need something that does not exist yet, and would it delay the first real use? The owner
can always change the place.

## v1.0 scope

### Essential: without it, it is not a draft coach

| What | Milestone | Smallest version that is still good |
|---|---|---|
| Correct draft rules, first and second pick, protected pick, bans by league | R1, M7 | Unverified rules are labelled and not enforced |
| Live draft screen with portraits, search, undo | M8 | A full draft entered as fast as it happens |
| Counters and synergies, reviewed, with evidence | R3, M9 | The heroes most used in current RTA first; the rest say "no reviewed entry" |
| Five explained picks from owned, ready heroes; why a hero does or does not suit | M10 | Reasons, weaknesses, alternatives and what is unknown |
| Pre-ban and final-ban advice | M11 | Legal targets only, each explained |
| Current RTA statistics with date and sample size, the league chosen by hand | M12 | One current season. Each figure says whose matches it covers |
| Hero data that stays current without technical knowledge, from approved sources, checked, versioned and reversible | M6 | One button and automatic checks inside the app, proven by the [two-week trial](#the-update-trial) |

### Release quality: makes it trustworthy and pleasant

| What | Milestone |
|---|---|
| Import of owned heroes, builds, gear, artifacts and progress such as awakening and imprint, as far as the Fribbels file has them, with manual correction and completion. **Conditional:** only if it passes with real export files | M15 |
| Imported builds kept apart from any experimental build | M15 |
| Installer, first-start guidance, short help where it is needed, user guide with troubleshooting | M13 |
| Access keys: each installation has its own, made only by the owner ([design](access_keys.md)) | M13A |
| Backup and restore of profiles by the player | M13 |
| Consistent dark look, game icons where available | M13 |
| [Every screen shape](product_vision.md#i-every-screen-shape-m10-m13-and-every-new-screen): ultrawide, 4K, portrait and small laptop windows get their own arrangement, sharp and readable at every Windows scaling | M9 to M13 |
| [Display and experience settings](product_vision.md#j-display-and-experience-settings-m13-and-each-screen-with-filters): animations System, On or Off; Comfortable or Compact; useful filters remembered; restore defaults | M13, filters M9 to M12 |
| Plain explanations of where data comes from, how old it is and what is uncertain | M9 to M13 |
| Bug reports that include the draft | M8, M4 |

### Not in v1.0

| What | Placed | Why |
|---|---|---|
| Whole-roster gear optimiser and swap list | v1.3, M16 | Decided. Checked on 2026-12-23: no v1.0 milestone depends on it. v1.0 uses the player's present builds and readiness as they are |
| Aria and other import formats | Not planned for v1.0; possible in any release | Each needs a real file, a passed test and the owner's agreement. The import is built so that formats can be added |
| Performance analytics of the player's own matches | v1.x, M12A | Needs recorded matches to show anything true, and does not help within a draft. v1.0 already records the drafts it will use |
| Match history and automatic rank | v1.x, M12A | Undocumented service; choosing the league by hand covers the need |
| Learning from results inside the app | v1.2 | Needs hundreds of recorded matches first. v1.0 can start recording them (M8) |
| Guild War, AI coaching, video, mobile | Later | Separate products in effort; the owner wants them apart |

If Fribbels import does not pass, v1.0 goes ahead with the manual roster and claims no
import. The guide and the app name only formats and program versions that were tested.

## The update trial
Before v1.0, the app keeps its own game data current for **two weeks without help** on the
owner's Windows PC, in normal use.

| Watched the whole time | Passed when |
|---|---|
| Sources | Only sources approved by name are read; an unknown one is refused |
| Every check and its result | Last check, last success, source, age and any failure are visible in the app |
| Validation | Every update passes the format, loss and picture checks before use |
| Versions | Each installed release has a version and date, and the app lists what changed |
| The player's data | Profiles, readiness and settings compared before and after every update: identical |
| Labels | Fan-made data keeps its label; doubtful texts are marked. Rules, counters and strategy never change without the owner's review |

It must also contain:
- **at least one real change of game data**, such as a new hero or a balance patch. If none
  comes in 14 days, the trial goes on until one does
- **one deliberately broken update.** It is refused, the last good version stays, the app
  says so, and no profile changes. Going back to an earlier version by hand works too

**How days are counted**

| Event | Effect |
|---|---|
| A day on which the app was open and checked by itself | Counts |
| The app was not opened that day | Does not count, does not reset |
| A source was unreachable; the app reported it and recovered by itself | Counts |
| The broken update of the test, refused correctly | Counts |
| A wrong or lost value; bad data installed; an unapproved source read; a changed profile | **Back to day 0** |
| An import started by hand, or a change to the updating code | **Back to day 0** |

## v1.0 acceptance criteria
Each is checked on the final build. "Owner" means a check on Windows by the owner.

1. **Draft.** Ten real drafts, five from each pick side, are entered live or replayed
   without wrong turn order and with every mistake correctable. (Owner)
2. **Rules.** Every enforced rule has a source, a date and the owner's check, and a test
   for each pick side.
3. **Eligibility.** No test and no replayed draft ever suggests a hero that is unowned,
   not ready, unavailable, banned or picked. Built heroes appear only if the player
   switched them on.
4. **Reasons.** Every suggestion names its reasons, a weakness, the data's age and sample
   size, and what is unknown. With no evidence it says so and suggests nothing.
5. **Usefulness.** In at least eight of the ten drafts, for at least four of the player's
   five picks, the owner finds one or more of the suggestions sensible and can tell from
   the text why. (Owner's judgement)
6. **Speed.** Advice refreshes within half a second of a change on the owner's PC.
7. **Data.** From the installed app, without Python: hero data updates and a new hero
   arrives unowned. The [two-week trial](#the-update-trial) has passed. (Owner)
8. **Offline.** A whole draft works with the network off.
9. **Import, if included.** Real, current Fribbels files are previewed and imported; unknown
   content is reported; nothing chosen by hand is overwritten unasked. Only tested formats
   and versions are named. If it is left out, nothing in the app or guide promises it.
10. **Installation.** Install, start, update over an older version and uninstall work on
    Windows 10 and 11 x64 for a user without administrator rights. Profiles survive all
    of them. (Owner)
11. **Recovery.** A backup restored on a second PC or a clean account gives the same
    profiles.
12. **First use.** Someone who has not seen the app gets from installing to a first
    suggestion with only the guide. (Someone from the household)
13. **Tests.** All automated tests pass on Windows and Linux; a bug report from a draft
    holds the draft and no planted private detail.
14. **Honesty.** Known gaps are listed in the guide.
15. **Nothing passed on.** Installer, program and repository contain no hero data, pictures
    or statistics from others, checked by an automated test. Sources and credits are shown
    in the app.
16. **Bans.** In all ten drafts every pre-ban and final-ban suggestion is legal and
    explained.
17. **Knowledge.** Reviewed counters and synergies exist for the heroes that make up 90% of
    picks and pre-bans in the current season's top-player statistics (43 heroes on
    2026-12-23).
18. **Playstyle.** Changing it changes the ranking, never who is eligible.
19. **Access.** The app works only with a key made for that installation. Neither installer
    nor program contains the key maker or the private key. A revoked key stops working once
    the PC receives the new list.
20. **Screens.** Every screen is usable, with nothing clipped, overlapping, blurred or
    stretched, on 16:9, 21:9, 32:9, 4K, portrait and small laptop windows at 100, 125, 150
    and 200% scaling, and rearranges itself where the shape asks for it. (Added on
    2026-12-23; tests for all, the owner's check on the monitors available)
21. **Settings.** Animations, density and useful filters keep the player's choice after a
    restart. With animations off nothing essential is lost. Compact stays readable. Restoring
    defaults touches no profile data. (Added on 2026-12-23)

No criterion is lowered to make the release look finished.

## Installation
**Recommendation: one self-contained installer, per user, no administrator rights.**

| | Self-contained | Online bootstrapper |
|---|---|---|
| Needs the internet | No | Yes, at the worst moment |
| Extra software to host | None | Every component, for ever |
| What it could save | – | Nothing: there is nothing separate to fetch |

What the app needs, checked on 2026-12-23:

| Need | Where it comes from |
|---|---|
| Python | Inside the PyInstaller build |
| Qt 6 (only three of its modules are used) | Inside the build |
| Visual C++ runtime | Inside the Windows Qt package itself |
| Windows 10 or 11, 64-bit | Must be there. The oldest supported Windows 10 version is to be confirmed |
| Java, Epic Seven, Fribbels | **Not needed** |

So there are no components to detect, update or reinstall. The installer checks the
Windows version, free space, a running copy and an older installation, shows progress,
and explains errors with a next step. This should be confirmed on a Windows PC that has
never had development tools.

Hero data and pictures are not in the installer. An access key controls who can use the
app; it does not protect files inside an installer. On the first start each PC collects
its own copy (about 140 MB) or opens a data pack from another household PC.

## Decisions (owner, 2026-12-23)

| Topic | Decision |
|---|---|
| Audience | The owner's household only. No friends, no public release, no sale |
| Data | The fullest data that personal local use allows; a source is dropped only for a specific restriction ([data policy](data_sources.md)) |
| Access | A separate key maker that only the owner has |
| Scope | The 21 criteria above; the 20th and 21st were added the same day, after the approval |
| Updates | The 14-day trial above |
| Imports | Fribbels in v1.0 if it passes with real files; others after tests and agreement |
| Gear optimiser | Whole feature in v1.1 |

**Assumptions made on the way.** Criterion 19 and M13A record the access keys in testable
form. Key checks work offline, so a revocation reaches a PC only with its next list. M13A
comes after M15 because nothing depends on it earlier.

## Risks

| Risk | Effect | Response |
|---|---|---|
| No reviewed counter knowledge exists | Largest unknown: decides how good M10 can be | Start with the most used heroes; show real results separately from reviewed knowledge |
| Draft rules differ by league or change | Wrong advice | Versioned rules with source and date (M7) |
| Statistics cover top players | Misleading for lower leagues | Always say whose matches; official figures per league where possible |
| Sources are small fan projects that may stop or change | Data gets old | Several sources, last good release, visible age |
| Smilegate's policy says unapproved programs may count as unauthorized | A risk to the game account that no key removes | No contact with the game client; said plainly in the guide |
| The private key for access keys is lost or copied | New keys impossible, or made by others | Passphrase, offline copy, and a way to replace it with an update |
| Only one person tests on Windows | Late surprises | Small Windows checks at the end of each milestone |

## Remaining work for v1.0
Rough, from what past steps took. M4 was about 1,450 added lines within two hours; the
real hero import about 2,300 in under an hour, research, tests and documents included
(Git commit times). "Claude" is working time including tests; the owner's time comes on top and will
decide the calendar.

| Workstream | New lines, with tests | Claude, hours | Certainty | Owner's part |
|---|---|---|---|---|
| Draft rules (R1, M7) | 800–1,200 | 0.5–1 | Medium | Screenshots of drafts; confirm each rule |
| Draft screen (M8) | 1,200–1,800 | 1–1.5 | Medium | Try real drafts |
| In-app updates (M6, without publishing job) | 1,000–1,500 | 1–1.5 | High: the importer exists | The two-week trial |
| Statistics (M12, v1.0 part) | 800–1,200 | 0.5–1 | Medium | – |
| Knowledge review and library (R3, M9) | 1,000–1,500 | 3–6, mostly research | **Low** | Review entries: the largest share |
| Recommendations and bans (M10, M11) | 1,500–2,300 | 1.5–2.5 | Low to medium | Judge real drafts |
| Fribbels import (M15, v1.0 part) | 600–1,000 | 0.5–1 | Medium, once files exist | Real, current export files |
| Access keys (M13A) | 600–1,000 | 0.5–1 | High | Keep the private key safe |
| Release quality and installer (M13) | 1,000–1,500 | 1–2 | Medium | Windows 10 and 11 checks |
| Every screen shape (M10, M13) | 400–800 | 0.5–1 | Medium | A look at each monitor in the house |
| Settings, density and filters (M9 to M13) | 300–600 | 0.5–1 | Medium | Try both densities |
| **Total** | **9,200–14,400** | **10.5–19.5** | | |

The trial adds at least 14 days to the calendar, but can run while M9 to M11 are built, so M6
should not come last. Assumes no change of source formats and one round of corrections per
milestone. By size, about 5,400 lines of application code exist; by purpose, the draft
coach itself had not begun when this was estimated.

## Where work stands
The [engineering roadmap](../ROADMAP.md#status-reconciled-2026-12-23) shows what is done
and what comes next. Order: R1 with M7, M8, M6, M12, R3 with M9, M10, M11, M15, M13A, M13.
