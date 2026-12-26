# The coach (M10, M11)

Whom to pick, whom to ban, what the opponent threatens, and a look back at the whole draft. It joins
the roster, the draft rules, the [library](knowledge.md), the [statistics](statistics.md) and the
hero data, and says of every reason which of them it comes from.

**On the player's turn there are always five heroes**, or as many as are ready and free. First come
those with evidence for this very draft. The rest are **general choices** and are named so
(`Suggestion.general`): ranked by their overall results, what the team needs and the playstyle. Only
where nothing at all is reviewed and no matches were counted is nobody suggested, with the reason.

## Who may be suggested

**There are two lists.** The first appears at once and is described here. The second thinks its best heroes through
to the end of the draft and takes its place within a moment: [thinking.md](thinking.md), where the state of the
fight, the order of turns and the last check are explained too.

One check comes first, in `coach/table.py`, before anything is counted: owned, ready, available
(`roster.eligible_hero_ids`; Built only if switched on), and allowed by the rules engine
(`Draft.check`). While the opponent picks, the coach looks ahead. Those suggestions are eligible and
still free, are labelled "Ahead", and cannot be entered.

## What counts, and how much

| Kind | Points | Can it support a suggestion? |
|---|---|---|
| Reviewed knowledge | 6, 4 or 1 by the confidence of the entry. 1 if its ground is uncertain, it is to be checked again, or a partner is still missing. The same against a hero | Yes |
| Observed statistics | 2, 4 or 6 by the size of a clear result, for or against. At most 8 each way | Yes, labelled as observed |
| A hero's own results in all matches | 1 for each 1.5 points of win rate clearly above or below the average, at most 4. Up to 0.12 it was 2 at most: so a hero who wins 42% overall came first because he lost less than usual to one enemy | No |
| Draft rule | 1 for a hero of a reviewed combination in the place with Ban Protection | No |
| Hero data | 1 for something the team lacks; what the pick costs the whole team, see below; −1 for a weak element | No |
| Playstyle | 3 for a chosen style the hero fits, 1 for a second one | No |
| Skills and passives | What two heroes' skill texts do to each other, see below: 2 if one takes something away from the other altogether, else 1; together at most 3 each way. 0 where the matches of the two say something clear | No |
| Warfare Rule | At most 3 for or against, [derived](warfare_rules.md) from the rule's words and the skill texts. A chosen style that the rule helps or hinders counts 1 more or less | No |
| Habits of other players | For picks: seldom opened, often banned at the end, how the opponent seems to play, whose opener is usually faster. For pre-bans: how often met | No |

- The places follow the sum. The screen shows what each kind added **and** took away, also when
  both cancel out.
- At equal sums reviewed knowledge comes first, then the larger observed effect, then fully ready
  before Built. How often a hero is picked decides only if all of that is equal.
- Each enemy and each partner counts once, by the best entry about it.
- The hardest counter that **could** still be picked costs 2 (an entry of high confidence) or 1 (medium). A hero
  of the 20 most picked to whom it clearly loses costs by how surely he comes: 3 if he is taken in 60% of the matches
  in which nobody pre-bans him, 2 from 25%, else 1; twice that **before the opponent has anybody**, when all five answers
  are still open. More of them cost nothing more, and once the opponent has all picks, none costs anything.
- A partner who can still be banned counts by how often he is not; one with Ban Protection in full.
- Of a hero whom hardly anybody brings nothing is counted. That costs 5, so he comes behind those of whom something is known.
- An entry that names the statistics in use as a source is not counted twice: if both say the same
  about the same heroes, the larger counts in full and the other half.
- "Can still be combined with" counts 1 for the very first pick of the draft and nothing later.

**When is a result clear, and how large?** From 100 matches on, and if the gap to what both heroes'
own results let expect is half as large again as the 95% range. Hundreds of pairs are looked at
together, so the usual range alone would let too much chance through. What counts is the part of
the gap **beyond** the 95% range: 2 from 1 point of win rate, 4 from 3, 6 from 6. So a small gap
stays small however many matches there are. With fewer than 500 matches a result never counts more than 4.

**The result itself has to agree.** Better than expected but still lost more often than the group's
average is no reason to pick a hero. Worse than expected but still mostly won counts half against it, since what
the hero itself wins is counted beside it. A hero who clearly loses to an enemy loses 1 point, even if that was to be expected. If
the hero of a reviewed counter clearly loses to that enemy all the same, the entry counts 1.

