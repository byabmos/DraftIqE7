# The gear optimizer: its engine (H6, M16)

`src/draftiqe7/gear/` works out what the gear of an [imported account](account_import.md) adds up to and how to share it out
better between several heroes. **State: engine and two command-line tools. No page, and no entry in the app yet.** It never
changes anything in the game or in the import. Only RTA; Guild War will need priorities of its own.

| File | Holds |
|---|---|
| `sets.py` | Every set, what it gives and where the number is from |
| `stats.py` | Final stats from base stats, six pieces, sets, imprint, Exclusive Equipment; reforging |
| `heroes.py` | The heroes and gear of an import, ready to calculate with |
| `needs.py` | What a hero gains from which stat, with the sentence it comes from, and the ways to build it |
| `wishes.py` | What the player wants and what nobody may take away |
| `score.py` | How good a build is for one hero, as one number |
| `build.py` | Good builds for one hero |
| `search.py` | Sharing out between heroes, each piece once |
| `plan.py` | The list of exchanges, their order, and why |

## Try it
```
python tools/gear_check.py FOLDER                     compares calculated and stated Speed; counts only
python tools/gear_plan.py FOLDER --heroes "A,B,C"     a plan, the most important hero first
python tools/gear_plan.py FOLDER --heroes "A" --ways  what the app knows about A and its ways
```
`FOLDER` is a user data folder. Both copy its database and read only the copy. More choices stand at the top of each file:
`--at-most 6` exchanges, `--wish "A: Speed>=250, sets=speed+hit"`, `--give "D"`, `--league master`, `--as-reforged`.

## The stats
A share (such as 65% Attack) counts on the hero's own base value: six stars, fully awakened, as everybody is in World Arena.
Then the flat numbers, the sets, the imprint and Exclusive Equipment are added. The whole is rounded down.

