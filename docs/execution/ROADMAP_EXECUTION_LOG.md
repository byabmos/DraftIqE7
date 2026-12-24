# Roadmap execution log

Working record of the operation the owner authorised on 2026-12-24: carry out the approved
order for v1.0 without asking for routine approval. What counts as done stays in the
[roadmap](../../ROADMAP.md); this page says where the work stands, so that another session can
go on from here. M12A, M14, M16 and M17 come after v1.0 and are not part of the order.

## Order and dependencies

`R1 → M7 → M8 → M6 → M12 → R3 → M9 → M10 → M11 → M15 → M13A → M13`

| Step | Needs first | Can be built beside |
|---|---|---|
| M6 Updates | M5 | M12, M9, M15, M13A |
| M12 Statistics | M6 for the schedule | M6, up to the connection |
| R3 Knowledge | M12 for what is played most; the owner's review | The format of M9 |
| M9 Library | M5, M6, entries from R3 | M12 |
| M10 Recommendations | M2, M8, M9, M12 | – |
| M11 Bans | R1, M9, M10 | – |
| M15 Fribbels import | M5; **a real export file** | All |
| M13A Access keys | M2 | All |
| M13 Release | All above; the 14-day trial | – |

Parts are built side by side only where they share no files. They are integrated in the approved order.

## How it is done
- One coordinator integrates; specialists work in their own worktree and never push.
- Each step is built by one specialist and checked by another.
- Tests run on Linux (Python 3.11 and 3.13) and on the owner's Windows PC, there in a separate copy.
- The owner's database is only ever read, or copied. Its fingerprint is compared before and after.

## Boundaries on the owner's PC (owner, 2026-12-24)
- Work only in the project folder. Test copies go to its `build\claude\`, which Git ignores: fetch,
  then `git archive <commit>` into `build\claude\<commit>`. The checkout itself is not changed.
- No other personal files, no search through the user folders, nothing uploaded, no security
  setting changed. The app's own data folder is read or copied only, for integrity checks.
- Never the real database in a test. Its SHA-256 on 2026-12-24 begins `a3d9460489e72206` (ten saved
  drafts); it changes when the owner uses the app.
- No force-push, nothing on `main`, no release.

## State

| Step | Implemented | Tested | Checked by another | Accepted by the owner |
|---|---|---|---|---|
| R1, M7 | `107399d` | Windows 727, Linux 726 | Running | – |
| M8 | `a99cbfd` | With M7; alone on Linux 630 | Running | – |
| M6, M12, R3, M9, M15, M13A | Started | – | – | – |
| M10, M11 | Assignment written; starts when M6, M12 and M9 are integrated | – | – | – |
| M13 | – | – | – | – |

## Needs the owner
Collected here so that nothing else waits for it.

| What | For |
|---|---|
| Ten real drafts, five from each pick side; a look at the corrected warnings | M8 |
| One current Fribbels `autosave.json` | M15 |
| 14 days of normal use, once the updates are in the app | M6, M13 |
| Reading and approving the counter and synergy entries | R3, M9 |

## Journal
- **2026-12-24** M8 and M7 committed separately and pushed. Specialists started on M6, M12, R3, M9,
  M15 and M13A, each in its own worktree from `107399d`.
- **2026-12-24** Build of `107399d` started and closed on the owner's PC with a copy of the database;
  the ten drafts read the same, 34 illegal steps still only warn there, new drafts use `2026-12-24.3`.
- **2026-12-24** The app stopped all seven specialists after a few minutes; none had reported. Their files
  were kept, and replacements continue in the same worktrees. Assignments are now saved as files.
- **2026-12-24** Of the working methods the owner named, only the skill `understanding` is in this
  workspace. The harness playbook, the project builder and the two workflow notes are not.
- **2026-12-24** An eighth specialist, the continuity auditor, started beside the others. It collects every
  requirement, decision, defect and future idea in one register, `docs/requirements.md`, and compares it
  with the code in both directions. Missing v1.0 work it finds is assigned before M13.