**For the whole team.** A pick is not an answer to one hero but what the team still needs. For each
enemy the coach looks at how my present team stands (`coach/cover.py`): each of my heroes by the
better of the reviewed and the observed answer, half of it if another enemy clearly beats that hero.

| My team against this enemy | What an answer counts |
|---|---|
| Nobody answers yet | All of it, and 2 more if that enemy clearly beats at least two of mine |
| One hero does | What is better about the new answer, and half of the rest, since one of my five will be banned |
| That one is my only answer to several enemies | The same with three quarters |
| That one has Ban Protection, or two answer already | The same with a quarter |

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
filling it would cost more than that, or if nobody ready can. The pick with Ban Protection counts as
safe. A hero who meets a need that others would leave open stands among those with evidence.
A bond with a hero who is still to come is not foreseen, but for the second of two picks.

**The third place** (`Plan.third`). It always falls into a turn, for one side with two picks. The coach
looks for the best pair and puts the hero there whom the team would miss more (`Ranking._missed`):
- what each adds to a team with the other one, by reviewed knowledge, observed results and skills;
- what only it brings: a need of the team (2 each, 3 if at most three other ready heroes could
  replace it), the only revival (2), the only skill that opens for the whole team (2);
- whose skills wait for something it does (1 for each ally).

The sum counts a little more the more often the hero is banned at the end (times 0.5 plus that
share), so a habit of others only decides between two who are about equal. The two strongest of
these reasons are said, and "Often banned at the end" where it is true. Up to 0.11 how often a hero is banned
decided nearly alone.
The first suggestion is always the one to enter now, so in the second place the partner comes
first. Being banned after a quarter of its picks counts 1, after 35% of them 2: for a hero in the
turn with the third place, against it in any other, and nothing for my last pick, after which nobody can be missed.

**Skills and passives** (`coach/interplay.py`), for every pick and every final ban. What a skill does is
read in one place, [skills.md](skills.md); nothing in the coach reads a text for it by itself:
- *Across:* what a hero does that sets off a passive on the other side (an attack on all, an Extra Turn,
  Combat Readiness given or taken, a skill that attacks nobody, a counterattack, a revival, Immortality), and what a passive
  takes away there ("All Heroes cannot revive", no Fighting Spirit or Focus, half the healing, Immortality or Stealth
  dispelled). Good or bad depending on whose passive it is.
- *Beside:* whether one brings the other its turn or fills what it lives on ([chains.md](chains.md)), an element or a
  partner named in the text, and what a rule for all heroes takes from the own side. A third hero on either side can end it.
  Before a final ban it is said the other way round: "Without A, B starts slowly".

Counted matches of two heroes hold all of this already. Where they are clear, the finding is only
told, but in words it leads the card ("Skill 3 gets past the sharing of ..."), since it is the reason for them; where they
clearly say the opposite, it is left out. What the state of the fight forbids is not counted at all: no counterattack is
feared where one of my own heroes forbids them all. What any team would set off is left
to the plan for the fight. All findings were compared with the texts of the 394 heroes (2026-12-25).

**Before the picks** (`BanJudge._punishes`) the same counts for a pre-ban: whose passive would be set off by, or take something
from, half of the player's ready heroes (2) or a quarter (1). Only heroes with no clear matches against it are counted,
and at least ten of them. It never supports a pre-ban alone.

**The playstyle** (`fitting` in `coach/shape.py`) decides between heroes who are near each other. It adds
nothing to a hero whose results in this draft and overall speak against it, and a clear answer (6)
beats it. Who fits it but is clearly beaten by an enemy hero, or loses too often, says so in the
headline.

