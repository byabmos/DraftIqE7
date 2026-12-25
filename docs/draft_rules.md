# Draft rules (R1)

What is known about an RTA draft, where it comes from and how sure it is. The app reads the
same facts from `src/draftiqe7/draft/draft_rules.json`. All core rules follow the publisher's
own texts and are **verified**: the owner confirmed them, so the app refuses a step against them.
The same rules hold in every league.

Collected 2026-12-23, confirmed 2026-12-24. Rules version `2026-12-24.3`. It covers **ranked
World Arena** only.

## What the labels mean

| Label | Meaning | App |
|---|---|---|
| Verified | Has a source and a date, **and the owner checked it in the game**, by a recording or in their own words | Refuses a step against it and says why |
| Official | Stated by the publisher, in a notice or the in-game Help. Not checked in the game by the owner | Warns |
| Community | Several outside sources agree | Warns |
| Uncertain | Sources disagree, or there is only one | Warns |
| Unknown | No usable value | Says nothing |

An official source never makes a rule verified by itself, however clear it is. The acceptance
criteria of R1 and v1.0 ask for the owner's check as well, and that stays so.

## Core rules

| Rule | Value | Trust | Evidence |
|---|---|---|---|
| Pre-bans per player, below Champion | 2 | **Verified** in Master | Recording. Official as below |
| Pre-bans per player, Champion and above | 2, the same | **Verified** | The owner's words; the recording is from Master. Since the Fall 2025 season "2 across all leagues" (N3); Help (H1, H2). Battles (E): 3.48 different heroes pre-banned per battle. In Champion and above (R) the pre-ban rates of ten heroes add up to 285%, more than one each allows |
| Both may pre-ban the same hero | Yes. Both choices count, and the hero is **shown twice** among the four | **Verified** | The owner's words; the recording has four different heroes. N2, from 2020; the current Help does not repeat it. S agrees |
| A pre-banned hero is gone for both sides | Yes | **Verified** | The owner's words. Recording: "Banned Hero", greyed out in the list. H1, H2, N2 |
| Order of picks | 1-2-2-2-2-1, five each | **Verified** | Recording of a whole draft, opponent first. N1, from 2019. The current Help says turns of two and five each. S, A and E agree |
| The same hero on both sides | No | **Verified** | Recording: after the opponent picks Estelle, she is greyed out as "Selected" in the owner's roster. Nobody taps her, so no refusal is shown; H1 and H2 say "You cannot select the same Heroes as your opponent". N1 |
| Final bans | 1 each, after all picks | **Verified** | Recording: "Choose one of your opponent's Heroes", then waiting. H1, H2, N1. E: exactly 2 per battle |
| Protected pick | Each side's third pick; it cannot be banned | **Verified** | The owner's words. Recording: both third places read "Ban Protection" and are greyed out with a shield during the ban. N4; H1; S and A |

Older rules that no longer hold: one pre-ban each (2020), then two only from Champion or, from
June 2022, Master up. The fan simulator S still says one below Champion; N3 is newer and official.

## How the owner confirmed them
On 2026-12-24, in two ways that the rules file keeps apart from the sources:
- **Recording** of one ranked match: Spring 2027 season, Master league, opponent first, from the
  pre-bans to the owner's final ban. It stays with the owner and is not in the repository. It
  does not show the opponent's final ban, a match with the owner first, or another league. The
  far-right list in it is the owner's roster; the opponent's picks are left of it.
- **Statement**: pre-bans may overlap, both then count and the hero appears twice, and nobody can
  pick that hero; protected third picks must not be final-banned; two pre-bans per player and the
  same ban rules at higher ranks, Champion and above included.

## Unknown or not built in

Nothing here is guessed, and none of it changes what the app does.

