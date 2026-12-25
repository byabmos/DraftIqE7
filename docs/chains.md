# Who moves after whom

The owner, 2026-12-25: "other characters are being pushed up by certain skills", and "it's not every unit that just starts a match with their S3".
The facts of the skills ([skills.md](skills.md)) say what each hero does and what it waits for. Here they are put together.

| Module | What it answers |
|---|---|
| `coach/board.py` | One skill is used: what follows for everybody on both sides, step by step |
| `coach/chain.py` | `opening`: how one hero begins. `after`: the steps of one skill. `sequence`: the first turns of a team, and `told` in words |
| `coach/pairs.py` | `Chains.between`: whether one hero of a team really changes when another one acts |
| `knowledge/openings.json` | Openings and skill costs that sources report, each with address and day |

## How it counts
1. **The start:** what a skill gives at the start of battle: buffs, Combat Readiness, Focus, Fighting Spirit.
2. **The skill:** each of its facts comes true, comes true under a condition nobody can see yet (`Step.needs`, in the words of the text), or does not.
3. **The answers:** whoever waits for what happened answers, and that can set off the next answer, at most four in a row. Each answer counts once for each skill used.
   What a sentence uses up is taken away once the whole sentence has been read.
4. **The end of the turn:** "when Fighting Spirit is full" and the like.
5. **Full** is 100 for Combat Readiness and Fighting Spirit. For Focus the texts do not say when it is full, so a condition "when Focus is full" stays open.

| It respects | How |
|---|---|
| Rules that take something away, on both sides | Combat Readiness, Fighting Spirit, Focus or every resource, wholly or in part; on whose turn; in which of two forms |
| Who cannot gain or lose Combat Readiness | Nobody lives on what such an enemy cannot lose. As long as not all four enemies are known, the others can |
| Chance | Two chances in a row are multiplied and said. A chain with chance is no link and is not told as the start |
| Resistance | Whatever rests on Combat Readiness taken from an enemy says "if it lands" |
| Several enemies hit | If one alone is not enough, it says "can": the texts do not say whether each counts |
| A battlefield without buffs | From the turn on in which it is made |

**What is missing in the texts is not denied.** Artifacts, sets, Exclusive Equipment and, for some heroes, the last awakening are not in them. With better texts there are
more links, with no change here.

## How a hero begins
Only what decides something is said, in this order:
1. what several sources say (`Known.REVIEWED`: at least two sites that agree);
2. what the texts decide (`TEXT`): a skill with an Extra Turn costs none, so it comes before the others; a skill that attacks nobody and brings the state another one asks for;
   a Soulburn that gives an Extra Turn and can be paid for;
3. the only skill known to be ready (`ONLY`): that is no order, only no choice;
4. what one source says (`REPORTED`), only where all this leaves the order open, and called so.

Everything else is **open**, with the reason in words:
- two skills are ready and nothing decides between them;
- a skill starts on cooldown. Three sites say that the Warfare set takes that away, and nobody's gear is known;
- a skill has no cooldown in our data. It costs a resource, or our data lacks its cooldown. It is ready only if at least two sites agree on the cost and the hero has that much at the start.

**Soul:** how much a side starts with is not known ([battle_rules.md](battle_rules.md)), so none is counted unless the Warfare Rule of the match gives it. A Soulburn paid with Health is
always possible. In the Arena nobody uses one.

## The proof case
Found from the facts, never by a name: one hero takes 40% Combat Readiness, the other starts with 60 Fighting Spirit and gains what enemies lose. 60 + 40 = 100, full, 100% Combat
Readiness, and its third skill gives it an Extra Turn, because it is now possessed. An enemy who forbids Fighting Spirit or Combat Readiness, or four who cannot lose any, end it.

## Two of one team
`Chains.between` plays each skill of one hero, then a skill of an enemy and a turn of the other hero. What the other one gets out of it counts only if it would not get it **beside anybody
who attacks**, cannot give it to itself, and needs no luck but a Critical Hit.

| Link | Points |
|---|---|
| Fills its resource, or gives it a turn: it acts right after | 2; 1 if several enemies have to be hit |
| A skill that can let an ally of choice act at once, for heroes who deal damage | 1 |
| It acts with the foremost ally, and this one is soon on its turn again | 1. The places then put that one in front |
| Sets off one of its skills, or at least 20% Combat Readiness; or its answer helps the team (no hero of today's data) | 1 |

A third hero on either side that stops it takes the link away. As before, all skills together count at most 3, and nothing where counted matches of the two are clear.

## Do the links mean something?
Held against the counted partners of the top players, 2026-12-12 to 22: how much better two heroes did together than each by itself lets expect. Points of win rate, 95% range.

| Pairs | Linked | Not linked |
|---|---|---|
| 200 matches or more | 21 pairs: **+5.0 ± 2.0** | 1,297 pairs: −0.5 ± 0.2 |
| 30 to 199 matches | 50 pairs: +0.6 ± 2.4 | 1,713 pairs: −0.9 ± 0.4 |

With the texts of maxed and awakened heroes, which the app is to get next, it is the same picture: 23 pairs +4.8 ± 1.9, and 56 pairs +0.3 ± 2.2.

**Read this with care.** The rules were shaped while looking at the pairs with 200 matches, so the first row flatters them. In the second row, which nobody looked at for that, the difference
is small and can be chance. Against other partners of the same hero (50 matches or more, chance worked out by mixing the partners 4,000 times):

| Link | Pairs | Better by | By chance |
|---|---|---|---|
| Acts right after | 7, of 2 waiting heroes | +8.1 | 0.2% |
| An ally of choice acts at once | 16, all with one giver | +1.9 | 8% |
| With the foremost ally | 11, of 1 waiting hero | +2.5 | 7% |
| Combat Readiness | 4, of 1 waiting hero | +6.2 | 2% |
| Sets off a skill | 20, of 4 waiting heroes | −1.1 | 77% |

So only "acts right after" is shown to win matches, for two heroes. **That one skill sets off another is true by the texts, but does not show in the results.** It stays at one point, and only
where no counted matches speak.

**Links that were dropped for it:** "debuffs from an ally" (19 pairs, +0.6 ± 1.5: nearly every team places debuffs), and a hero that gets "a buff" it can give itself.

**What no rule explains.** The 40 pairs with the largest gap and no link were read. Their reasons are of another kind than who moves when: one forbids counterattacks and the other attacks often;
one revives or shields and the other deals the damage; one strips or slows all enemies before the other hits; both do without Combat Readiness beside somebody who forbids it. No rule was made up for them.

## Limits
- The opponent's Speeds are not known, so nobody is said to move before an enemy.
- Whoever a player or a stat chooses ("an ally", "the ally with the highest Attack") is not guessed. Such a push is in no sequence.
- Answers to being attacked are not followed: whom the opponent attacks is not known.
- How long buffs last is followed only so far: what lasts one turn at the start does not count later.
- A cooldown is not counted down: the start is told, not the whole fight.