**Who is usually faster** (`coach/builds.py`, [usual builds](statistics.md#usual-builds-and-speed)). In World
Arena everybody brings heroes fully awakened with all skills enhanced, so the gear makes the difference, also
between two of the same hero. The Speed I entered is held against how the players of my league build
the opponent's hero. It is always "usually" or "can be", with so many of ten, and never a value for this opponent.
- From five of ten on a hero is usually faster, from two of ten on it can be. Above 254 the source counts no finer,
  so for my very fast heroes only "can be" is possible.
- If one of their openers is usually faster than an opener of mine, that costs this hero 2 points. If it is
  usually faster than the fastest opener I have picked, or could pick, a hero for the front or a bruiser gets 1: it need
  not go first. Both are habits of others, so they never support a hero alone and stay below a clear counted match.
- Without a Speed of my own, without a league or before its figures are here, nothing is said and nothing counts.
- The one sign for telling two builds apart by the teammates comes from a guide and says "maybe". Nobody
  publishes builds by teammates, by pick or for one opponent.

**A weak element** (`coach/battle.py`, [battle rules](battle_rules.md)) is named as a risk for heroes who
have to hit. It costs 1 only if there are no counted matches against that enemy, since those
hold it already.

**My own team.** Pairs with my picks count in both directions. A reviewed counter between the hero
and one of my picks is a warning ("may also hit"). It counts against the hero if the entry's own
words say that both sides are hit, or if the counted pair clearly did worse.

**Who may still come.** A hero is held against those of the 20 most picked heroes whom the opponent can
still pick: 2 or 4 points if it does clearly better against more of them than worse (from a tenth
and from three tenths of those counted), or the same against it. That is the full count before
their first pick; it shrinks with every pick they make.

**Rarely opened.** Some heroes are taken late, as an answer, and look good in every figure for that
reason. If less than 2% of a hero's picks were the very first pick of a match, it loses 4 points for
that pick, under 5% it loses 2 (up to 0.12 it was 6 and 3, more than any danger); for the second and third pick of the draft a third of that. Being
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
| How surely does it come if nobody bans it? (only counted figures) | 6 from 60%, 4 from 30%, 2 from 10%, 0 from 5%, −2 from 2%, else −4 |
| Does it win against everybody? | From 4 points of win rate above the average on, 1 for each 1.5 points, at most 9 |
| Does the other side pre-ban it anyway? | What speaks for the ban, times two thirds of the chance that they do, is taken off: two equal bans do the work of one |
| Do I have an answer? | None in sight among 10 or more: 2. One: −2, several: −4, an uncertain one: −1. An approved counter who clearly loses to it is no answer |
| Could I use it myself? | −4; −2 if the opponent picks first and may take it |
| Does it break my playstyle? Of my ready heroes for it, how many does it beat clearly? | 2 from a tenth, 5 from a quarter, 8 from half; 1 more for each further chosen style it breaks |

So the playstyle leads: what breaks it counts more than anything else about a pre-ban. The heroes
a style rests on are those with its roles; at least three are needed. For Standard it is
each part of a balanced team by itself (damage, front line, help), and the worst counts.

How often it is met never supports a pre-ban by itself.

For the **final ban** every hero who may be banned is compared, because a ban has to be made:
what it does to my team, its combinations, and who of mine answers it. Whom the chosen style can
least live with gets more: 3 if it clearly beats two or more of my heroes who carry the style, 1
for one of them. A hero's overall result
counts up to 4, since the whole team has to face it. One is always named, as long as there is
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
counts most. "Strong against …" needs a reviewed answer or 53% won; with less it "holds against" somebody. No card is
without a word: where nothing clear speaks for a hero, it says the best that was counted all the same, or what the hero
can be in a team. A warning (a hero of theirs or an open one who beats it) is never dropped: the praise in front of it gets
shorter and still names a hero or the job ("Answers A, but B is open", "Your tank, but ..."). "Weak to" stands there for whoever
is already there and clearly wins at least 53%, the same limit by which such a hero does not come first at my fourth and fifth
pick if another is as good. A first card never says "loses too often". Breaking a chain of theirs and standing up to a hero they have or nearly always take are said too. "You still need a
healer" a hero whose texts name healing or revival; for a barrier it says help. The points and
everything else stay in the details.

`Plan` holds what the team still lacks, the hero for the third place with the reason, their pick with
Ban Protection as long as nobody answers it, and the chosen styles. `Advice.close` also holds for picks, but
not where the first two are meant for one turn.

## Why each hero was taken or banned

`Advice.entered` has one short reason for each hero in the draft (`coach/entered.py`). For the player's
own steps it is the headline the hero had at that moment. For the opponent's it is what speaks
for the step, always with "Probably": a clear answer to my picks, a partner of theirs, what their
team lacked, a hero who breaks the style they seem to play, or a habit such as "often pre-banned by
top players". Whoever is banned at the end gets the reason for the ban. Where nothing says
anything, the hero is missing: in 96 real matches that was so for about a quarter of the heroes.

## How the opponent seems to play

`Advice.their_style` (`coach/style.py`) uses the roles of the player's own styles. **It is a guess.**

- From the second pick on, each pick speaks for the styles whose roles it has, the more the rarer
  they are among the heroes usually picked, and against the others. The pick with Ban Protection
  counts half as much again.
- Each pre-ban and ban speaks a little for a style if the banned hero clearly beats more of its
  usual heroes than of all.
- A style is named from 35% on, called medium from 50% and high from 65% with at least four
  picks. A second one is named if it is nearly as likely. If none stands out in a balanced team of
  four or more, it "looks like Standard", never more than low. Flexible is never guessed.

| Tried on | Result |
|---|---|
| 450 simulated teams, four of five put together by this coach for a known style | After five picks the named style was right in 62% (high), 47% (medium) and 44% (low). Blind guessing gives 20 to 25% |
| 192 real teams, a guess after three picks, held against the last two picks | 61% of these fitted the guessed style, against 48% that usually do (208 picks) |
| The same teams: do their pre-bans tell anything? | A little, for Tank / turn two and Aggressive (correlation 0.3 ± 0.1), nothing for Control |

It decides only between near ones: 1 point for a likely reply that would fit, and 1 for or against
a hero of mine who does clearly better or worse against the most met heroes of that style, from
medium on. Whether that wins matches is not shown.

## The plan for the fight

`Advice.fight` is there with the second ban, in the same answer as the review, since the time for
Team Formation is short. At most six lines. Each needs one of four proofs: how others build a hero, the words of a skill,
counted or reviewed matchups, base stats. `Point.sure` is true only for a skill's own words or a rule
of every fight, and `Point.why` quotes them. A part without proof is empty.

| Part | How | Certain? |
|---|---|---|
| Places | The skills of 21 heroes name a place: works only in front, fails at the back, helps the foremost ally or the one in the back row, hits the foremost enemy. Else the sturdiest in front and the most fragile at the back. Nothing tells top from bottom, so it says once that any order is fine there | Skill: yes. Else a weak habit, and it says so. **When a skill of the opponent takes the foremost hero** (Eye of the Abyss Fumyr, the only one today), whoever the team can spare best stands there, and the one it rests on not second either: what the counted matches say the four lose without it (one for each point of win rate), what only it brings, a revival, the opening move, dealing damage, allies whose skills wait for it, keeping others alive (a barrier heals nobody), a rule of its own that ends with it, and whom the plan names for later (30). The only healer and whoever gives a buff to the front stay out (8). A job the state of the fight leaves nobody is none. That counts more than any habit, and a skill that works only in front counts only 0.3 of its 10 there, since it is taken away with its hero. Being sturdy is no help against a skill that takes somebody out (owner, 2026-12-25), but counts for whoever carries the damage of the team there. That Top is hit second is assumed |
| Danger | Who does clearly better against my four, reviewed or counted, and wins at least 53%; or whose rule takes from them what they are there for ("cannot move first while ... is there"). If nobody does, who "holds well", from 51% | A rule: yes. Else no |
| Go for first | If one hero carries most of the damage of its team, the way past that comes first: a skill that ignores it, one that takes the carrier away, or the carrier. Else little base Health and Defense, somebody of mine who wins at least 53% against it, healing or revival, the better element: at least two of these, times the part of a hit that arrives. Nobody whose skill punishes attacks, who cannot be chosen, or who takes half the damage by the time I can act | The way past: yes. Else no: a guess |
| Leave alone at first | The first hits do no damage, counterattacks, gains Combat Readiness or shorter cooldowns when attacked, or all my attackers have the weaker element | The skill is, the advice not |
| Start | One of three answers, "You probably move first", "They probably move first" or "Open", then how the fastest of mine begins, and who acts right after whom: "If skill 3 of A lands, B acts right after" ([chains.md](chains.md)) | Among mine yes. Theirs is what others do |
| Careful | **What they probably open with**, unless I move first. In which order my own skills have to come if one ends the other. Who of theirs acts right after whom. What my own heroes would set off or cannot do: Extra Turns, attacks on all, skills without an attack, Combat Readiness, counterattacks, revival. Whom of mine they have to get rid of before their plan works ("Keep A alive"). What a skill of theirs can stop for some turns, if my team rests on it. And Battle Frenzy for a team of healers without a damage dealer | Yes |

**The habit of the places**, looked up in 192 real teams: the hero this puts in front stood there in
33% and the one at the back in 33%, where chance gives 25%. Where a hero's own skill asks for a
place, players followed it in 31 of 33.

**Checked by reading** (2026-12-25, all 394 heroes, every sentence found and every one nearly found): 38
heroes who react to being attacked, 39 whom my heroes can set off, 21 with a place, 188 who
attack all, 43 with an Extra Turn, 27 who counterattack, 12 who revive. Found and repaired on the
way, much like "Health" and healing before: "Attack" is a stat as well ("inflicts decreased Attack on all
enemies" attacks nobody), some skills make *another* hero counterattack, and "cannot buff" is the
name of a debuff. That last one hid three roles, of Angel of Light Angelica (debuffer, crowd control)
and Beehoo (debuffer).

## The review

It says what the evidence shows and leaves out what nobody can know: no line for a hero about whom
nothing is on record, none about the opponent's speed. What the ban took is said as that. A gap in
the five picks counts as the player's own choice only if the first suggestion for the last pick
would have filled it.

## Roles

`coach/roles.py` takes the seven roles from the facts of the skills ([skills.md](skills.md)) and base stats. Each finding names its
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
| Support | Heals, cleanses, shields, protects or revives allies, or takes part of their damage |
| Debuffer | Weakens all enemies, or weakens in two ways |
| Crowd control | Stuns, puts to sleep, silences, provokes, frightens, holds, lengthens cooldowns, or pushes all enemies back |

The roles a reviewed entry gives are added. A role says what texts and stats allow, not how a hero
is usually played.

**On 2026-12-25 the roles moved to the facts.** Compared for all 394 heroes: 60 heroes changed (54 roles new, 8 gone), each
held against its text and right by it. Gone are readings of a look as an effect ("a sealing spell", "a wave of venom") and of
somebody else's counterattack; new are attacks said in other words ("Shoots all enemies") and help the patterns missed. A role
is known for 365 heroes, before for 339.

**Checked by reading before that** the texts of the 60 most picked heroes on 2026-12-24, after a review
had found 10 of 40 wrong: 1 of 60 still has no role though its texts show one (Silvertide
Christy, who strengthens allies in ways the rule for supports does not count), and no false role
was seen. That is one reader's judgement of the texts, not of how the heroes are played. For 54
of all 394 heroes no rule fits; their role is unknown.

A team is asked for damage (damage dealer or bruiser), a front line (tank or bruiser) and help for
allies (support). Tank / turn two wants tanks and supports, Aggressive openers and damage dealers,
Control crowd control and debuffers, Counterattack bruisers. Standard means balanced: it likes who
brings what is missing, and at the start who brings two of the three at once. Flexible likes three
roles or more. These are general drafting ideas, not verified knowledge.

## Skills before the pick, beside 0.11 (2026-12-25)

On the 96 real matches below the value is 0.604 ± 0.058, with 0.11 it was 0.605. **So this is no proof of better
picks.** It changes who is suggested where matches say nothing, and why. In a replay of eight drafts of the owner the hero for
Ban Protection changed once. In 11 of 14 steps it has a reason beyond "often banned", in 3 it has none. The final bans
stayed the same.

## Version 0.11 beside 0.10

The same check as below with the same drafts (400 for each version, top players' figures until
2026-12-22): win rate apart from the most picked hero +3.3 and +3.2 points when chosen by matchups,
+1.7 and +1.7 when chosen by teammates (± 0.6 or 0.7 in each half). Whole teams won 57.1% and 57.1%
of their pairs, and 52.6% and 52.5%. On the 96 real matches below the value is 0.60 ± 0.06 for both. **So picks
are no worse and no better.** With a style chosen the pre-bans hit it harder (in 40 drafts for each
style on average 1.13 against 1.00 points beyond chance) and all ready heroes no less; without one they are the same.
The final ban changed in 6 to 16 of 192 cases.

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

- Real speeds of the opponent. The player's own Speed counts only against what is usual for an enemy opener, see "Who is usually faster". An order
  is given only where 5.3% or more lie between, since everybody starts with 0 to 5% Combat Readiness.
- A Warfare Rule whose words the app does not know: it then counts nothing, and that is said.
- Support Heroes, heroes banned for the season ([rules](draft_rules.md#unknown-or-not-built-in)).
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
`gaps`, `roster`, `review` and `notes`; `entered`, `their_style` and `fight` as told above. The Warfare Rule is
that of the draft (`Draft.warfare_rule`). The same situation always gives the same advice.

**Speed**, measured on the development machine with the counted season, every step of eight drafts:
with 77 ready heroes 11 ms in the middle and 30 ms at most (0.10 on the same machine: 8 and 31), with
all 394 ready 40 and 110 ms (33 and 48). A finished draft opened anew takes about 40 ms. Advice is worked out after the entered hero is on the screen.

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
