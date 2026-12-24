# The coach (M10, M11)

Whom to pick, whom to ban, what the opponent threatens, and a look back at the whole draft. It joins
the roster, the draft rules, the [library](knowledge.md), the [statistics](statistics.md) and the
hero data, and says of every reason which of them it comes from.

**On the player's turn there are always five heroes**, or as many as are ready and free. First come
those with evidence for this very draft. The rest are **general choices** and are named so
(`Suggestion.general`): ranked by their overall results, what the team needs and the playstyle. Only
where nothing at all is reviewed and no matches were counted is nobody suggested, with the reason.

## Who may be suggested

One check comes first, in `coach/table.py`, before anything is counted: owned, ready, available
(`roster.eligible_hero_ids`; Built only if switched on), and allowed by the rules engine
(`Draft.check`). While the opponent picks, the coach looks ahead. Those suggestions are eligible and
still free, are labelled "Ahead", and cannot be entered.

## What counts, and how much

| Kind | Points | Can it support a suggestion? |
|---|---|---|
| Reviewed knowledge | 6, 4 or 1 by the confidence of the entry. 1 if its ground is uncertain, it is to be checked again, or a partner is still missing. The same against a hero | Yes |
| Observed statistics | 2, 4 or 6 by the size of a clear result, for or against. At most 8 each way | Yes, labelled as observed |
| A hero's own results in all matches | 2 for or against, if they are clearly above or below the average | No |
| Draft rule | 1 for a hero of a reviewed combination in the protected place | No |
| Hero data | 1 for something the team lacks, and what the pick costs the whole team, see below | No |
| Playstyle | 3 for a chosen style the hero fits, 1 for a second one | No |
| Habits of other players | For picks: seldom opened, often banned at the end. For pre-bans: how often met | No |

- The places follow the sum. The screen shows what each kind added **and** took away, also when
  both cancel out.
- At equal sums reviewed knowledge comes first, then the larger observed effect, then fully ready
  before Built. How often a hero is picked decides only if all of that is equal.
- Each enemy and each partner counts once, by the best entry about it.
- The hardest counter that **could** still be picked costs 2 (an entry of high confidence, or one of
  the 20 most picked heroes to whom it clearly loses by the largest step) or 1 (medium). More of them
  cost nothing more, else the heroes the library knows best would always come last. Once the
  opponent has all picks, none costs anything.
- An entry that names the statistics in use as a source is not counted twice: if both say the same
  about the same heroes, the larger counts in full and the other half.
- "Can still be combined with" counts 1 for the very first pick of the draft and nothing later.

**When is a result clear, and how large?** From 100 matches on, and if the gap to what both heroes'
own results let expect is half as large again as the 95% range. Hundreds of pairs are looked at
together, so the usual range alone would let too much chance through. What counts is the part of
the gap **beyond** the 95% range: 2 from 1 point of win rate, 4 from 3, 6 from 6. So a small gap
stays small however many matches there are.

**The result itself has to agree.** Better than expected but still lost more often than the group's
average is no reason to pick a hero, and worse than expected but still mostly won is none to
avoid one. A hero who clearly loses to an enemy loses 1 point, even if that was to be expected. If
the hero of a reviewed counter clearly loses to that enemy all the same, the entry counts 1.

**For the whole team.** A pick is not an answer to one hero but what the team still needs. For each
enemy the coach looks at how my present team stands (`coach/cover.py`): each of my heroes by the
better of the reviewed and the observed answer, half of it if another enemy clearly beats that hero.

| My team against this enemy | What an answer counts |
|---|---|
| Nobody answers yet | All of it, and 2 more if that enemy clearly beats at least two of mine |
| One hero does | What is better about the new answer, and half of the rest, since one of my five will be banned |
| That one is my only answer to several enemies | The same with three quarters |
| That one is my protected third pick, or two answer already | The same with a quarter |

A hero who answers one enemy and is clearly beaten by two others gets nothing for that answer. The
first line of a suggestion says what the hero does for the team; the single matchups follow.

