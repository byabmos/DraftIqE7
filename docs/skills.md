# What every skill does, as facts

`draftiqe7/skills` reads the skill texts of the installed hero data once and gives everybody else the same answer: picks, bans, the plan for
the fight, Arena, and later the calculation of a fight and the gear optimizer. The rule above all others: **a wrong fact is worse than none.** A
sentence is either read whole, word by word, or it is listed as not understood.

## The vocabulary (`model.py`)
A `Fact` is one thing a skill does, always with the sentence it comes from.

| Part | Holds |
|---|---|
| `when` | What sets it off: the use of the skill, all the time, start of battle, start and end of the own, an ally's, an enemy's or anybody's turn, an Extra Turn, being attacked, an attack on the whole team, a critical hit, lethal damage, death, evading, and what allies and enemies do. `OTHER` keeps the words of a trigger that has no name here |
| `who` | Whom it reaches: itself, one, some or all allies, the foremost, the back row, one by a stat, the same for enemies, the attacker, all heroes. `whom` keeps the words where they say more |
| `what`, `thing` | What it does and with what: attacks, extra damage, penetration, healing, barrier, buff, debuff, dispelling, stealing, Combat Readiness up or down, Extra Turn, revival, cooldowns, how long buffs last, stats, setting off a named skill, extra and Dual Attacks, counterattack, less or more damage, a limit for one hit, sharing damage, immunity, what is forbidden, Focus, Fighting Spirit and Soul, and rules about the skill itself (`NOTE`) |
| `amount`, `most`, `percent`, `turns`, `chance`, `times`, `grows` | How much, up to how much, for how long, how likely, how many, and with what it grows. Missing means the text gives none |
| `if_`, `limit` | Further conditions in the words of the text, and how often it can happen |
| `skill` | The follow-up skill it belongs to. It has the trigger of whatever sets that skill off |

## How it reads
1. Names of skills become one word each, so that nothing in a name is taken for an effect.
2. The text is cut into sentences. "Name: ..." begins a follow-up skill. "X can only be activated once ..." is noted at the facts it is about; if none fits, it is unread.
3. A sentence (`cursor.py`, `verbs.py`, `sentence.py`) is conditions, then actions. Every word has to be a verb the reader knows, whom, how much, how long, a known condition, or
   mere colour ("with a swordstorm"). In colour no word may stand that could belong to an effect. One word too many and the whole sentence is unread.
4. Set phrases of the game stand in `phrases.py`, conditions in `conditions.py`, the game's words in `words.py`.
5. "The target" is whoever was named last on the side the action is for. What names nobody goes to whoever its sentence named, else to the caster or the enemy attacked before.
6. In a passive skill nothing is "used": what names no trigger holds all the time.
7. That a skill attacks although it names no enemy ("Slashes with a sword") is known only from the enhancement "+5% damage dealt".

Each hero is read when first asked for and kept (`reader.facts`). All 394 take about 0.3 seconds here.

## How much is understood (2026-12-25, hero data of 394 heroes)
`python tools/skill_coverage.py DATA_FOLDER`, with `--unread` for the list and `--hero NAME` for one hero.

| | Number |
|---|---|
| Skill texts | 1,182: 1,144 read whole, 37 in part, 1 not at all |
| Sentences | 2,651, of them 2,602 read (98.2%) |
| Heroes read whole | 360 of 394 |
| Heroes with a marked passive | 209; the passive is read whole at 201 |
| Heroes whose passive or place counts in the advice | 118 of those 209, before 86. The others only raise their own stats or wait for their own turn, so nobody sets them off |

**Not understood**, 49 sentences: what only one hero has (missions, divinity, bullets, cloning, a changed battlefield), what the text itself leaves out ("chance value
unknown", half sentences of the source), and sentences that can be meant in two ways, such as a buff that may be needed for the second half of a sentence as well.
The hero's details say it under Skills, "What the app understands of it".

## How it was checked
- **Against the publisher's own labels:** the data marks each skill with effects, such as Stun or Dispel. More than 1,700 of these agree with a fact. Every
  disagreement was looked at: the label is about a condition, a value in percent or an older text.
- **Against the enhancements:** no skill with "damage dealt" is without an attack, except two passives.
- **By reading:** the three texts of 60 heroes drawn by chance, all passives and triggers of the other 334, and the active skills of 32 more. What was
  found wrong was repaired as a rule, not for one hero, and is in the tests with invented sentences.

## Limits
- Soulburn texts, artifacts, Exclusive Equipment and awakenings are not read yet.
- The strength of an attack is in no text. The data has no multipliers, so nothing here can calculate damage.
- Words such as "the enemy" in a passive can mean one or all. Where the text does not say, the fact says one.
- New wording in a later patch is unread at first. The tool shows it.
- `coach/warfare.py` still has patterns of its own for the four Warfare Rules.

## A gap in the hero data: what some skills cost (found on 2026-12-25)
29 skills in slot 2 or 3 had cooldown 0 and were not marked as passive. Looked up one by one: **16 use a resource** (5 Focus, 75 to 100 Fighting Spirit, 60 Mana ...), eight simply lack their cooldown of 4 turns, the others are passives. 22 of the 29 rest on two sources, 7 on one;
several figures are old. They belong into the reviewed knowledge, apart from the hero data, each with its sources. A skill without a known cost or cooldown is never taken as ready at the start.

## A bigger gap: the awakened form of the skills (found on 2026-12-25)
The third awakening improves one skill of nearly every hero, and heroes in World Arena are awakened. None of our sources holds the improved text (docs/data_sources.md has said so since 2026-12-23), so the facts are those of the form before it: by other pages, for example, a skill of
Faithless Lidica and one of Tori give an extra turn that our texts do not name. While the advice hardly used skills this mattered little; now it does. A source is being looked for. Until then a fact that is read is mostly right, but what is **not** there may still exist in the game.

**Found the same day:** gacha.gg has every hero with all three forms (maxed, before upgrades, after the third awakening). `ingest/heropages.py` reads a page; the maxed and awakened form becomes the one the advice reads, since everybody in World Arena is fully awakened with maxed skills (owner, 2026-12-25).
Our older texts are mixed: many carry all upgrades already, some do not. So nothing may be added to their numbers.
