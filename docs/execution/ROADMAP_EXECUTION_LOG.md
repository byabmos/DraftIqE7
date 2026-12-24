# Command dashboard

The one place that says where the work on v1.0 stands. What counts as done is in the
[roadmap](../../ROADMAP.md) and the [release plan](../release_plan.md); how the work is organised is in
[specialists](specialists.md). **Updated 2026-12-24, 04:40 UTC.**

| | |
|---|---|
| Version | 0.1.0, on the way to v1.0 |
| Branch | `claude/nifty-mayer-9yttyt`; `main` is not touched |
| Order | `R1 → M7 → M8 → M6 → M12 → R3 → M9 → M10 → M11 → M15 → M13A → M13` |
| Position | M7 and M8 integrated and repaired. Next to integrate: M6, then M12, R3, M9 |
| v1.0 milestones | 12 in the order: 3 integrated, 6 built in part or whole on separate branches, 2 started, 1 not started, **0 accepted** |
| Every requirement | [Requirements register](../requirements.md) |
| Not in v1.0 | M12A, M14, M16, M17 |

M15 and M13A need nothing from M10. They are integrated as soon as their repairs are in, because
finished work on a separate branch exists only in this session.

## Milestones
Words: Not started, In progress, Implemented, Tested, Verified (by someone else), Integrated,
Awaiting Abmos, Blocked, Accepted.

| Milestone | Status | Evidence | Independent review |
|---|---|---|---|
| R1, M7 Draft rules | Integrated `107399d`, verified, awaiting Abmos | 46,179 states of the engine, no rule broken | Met for the eight core rules |
| M8 Draft screen | Integrated `a99cbfd`, repaired `0ed9f74`, awaiting Abmos | Windows 11: 758 passed over two runs. Linux: 757 + 1 skipped | 14 findings, 11 repaired and 1 partly; the repairs are being checked |
| M6 Updates | In progress | Own branch | – |
| M12 Statistics | Implemented and tested, not integrated | Linux 864 + 1 skipped; one real run | Running |
| R3 Research | 91 proposals, not integrated; none reviewed by Abmos | The checker accepts all | 4 of 47 entries read were wrong; being repaired |
| M9 Library | Implemented and tested, not integrated | Linux 846 + 1 skipped, 1 failure since fixed | 2 serious faults, being repaired |
| M10, M11 Advice and bans | In progress | – | – |
| M15 Fribbels import | Implemented and tested, not integrated. Acceptance blocked without a real file | Linux 855 + 1 skipped | No data loss; 8 smaller faults, being repaired |
| M13A Access keys | Implemented and tested, not integrated | Linux 876 + 1 skipped, 2 need the integration | No forgery, no leak; 3 faults, being repaired |
| M13 Release | Not started; comes last | – | – |

## Tasks

| ID | Task | Specialist | Status |
|---|---|---|---|
| T1 | [M6](assignments/m6.md) | Updates | Working |
| T2 | [M12](assignments/m12.md) | Statistics | Handed over; review running |
| T3 | [M9](assignments/m9.md) | Library | Repairing |
| T4 | [R3](assignments/r3.md) | Research | Repairing and filling gaps |
| T5 | [M15](assignments/m15.md) | Import | Repairing |
| T6 | [M13A](assignments/m13a.md) | Access keys | Repairing |
| T7 | [Review of M7, M8](assignments/verify.md) | Independent reviewer | Done; now checks the repairs |
| T8 | [Requirements](assignments/audit.md) | Continuity auditor | Done, integrated |
| T9 | Integrate T1 to T6 | Director | Waits for T1. A test merge of the other five had no conflict |
| T10 | [M10 and M11](assignments/m10.md) | Coach | Working |
| T11 | Review of M10, M11 and M6 | Independent reviewers | Queued |
| T12 | Gaps the audit found: feedback, roles, speed and turn order go to T10; signed rules and knowledge files, reachable sources, "Update now" to T9; the rest to T13 | – | Assigned |
| T13 | M13: settings, layouts for roster, playstyle and My drafts, readiness and rarity filters, game icons, backup, guide, installer | Release | Queued after T9 |
| T14 | Whole journeys in the packaged app, offline, weak PCs, privacy | Reviewers | Queued after T13 |

## Quality

| Check | State |
|---|---|
| Known faults in what is integrated | The tight layout at 1000x640 and with 150% text (M13); "Not owned" erases speed (undecided). The [register](../requirements.md#3-defects-and-corrections) has all |
| Build | `107399d` built, started and closed on the owner's PC. Later commits not built yet |
| Data | Database last checked at 01:55 UTC: SHA-256 begins `a3d9460489e72206`, ten drafts open the same |

## Forecast (04:40 UTC, provisional)
Based on this session: five milestones were built in about 25 minutes of work side by side, and that
used up one usage limit. A limit that is reached costs up to 5 hours of waiting.

| | Best case | Likely | Cautious | Confidence |
|---|---|---|---|---|
| Specialists now at work | 20 minutes | 45 minutes | 2 hours | Medium |
| Repair, review, integrate | 1 hour | 2 hours | 4 hours | Medium |
| M10, M11 and M13 | 2 hours | 4 hours | 8 hours | Low: M13 has not begun |
| Release candidate, tried on Windows | 24 December, evening | 25 December | 28 December | Low to medium |
| v1.0 accepted | 8 January | Middle to end of January | February | Low: depends on the owner's steps |

The first three rows are working time without interruptions, the last two calendar dates. The
14 days cannot start before the updates run in a build on the owner's PC.

## Only Abmos can do

| What | For | Possible now |
|---|---|---|
| Ten real drafts, five from each pick side; a look at the corrected screen | M8 | After pulling and building on the PC |
| Mark the real heroes as owned and ready | M10 | After importing the hero data |
| Approve or reject the counters and synergies | R3, M9 | Once the library is integrated |
| One current Fribbels `autosave.json`, picked by Abmos | M15 | Once the import is integrated |
| 14 days of normal use | M6, M13 | Once the updates are integrated |
| Create the key pair | M13A | Once access keys are integrated |
| Windows 10, a clean account, someone new to the app | M13 | With the release candidate |

Decisions, none urgent: does a hero and their Specialty Change version count as one? Should "Not
owned" keep speed and unavailability?

## Going on after an interruption
The owner wants a usage limit to be a pause, not a stop. The Director therefore has a timer
in its session, shortly after each expected reset (00:26, 04:26, 09:26, 14:26 and 19:26 UTC, up to 30
minutes later). It works only while that session is alive; otherwise one word from the owner is needed.

1. `git fetch`, then compare the branch with this page. The commits decide, not this page.
2. In the same session: worktrees `wt/<name>` in the scratch folder, branches `work/<name>`. Look at
   `git log` and `git status` of each, then resume its specialist.
3. In a new session the branches are gone. Build what is not integrated from the assignments again.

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
- **2026-12-24** Command structure set up: the main session is the Engineering Director. The ChatGPT workflow
  files belong to another project; the owner does not need them here.
- **2026-12-24** 01:12 to 04:20 UTC: the usage limit stopped all eight. All were resumed, nothing was lost.
- **2026-12-24** The review of M7 and M8 found the rules right and the draft screen faulty: two ordinary
  mouse actions damaged a draft, and four kinds of slip could not be corrected. Repaired in `0ed9f74`
  with `tests/test_draft_corrections.py`.
- **2026-12-24** The statistics host `e7api.onstove.com` allows automated reading in its robots.txt.
- **2026-12-24** A Windows run failed one test because its own temporary folder lay inside the copy. Never
  put one there.
