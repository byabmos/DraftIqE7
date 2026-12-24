# Command dashboard

The one place that says where the work on v1.0 stands. What counts as done is in the
[roadmap](../../ROADMAP.md) and the [release plan](../release_plan.md); how the work is organised is in
[specialists](specialists.md). **Updated 2026-12-24, 01:10 UTC.**

| | |
|---|---|
| Version | 0.1.0, on the way to v1.0 |
| Branch | `claude/nifty-mayer-9yttyt`; `main` is not touched |
| Order | `R1 → M7 → M8 → M6 → M12 → R3 → M9 → M10 → M11 → M15 → M13A → M13` |
| Position | M7 and M8 integrated. Next to integrate: M6 |
| v1.0 milestones | 12 in the order: 3 integrated, 6 in progress, 3 not started, **0 accepted** |
| Not in v1.0 | M12A, M14, M16, M17 |

## Milestones
Words: Not started, In progress, Implemented, Tested, Verified (by someone else), Integrated,
Awaiting Abmos, Blocked, Accepted.

| Milestone | Status | Evidence | Review |
|---|---|---|---|
| R1, M7 Draft rules | Integrated `107399d`, tested, awaiting Abmos | Windows 727, Linux 726 + 1 skipped; build started | Running |
| M8 Draft screen | Integrated `a99cbfd`, tested, awaiting Abmos | As above; alone on Linux 630 + 1 skipped | Running |
| M6 Updates | In progress | – | – |
| M12 Statistics | In progress | – | – |
| R3 Research | In progress | – | – |
| M9 Library | In progress | – | – |
| M10, M11 Advice and bans | Not started; wait for M6, M12, M9 | – | – |
| M15 Fribbels import | In progress. Acceptance blocked without a real file | – | – |
| M13A Access keys | In progress | – | – |
| M13 Release | Not started; comes last | – | – |

## Tasks

| ID | Task | Specialist | Priority | Waits for | Owns | Status |
|---|---|---|---|---|---|---|
| T1 | [M6](assignments/m6.md) | Updates | 1 | – | `updates/`, `ingest/`, main window, settings | Working |
| T2 | [M12](assignments/m12.md) | Statistics | 1 | – | `stats/`, statistics screen, charts | Working |
| T3 | [M9](assignments/m9.md) | Library | 1 | – | `knowledge/`, library screen | Working |
| T4 | [R3](assignments/r3.md) | Research | 1 | – | `docs/knowledge/` | Working |
| T5 | [M15](assignments/m15.md) | Import | 2 | – | `account/`, database format 4 | Working |
| T6 | [M13A](assignments/m13a.md) | Access keys | 2 | – | `access/`, `keymaker/` | Working |
| T7 | [Review of M7, M8](assignments/verify.md) | Independent reviewer | 1 | – | Nothing; reads only | Working |
| T8 | [Requirements](assignments/audit.md) | Continuity auditor | 1 | – | `docs/requirements.md` | Working |
| T9 | Integrate T1, T2, T3, T4, T5, T6, in the approved order | Director | 1 | Each task | Main window and shared files | Waiting |
| T10 | [M10 and M11](assignments/m10.md) | Coach | 1 | T1, T2, T3 | `coach/`, draft screen | Queued |
| T11 | Review of each integrated milestone | A second specialist | 1 | T9 | Nothing | Queued |
| T12 | Missing v1.0 work found by T8 | To be assigned | 1 | T8 | – | Queued |
| T13 | M13: settings, screen shapes, backup, guide, installer | Release | 2 | T9, T10 | – | Queued |
| T14 | Security, privacy, speed on weak PCs, whole journeys in the packaged app | Reviewers | 2 | T13 | Nothing | Queued |

Capacity: 8 at work on 4 processor cores. More at once would slow the tests without speeding the
work, so the next task starts when one ends.

## Quality

| Check | State |
|---|---|
| Tests | `107399d`: Windows 11, Python 3.13.17: 727 passed. Linux, 3.11 and 3.13: 726 passed, 1 only for Windows |
| Build | `107399d` built, started and closed on the owner's PC |
| Known faults | None open; the review is running |
| Data | Database unchanged, SHA-256 begins `a3d9460489e72206`; ten drafts open the same |
| Privacy | Once, before the limits were set, file names in Desktop, Documents, Downloads and AppData were listed to find the app's databases. Not repeated |

## Only Abmos can do

| What | For | Possible now |
|---|---|---|
| Ten real drafts, five from each pick side; a look at the corrected warnings | M8 | After pulling and building on the PC |
| One current Fribbels `autosave.json`, picked by Abmos | M15 | Once the import is integrated |
| Approve or reject the counters and synergies | R3, M9 | Once the library is integrated |
| 14 days of normal use | M6, M13 | Once the updates are integrated |
| Decide about "advice updates at once" in M8, or wait for M10 | M8 | Settles itself with M10 |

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
- **2026-12-24** Command structure set up: the main session is the Engineering Director. Of the named
  working methods only the skill `understanding` is here. The harness playbook, the project builder
  and the two ChatGPT notes are not in this workspace, so nobody has read them.