The opponent's third pick cannot be banned. An answer to that hero counts 2 more as long as nobody
gives one, and `Plan.fixed` names the hero until somebody does.

**The best team that can still be made** (`coach/plan.py`). From the first pick on every hero is put
into the best five that the ready, free heroes still allow: with the picks made, and with as many
more as there are places, each of them worth what it was judged to be worth now. What that team
still lacks counts against the hero, as far as another pick would leave it lacking less:

| What the best five with this hero lack | Points |
|---|---|
| Nobody deals damage, stands in front, or helps allies (each) | −5, with Standard −7 |
| Only one hero does, and a ban can take that one | −1, with Standard −2 |
| Only one free hero still could, and may be gone by the next turn | −2 |

The search itself weighs these against the worth of the heroes. So a need stays open only if
filling it would cost more than that, or if nobody ready can. The protected third pick counts as
safe. A hero who meets a need that others would leave open stands among those with evidence.
A bond with a hero who is still to come is not foreseen, but for the second of two picks.

**The third place** (`Plan.third`). It always falls into a turn, for one side with two picks. The coach
looks for the best pair and puts the hero there whom the team would miss more: by what each adds
to a team with the other one, and by how often others ban it at the end (ten points for 100%).
The first suggestion is always the one to enter now, so in the second place the partner comes
first. Being banned after a quarter of its picks counts 1, after 35% of them 2: for a hero in the
turn with the third place, against it in any other.

**The playstyle** (`fitting` in `coach/shape.py`) decides between heroes who are near each other. It adds
nothing to a hero whose results in this draft and overall speak against it, and a clear answer (6)
beats it. Who fits it but is clearly beaten by an enemy hero says so in the headline.

**My own team.** Pairs with my picks count in both directions. A reviewed counter between the hero
and one of my picks is a warning ("may also hit"). It counts against the hero if the entry's own
words say that both sides are hit, or if the counted pair clearly did worse.

**Who may still come.** A hero is held against those of the 20 most picked heroes whom the opponent can
still pick: 2 or 4 points if it does clearly better against more of them than worse (from a tenth
and from three tenths of those counted), or the same against it. That is the full count before
their first pick; it shrinks with every pick they make.

**Rarely opened.** Some heroes are taken late, as an answer, and look good in every figure for that
reason. If less than 2% of a hero's picks were the very first pick of a match, it loses 6 points for
that pick, under 5% it loses 3; for the second and third pick of the draft a third of that. Being
opened with often is never a reason.

**Confidence** belongs to the whole suggestion. High needs an entry of high confidence and at most a
quarter as much against the hero as for it, medium an entry of medium confidence and at most half.
Everything else is low, and observations alone always are.

## Bans

A **pre-ban** joins how often a hero is met with how badly my ready heroes stand against it:

| Question | Points |
|---|---|
| Which of my ready heroes does it counter, by reviewed entries? | At most 6 |
| What part of my ready heroes counted with it does clearly worse? | 2 from a tenth, 4 from a quarter, 6 from half |
| Against what part of them does it clearly win more often than not, expected or not? | 2 from half, 4 from three quarters; with the row above at most 8 |
| How often is it picked or pre-banned? (only counted figures) | 4 from 30%, 2 from 10%, 0 from 5%, −2 from 2%, else −4 |
| Do I have an answer? | None in sight among 10 or more: 2. One: −2, several: −4, an uncertain one: −1. An approved counter who clearly loses to it is no answer |
| Could I use it myself? | −4; −2 if the opponent picks first and may take it |
| Does it break my playstyle? Of my ready heroes for it, how many does it beat clearly? | 2 from a quarter, 3 from half |

The heroes a style rests on are those with its roles; at least three are needed. For Standard it is
each part of a balanced team by itself (damage, front line, help), and the worst counts.

How often it is met never supports a pre-ban by itself. A hero the opponent has pre-banned too is
judged like any other.

For the **final ban** every hero who may be banned is compared, because a ban has to be made:
what it does to my team, its combinations, and who of mine answers it. A hero's overall result
counts up to 2, since the whole team has to face it. One is always named, as long as there is
anything to know them by. `Advice.close` says that the first leads by less than 2 points.