**Proof** (2026-12-26, the owner's real file, 61 heroes with six pieces, against what the file states): Speed, Critical Hit
Chance, Critical Hit Damage, Effectiveness and Effect Resistance equal for all 61. Attack 59, Health 60, Defense 60. The rest is explained:

| Differs | Why |
|---|---|
| Attack of one, Defense of another | The other program adds what a passive skill always gives (Attack +50%, Defense +30%). Here it is left out |
| Attack of one | A new hero whose imprint the hero data does not have. The app says so |
| Health of one, by 1 | Rounding inside the other program: 27,653.0 becomes 27,652 there |

The Attack and Health of artifacts were taken from the file for this comparison (`--file`), because **the hero data does not have
them**. In a plan they are left out and it says so. They are the same before and after, so they change the comparison only a little.

The file counts gear of level 85 as if it were reforged. A plan counts gear **as it is now**, unless `--as-reforged` is given.

## Where each number is from
All read on 2026-12-25.

| What | Source | How sure |
|---|---|---|
| The order of the sum, shares, rounding, reforging, artifacts by level (13 times as much at +30) | Program code of the players' optimizer: [Fribbels](https://github.com/fribbels/Fribbels-Epic-7-Optimizer) (2026-12-11) and [RexQian's continuation](https://github.com/RexQian/Fribbels-Epic-7-Optimizer) (2026-09-03), `StatCalculator.java`, `reforge.js`, `artifact.js` | Agrees with the real file, see above. Not held against the game's own window by us |
| Health and Defense 20%, Attack 45%, Speed 25%, Critical 12%, Hit and Resist 20%, Destruction 60%, Revenge 12% Speed, Torrent -10% Health and +10% damage, Rage 30%, Penetration 15% | The same code, and the [E7Baron guide](https://e7baron.com/guides/new-player-progression-guide) (2026-09-15) | Two that agree. Older guides have lower numbers for Health, Defense, Attack and Destruction |
| Lifesteal 20%, Counter 30%, Unity 6%, Immunity, Injury, Protection | That guide | One source. No number of these is calculated with |
| Reversal: Speed 15%. Riposte | [Update of 2025-09-11](https://epic7db.com/news/911-thu-update-content) | The publisher's text |
| Warfare: Health 20%. Pursuit | [Update of 2026-01-08](https://e7baron.com/news/11721109) | The publisher's text |
| Weakening: Speed 15%. Fervor | [Update of 2026-06-04](https://epic7db.com/news/64-thu-update-content) | The publisher's text |
| Changing gear costs no Gold | [Update of 2025-08-28](https://epic7db.com/news/828-thu-update-content) | The publisher's text |
| Critical hits, Defense, limits of 100% and 350% | [Battle math](battle_math.md) | Players' calculators |

A set that is not in the table counts as "not known" and is named.

## What a hero needs
`needs.py` reads the facts of its skills ([skills.md](skills.md)): what it attacks with, what its damage, healing and barriers grow with, whether its
attacks always or never are critical hits, and whether it does something an enemy can resist. Each finding has its sentence.
What the texts leave open is listed as not known.

**There is no one right build.** A hero has several ways, each with how much each aim counts:
1. **As it is built now**, taken from where the player's gear goes. This is the reference and what is used unless the
   player chooses otherwise. If next to nothing goes into critical hits, they do not count.
2. One for each role that the app reads for the hero.
3. One for each [usual build](statistics.md#usual-builds-and-speed) of the league. Several stay several. Where they do not fit what the skills say, that
   is listed as an open question and nothing is ruled out.

A hero without six pieces has no first way; without a role or usual build either, it is named as not judged.

## How a build is judged
Six aims: damage (average hit), survival (Health and Defense), Speed, Effectiveness, Effect Resistance, healing and barriers. The value is the
sum of their logarithms, each by its share. So it counts how much an aim grows: +3% on the whole means about 3% more over all aims.

These are **our choices**, neither from the game nor measured:
- the shares of the ways 2 and 3;
- 1% more Speed counts twice and 1% more Effectiveness or Effect Resistance half, so that one good roll weighs about the same for each aim;
- if damage grows with two stats, both count alike, since the texts do not say in what proportion;
- the second hero counts half as much as the first, the third a third.

**What nobody loses without being asked:** no hero of the plan gets worse on the whole, none gets slower, no aim that counts falls by more than 5%, and Critical
Hit Chance not by more than 5 points. A hero keeps sets that do more than raise stats (such as Immunity or Counter), because that cannot be
counted. Locked pieces and heroes outside the plan stay as they are. A hero whose wish is not met yet may give up more for it; the plan shows what.

## How the search works
Each piece gets a price: what its stats are worth at a known build. With prices, the best build for each arrangement of sets is found
directly. The builds are judged exactly and improved by one piece and by two. Then the heroes take turns by importance, whoever loses a piece gets
a new build at once, pairs of heroes share again, and many small random exchanges shake the whole. The random numbers are always the same, so the same
input gives the same plan. It begins with what everybody wears and takes only steps that hold the rules, so it can be stopped at any time.

**How near is it to the best?** Compared with trying every share-out of small invented inventories:

| Heroes, pieces for each slot | Exchanges | Best found | Missed of the possible gain, on average |
|---|---|---|---|
| 1 hero, 4 pieces | Any | 40 of 40 | 0 |
| 2 heroes, 4 pieces | Any | 40 of 40 | 0 |
| 2 heroes, 4 pieces | At most 4 | 40 of 40 | 0 |
| 3 heroes, 4 pieces | Any | 28 of 30 | 0.6% (the worst: 13%) |
| 3 heroes, 4 pieces | At most 5 | 28 of 30 | 0.4% |

For a whole account the best is not known. On the owner's file (871 pieces, 10 heroes, tried with two groups of heroes) four longer
searches each from other beginnings found nothing better; while this was built, such a search once found 1.3% more of the gain.
**Time** on one core: 8 seconds for that plan (20 to 24 exchanges, 60 MB of memory), 5 to 6 seconds for 900 invented pieces and 10 heroes, 1 second for
4 heroes, about 25 seconds for 20 heroes.

## Not known, and limits
- Attack and Health of artifacts, and what artifacts do.
- The strength of each skill. The other program's data has numbers for it ([battle math](battle_math.md)); with them "damage" would be about the real skills.
- What sets such as Immunity are worth beside stats. So such a set is never proposed by itself.
- Damage of burn, bleed and bomb effects, damage that grows with Speed, stats that passive skills add in battle.
- Whether Effectiveness also counts for dispelling and for lowering Combat Readiness. It is taken as useful there.
- Some special gear of level 85 cannot be reforged. The import does not tell which.
- Pieces below +15 count as they are, not as what they could become.
- How much Effect Resistance or Speed opponents have is not in it.
- It says nothing about winning.

## Next steps
1. Artifact stats and skill numbers with the hero data, each with its source.
2. A page: choose heroes and their order, wishes, "at most so many exchanges", progress with Stop, the list to tick off.
3. "Gear these next": what a hero without gear could wear, and where a better piece would help most.
4. Turn order of the own team with the real Speeds (M17). Priorities for Guild War (M14).
