# The coach (M10, M11)

Whom to pick, whom to ban, what the opponent threatens, and a look back at the whole draft. It joins
the roster, the draft rules, the [library](knowledge.md), the [statistics](statistics.md) and the
hero data, and says of every reason which of them it comes from.

**Without evidence it suggests nobody and says so.** Until the owner has reviewed entries, that is
what it does, except for counted pairings if the player chose the top players' statistics.

## Who may be suggested

One check comes first, in `coach/table.py`, before anything is counted: owned, ready, available
(`roster.eligible_hero_ids`; Built only if switched on), and allowed by the rules engine
(`Draft.legal`). While the opponent picks, the coach looks ahead. Those suggestions are eligible and
still free, are labelled "Ahead", and cannot be entered.

## What counts, and how much

| Kind | Points | Can it support a suggestion? |
|---|---|---|
| Reviewed knowledge | 3, 2 or 1 by the confidence of the entry; 1 if it is to be checked again or a partner is still missing. The same against a hero | Yes |
| Observed statistics | 1 for a clear result with a partner or against an enemy, or against a hero. At most 2 each way | Yes, labelled as observed |
| Draft rule | 1 for a hero of a reviewed combination in the protected place | No |
| Hero data | 1 for something the team lacks | No |
| Playstyle | 1 for each chosen style the hero fits, at most 2 | No |

- The places follow the sum. The screen shows what each kind added, never only the sum.
- At equal sums reviewed knowledge comes first, then observed results, then fully ready before
  Built, then how often a hero is picked in **counted** matches, then the name.
- Each enemy and each partner counts once, by the best entry about it.
- A counter that **could** still be picked costs nothing. It is named as a risk. Else the heroes
  the library knows best would always come last.
- For a pre-ban, reviewed knowledge adds at most 6. It loses 1 if the player has that hero ready or has
  an answer ready. A hero the opponent has pre-banned too is judged like any other.

These weights are chosen settings, not facts about the game. They need a look once real drafts
show how the advice feels.

**When is a result clear?** From 100 matches on, and if the gap to what both heroes' own results let
expect is half as large again as the 95% range. Hundreds of pairs are looked at together, so the
usual range alone would let too much chance through. A win rate is never compared with 50%: a
hero's overall result stands beside the group's own average (`StatsBook.average`) and counts nothing.

**Which statistics?** Those of the league chosen under Statistics (`RankChoice.bracket`). The leagues'
figures have no number of battles and no pairings, so they support nothing and decide nothing; where
they are shown, it says "number of battles unknown". The top players' figures are used only if
the player chooses them in the panel under Basis, and every reason then names them. Figures that
are out of date or of a past season are not used.

## Roles

`coach/roles.py` reads the seven roles from the hero data. Each finding names its reason. "Third" and
"half" are places among all heroes of the installed data. Basic attacks do not count.

| Role | Rule |
|---|---|
| Opener | Base Speed in the top third, and an active skill that gives all allies Combat Readiness, lowers that of all enemies, or strips all enemies |
| Damage dealer | Base Attack in the top third, and an attack that does not grow with Health or Defense |
| Bruiser | Base Health in the upper half, and damage that grows with Health or Defense, or a counterattack |
| Tank | Base Health in the top third and Defense in the upper half |
| Support | Heals, cleanses, shields, protects or revives allies |
| Debuffer | Weakens all enemies, or weakens in two ways |
| Crowd control | Stuns, puts to sleep, silences, provokes, frightens, or pushes all enemies back |

The roles a reviewed entry gives are added. No rule fits 47 of the 394 heroes; their role is unknown. A
role says what texts and stats allow, not how a hero is usually played.

A team is asked for damage (damage dealer or bruiser), a front line (tank or bruiser) and help for
allies (support). Tank / turn two wants tanks and supports, Aggressive openers and damage dealers,
Control crowd control and debuffers, Counterattack bruisers; Standard covers gaps, and Flexible
likes three roles or more. These are general drafting ideas, not verified knowledge.

## What it does not know

- Real speeds of the opponent. The player's own Speed is shown if entered, and counts nothing.
- Warfare Rules, Support Heroes, heroes banned for the season ([rules](draft_rules.md#unknown-or-not-built-in)).
- Anything about a hero entered by name only.
- Artifacts and sets. Unreviewed proposals are shown apart, labelled, and count nothing.
- What was learned from own drafts: nothing learns yet, so nothing learned can override a choice.

## On the screen

| Shape of the page | Arrangement |
|---|---|
| Small, standard | Cards below the hero list. The words open in place of the list; typing brings it back |
| Wide, from 2,150 | Teams, list and advice as four columns |
| Very wide, from 3,000 and twice as wide as high | Cards, reasons and the opponent side by side; the draft stays together in the middle, at most 3,700 wide |
| Portrait | Both teams on top, the list below, then the advice |

From 2,900 by 1,500 on, text and cards take a step up. The panel can be folded away.

| Key | Does |
|---|---|
| Ctrl+1 to Ctrl+5 | Explain a suggestion; the same again closes it |
| Esc | Close the words |
| Any letter | Back to the hero list |

**Filters** for element and class are cleared with every new draft and profile. A typed name searches
all heroes, whatever is filtered.

**Feedback.** Helpful or Not helpful is kept with the draft (`drafts.feedback`) and deleted with it.
Nothing learns from it.

## For other parts of the app

```python
coach = Coach(catalog, book, stats)          # book and stats may be missing
advice = coach.advise(Situation(draft, roster, include_built, playstyles, group))
judged, obstacle = coach.about(situation, hero_id)   # why a hero does or does not suit
coach.use_book(book); coach.use_statistics(stats)    # after a review or an update
```

`Advice` holds `suggestions`, or `nothing` with the reason, and `likely`, `threats`, `gaps`, `roster`,
`review` and `notes`. The same situation always gives the same advice.

**Speed**, measured with 394 real heroes, all marked ready, 91 entries and the counted season, on the
development machine: 1 to 41 ms for each step of a draft, about 15 ms with drawing the text for 200
ready heroes. Advice is worked out after the entered hero is on the screen.