The coach warns if at least two, and two thirds, of the team's answers and combinations need one
hero who can still be banned.

All these weights are chosen settings, not facts about the game. They need a look once real drafts
show how the advice feels.

**Which statistics?** Those of the league chosen under Statistics (`RankChoice.bracket`). The leagues'
figures have no number of battles and no pairings, so they support nothing and decide nothing; where
they are shown, it says "number of battles unknown". The top players' figures are used only if
the player chooses them in the panel under Basis, and every reason then names them. Figures that
are out of date or of a past season are not used.

## In a match

`Suggestion.headline` is one reason in plain words, without figures, at most 60 letters: the one that
counts most. "Strong against …" needs a reviewed or clearly observed answer, "You still need a
healer" a hero whose texts name healing or revival; for a barrier it says help. The points and
everything else stay in the details.

`Plan` holds what the team still lacks, the hero for the third place with the reason, their protected
pick as long as nobody answers it, and the chosen styles. `Advice.close` also holds for picks, but
not where the first two are meant for one turn.

## The review

It says what the evidence shows and leaves out what nobody can know: no line for a hero about whom
nothing is on record, none about the opponent's speed. What the ban took is said as that. A gap in
the five picks counts as the player's own choice only if the first suggestion for the last pick
would have filled it.

## Roles