| Topic | State | What is known |
|---|---|---|
| Heroes banned for a season | **Unknown**: no complete current list | They exist: a notice named one for the Fall 2026 season (N5). The notice for Spring 2027 (N6) and the two patch notes after it name none, which does not prove there are none. A usable rule needs the season and dates |
| A hero and their Specialty Change version | **Unknown today** | In 2019 both counted as the same hero (N1), for example Lorina and Commander Lorina. The app treats them as two and says nothing |
| Artifacts banned for a season | **Not built in** | They exist (N5). The app does not record artifacts in a draft |
| When time runs out | **Not built in** | Help: the last pre-ban used, or else a random 5★; the hero with the highest combat power; a random final ban. The player enters what happened |
| Time limits | **Not built in** | Seen in the one recording: 60 seconds for a turn of two heroes, about 30 for one hero and for the final ban, more than 32 for pre-bans. No current notice was found |
| Which heroes can be pre-banned | **Unknown** | 3★ and above in 2020 (N2) |
| Who picks first | Entered by the player | Random (H1, H2, N1) |
| Warfare Rules | **Known and stored**, no step of the draft | They change the battle, not the draft, and apply when both players are Champion or higher ([notice](https://epic7db.com/news/911-thu-update-content)), in a Mock Battle if the room has them on. See [below](#the-warfare-rule-in-a-draft) and [Warfare Rules](warfare_rules.md) |
| Support Heroes | **Not built in** | Players below Champion may use some heroes they do not own (H1). Matters for M10 |
| Mock Battle | **Built in**, apart from these rules | [Battle Rules](mock_battle.md): official or inferred, none checked by the owner, so a step against them is marked and never refused |
| Draft Arena | **Not covered** | Has no Ban Protection (H1) |

## Sources

| | Source | Weight |
|---|---|---|
| N1 | [First World Arena notice, December 2019](https://epic7x.com/12-26-patch-real-time-arena-rta-ml-romann-and-hero-buffs/) | Official text, copied by Epic7x. Older than pre-bans and the protected pick |
| N2 | [Korean notice, April 2020](https://m.hungryapp.co.kr/bbs/bbs_view.php?pid=103237&bcode=epicseven) | Official text, copied by Hungry App; our reading of the Korean |
| N3 | [Update notice, 2025-08-27](https://epic7db.com/news/828-thu-update-content) | Official text, copied by Epic7DB |
| N4 | [Update notice, 2024-05-08](https://epic7db.com/news/59-thu-update-content) | Official text, copied by Epic7DB |
| N5 | [Update notice, 2026-10-28](https://epic7db.com/news/1029-thu-version-87-1st-update-content) | Official text, copied by Epic7DB; also on Steam |
| N6 | [Update notice, 2026-12-09](https://store.steampowered.com/news/app/5019180/view/703287371091673110) | The publisher's own post on Steam |
| H1 | [In-game Help, copied by gacha.gg](https://www.gacha.gg/epic-seven/modes) | Official text, undated. Mentions Warfare Rules, so from September 2025 or later |
| H2 | [In-game Help, copied by Hideout Gacha](https://www.hideoutgacha.com/games/epic-seven/game-help) | The same text; leaves out Ban Protection and other parts |
| S | [Hideout Gacha, draft simulator](https://www.hideoutgacha.com/games/epic-seven/rta-live) | Community. Same site as H2 |
| A | [Arkysuite Draft Helper](https://github.com/maiduchung2004/arkysuite) | Community. Reads real drafts; its code uses this order and leaves out the third pick when banning |
| R | [Epic7RTAStats](https://www.epic7rtastats.com/) | Community. Start page of 2026-12-23, Champion and above, current season |
| E | [e7meta](https://github.com/Joordy18/e7meta), our own count | 165,540 real battles of top players, so silent about lower leagues |

**Limits.** Smilegate's own notice pages turn automated visits away, so all but N6 were read as
copies. The archive of update notices was searched from June 2024 to 2026-12-22 for later
changes to these rules. None was found, but it has gaps.

## Still to check in the game

| Look at | Settles |
|---|---|
| A hero whose Specialty Change version was picked or pre-banned | Whether both count as one hero |
| World Arena's hero list | Heroes banned for the season |

When the owner confirms a rule, a new rules version gives it `"trust": "verified"`, the date in
`"confirmed"` and how it was confirmed in `"checks"`. The app refuses a file where one of the
three is missing. `with_confirmed` in `rules.py` prepares such a version and leaves the released
ones alone.

From then on the app refuses a step against that rule and says why. Drafts begun earlier keep
their version, so they go on warning.

## How the engine uses this
- A rule set has a version. A draft keeps the one it started with; a saved draft names it.
- A released version is never edited, which a test checks. Corrections are added as a new one,
  and new drafts use the newest. Saved drafts need no change to the database.
- A step against a verified rule is refused, also when an earlier step is corrected. One against a
  rule that is not verified can be entered, with a warning, so a real draft is never blocked by
  our mistake. Advice treats every rule as binding.
- Without a league, the less certain pre-ban rule is shown.
- Steps can be undone, redone or corrected. A final ban follows a corrected pick.

| Version | Change |
|---|---|
| 2026-12-23 | First version, from community sources |
| 2026-12-23.2 | Same values. Official evidence for the core rules; no doubt left about pre-bans below Champion |
| 2026-12-24 | Same values. Six rules confirmed by the owner, and so enforced |
| 2026-12-24.2 | Same values. The same hero on both sides confirmed too |
| 2026-12-24.3 | Same values. Pre-bans in Champion and above confirmed too, so every core rule is enforced |

## The Warfare Rule in a draft
`Draft.may_have_warfare` says whether a match can have one: ranked from Champion on, a Mock Battle unless its room has them off. Below Champion, or
without a league, nothing is asked in ranked. The answer is stored with the draft in full (id, name, words), so an old draft still says it when the
season's list has changed. "None shown" is an answer too, since the opponent may be below Champion; so is "Another rule", when the list is unknown.
`Draft.warfare_rule` is the rule only if it counts for advice.

`Draft.match` is `ranked` or `mock`. A Mock Battle that was started on its own page also has `Draft.mock`, the round with the options of the room:
`Round.rules` turns the ranked rules into those of the round. See [Battle Rules](mock_battle.md#in-the-app).

**Old and new versions.** The format of a stored draft stays 1, and nothing in the database changes. A draft without these two loads as before: not
asked, and ranked. A damaged value is dropped and costs no draft. Versions before 0.11 read a new draft without them, so they show a Mock Battle as
ranked, and lose both only if the player corrects that draft there.

## Checked against real matches (2026-12-24)
The publisher's match record of the owner, 96 complete matches from October to December 2026 in Silver, Gold,
Master and Challenger, agrees with every confirmed rule:

| Rule | In 96 matches |
|---|---|
| Two pre-bans for each side, in every league | 96 of 96 |
| Both sides may pre-ban the same hero | Happened in 28 matches |
| A pre-banned hero is picked by nobody | No exception |
| No hero on both teams | No exception |
| One final ban for each side | 96 of 96 |
| The third pick is protected | None of 192 final bans hit a third pick; 30 hit a first, 18 a second, 66 a fourth, 78 a fifth |

Not seen in these matches, so still open: a hero together with their Specialty Change version. The order
between the teams is not in the record, only the order within each team and who picked first.