`coach/roles.py` reads the seven roles from the skill texts and base stats. Each finding names its
reason. "Third" and "half" are places among all heroes of the installed data. An effect counts only
with the heroes its own part of the sentence names; what a sentence gives as a condition ("When an
ally is poisoned, …") is no effect. Basic attacks do not count, but for one thing: help that always
reaches the whole team.

| Role | Rule |
|---|---|
| Opener | Base Speed in the top third, and an active skill that gives all allies Combat Readiness, lowers that of all enemies, or strips all enemies |
| Damage dealer | An attack that does not grow with Health or Defense, and base Attack in the top third; or in the upper two thirds with penetration, an extra attack or more Attack of its own |
| Bruiser | Base Health in the upper half, and damage that grows with Health or Defense, a counterattack, or both a basic attack that grows so and a push of its own |
| Tank | Base Health in the top third and Defense in the upper half |
| Support | Heals, cleanses, shields, protects or revives allies |
| Debuffer | Weakens all enemies, or weakens in two ways |
| Crowd control | Stuns, puts to sleep, silences, provokes, frightens, holds, lengthens cooldowns, or pushes all enemies back |

The roles a reviewed entry gives are added. A role says what texts and stats allow, not how a hero
is usually played.

**Checked by reading** the texts of the 60 most picked heroes on 2026-12-24, after a review
had found 10 of 40 wrong: 1 of 60 still has no role though its texts show one (Silvertide
Christy, who strengthens allies in ways the rule for supports does not count), and no false role
was seen. That is one reader's judgement of the texts, not of how the heroes are played. For 54
of all 394 heroes no rule fits; their role is unknown.

A team is asked for damage (damage dealer or bruiser), a front line (tank or bruiser) and help for
allies (support). Tank / turn two wants tanks and supports, Aggressive openers and damage dealers,
Control crowd control and debuffers, Counterattack bruisers. Standard means balanced: it likes who
brings what is missing, and at the start who brings two of the three at once. Flexible likes three
roles or more. These are general drafting ideas, not verified knowledge.

## Does it help to win?

**Not proven.** `python tools/check_advice.py DATA_FOLDER --drafts 400` holds the first suggestion,
made from statistics alone, against the most picked and a random eligible hero in the same
simulated situations. Choosing and judging by the same figures would only show that the coach can
read. So it chooses by one kind (matchups or teammates) and is judged by the other. Results with the
top players' figures until 2026-12-22 (165,540 battles), 1,200 drafts for each version, average win
rate against the other choice:

| Chosen by, judged by | Version | Against the most picked | Against a random one | Picks with a suggestion |
|---|---|---|---|---|
| Matchups, teammates | 0.9 | +0.7 ± 0.3 points | +3.6 ± 0.4 | 87% |
| | 0.10 | +3.4 ± 0.3 points | +6.2 ± 0.4 | 100% |
| Teammates, matchups | 0.9 | −0.9 ± 0.4 points | +3.8 ± 0.4 | 75% |
| | 0.10 | +2.0 ± 0.2 points | +6.3 ± 0.3 | 100% |

**Whole teams** of five, 399 drafts for each version, following every first suggestion:

| Chosen by, judged by | Version | Pairs won in the other half | Enemies answered | Needs open | After one ban |
|---|---|---|---|---|---|
| Matchups, teammates | 0.9 | 53.4 ± 0.4% | 4.08 | 0.06 | 0.13 |
| | 0.10 | 57.1 ± 0.4% | 3.91 | 0.00 | 0.11 |
| Teammates, matchups | 0.9 | 51.0 ± 0.3% | 2.69 | 0.07 | 0.21 |
| | 0.10 | 52.7 ± 0.3% | 2.98 | 0.00 | 0.09 |
| Both by both (circular) | 0.9 | 53.9 ± 0.3% | 3.87 | 0.08 | 0.18 |
| | 0.10 | 56.0 ± 0.3% | 3.83 | 0.01 | 0.11 |

**What that shows.** It is no worse than 0.9 by these measures, never silent, and leaves hardly a need open.
**What it does not show.** Most of the gain comes from counting a hero's own results, and those
are in both halves of the evidence. Without them the pairs won were 54.6% and 50.3% in a smaller
run, about as in 0.9. Beyond what the heroes' own results explain, neither version chose better than the most picked
hero on the other half (+0.07 ± 0.08 and −0.26 ± 0.09 points). Both halves were counted in the same
matches, the opponents pick by habit and do not react, and no simulated draft was played. Whether
the three needs, the third place and the playstyles win matches is not shown at all. A real test
needs matches played after the suggestion was made: two collections of statistics some weeks
apart, or the player's own recorded drafts. For that the first statistics of each month are kept whole.

**The playstyle is felt.** In 40 simulated drafts for each style 1.5 to 2 of the five picks became
other heroes, and 0.5 to 1.3 more of them had the roles of the style. That cost less than one point
of win rate by the same figures.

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
| Alt+1 to Alt+5 | Enter that suggestion |
| Ctrl+0, or a right click | Why (not) the hero marked in the list |
| Arrow keys, Enter | With a suggestion explained: the next one, and enter the one explained |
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

`Advice` holds `suggestions`, or `nothing` with the reason, `plan` and `close`, and `likely`, `threats`,
`gaps`, `roster`, `review` and `notes`. The same situation always gives the same advice.

**Speed**, measured on two cores of the development machine with the counted season, every step of
eight drafts: with 77 ready heroes 23 ms in the middle and 59 ms at most, with all 394 ready 71 and
123 ms. Advice is worked out after the entered hero is on the screen.

## Does it tell winners from losers? (2026-12-24)
Tried on 96 real Master, Gold, Silver and Challenger matches of the owner, which none of the statistics hold.
Each team was scored, pick by pick, as if it were the player's; then the scores were held against the results.
0.5 means no better than guessing, 1.0 always right.

| Judged by | Value | Our team rated higher | Rated lower |
|---|---|---|---|
| 0.9, statistics only | 0.63 ± 0.06 | won 35 of 56 | won 16 of 37 |
| 0.9, proposals counted too | 0.63 ± 0.06 | won 35 of 57 | won 17 of 37 |
| The version before (hero by hero) | 0.61 ± 0.06 | won 33 of 54 | won 17 of 38 |
| How popular the heroes are | 0.45 ± 0.06 | won 37 of 69 | won 16 of 27 |
| Each hero's own win rate, added up | 0.62 ± 0.06 | won 40 of 63 | won 13 of 33 |

This trial was made with version 0.9 and has not been repeated with 0.10.

What it means: the advice follows something real, and popularity does not. What it does not mean: that every
suggestion wins, or that this version beats simply adding up win rates; 96 matches cannot show that. The
teams' gear, speeds and play are not in it. The trial is repeated with later matches.
