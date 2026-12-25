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

## How much is understood (2026-12-25, 394 heroes, texts of the hero pages)
`python tools/skill_coverage.py DATA_FOLDER`, with `--unread` for the list and `--hero NAME` for one hero.

| | Older texts | Texts as in World Arena, same rules as before | With the rules added for them |
|---|---|---|---|
| Skill texts read whole | 1,144 of 1,182 | 1,089 | 1,151 |
| In part, not at all | 37, 1 | 82, 11 | 30, 1 |
| Sentences read | 98.2% | 96.1% | 98.8% (2,599 of 2,631) |
| Heroes read whole | 360 of 394 | 308 | 365 |

The middle column was counted with 286 of the 394 pages. The passives, counted with the older texts:

| | Number |
|---|---|
| Heroes with a marked passive | 209; the passive is read whole at 201 |
| Heroes whose passive or place counts in the advice | 118 of those 209, before 86. The others only raise their own stats or wait for their own turn, so nobody sets them off |

**Not understood**, 32 sentences: what only one hero has (missions, divinity, bullets, cloning, a changed battlefield), what the text itself leaves out ("chance value
unknown", half sentences of the source), and sentences that can be meant in two ways, such as a buff that may be needed for the second half of a sentence as well.
The hero's details say it under Skills, "What the app understands of it".

## How it was checked
- **Against the publisher's own labels:** the data marks each skill with effects, such as Stun or Dispel. More than 1,700 of these agree with a fact. Every
  disagreement was looked at: the label is about a condition, a value in percent or an older text.
- **Against the enhancements:** no skill with "damage dealt" is without an attack, except two passives.
- **By reading:** the three texts of 60 heroes drawn by chance, all passives and triggers of the other 334, and the active skills of 32 more. What was
  found wrong was repaired as a rule, not for one hero, and is in the tests with invented sentences.

## Limits
- Soulburn texts, artifacts and Exclusive Equipment are not read yet.
- The strength of an attack is in no text. The data has no multipliers, so nothing here can calculate damage.
- Words such as "the enemy" in a passive can mean one or all. Where the text does not say, the fact says one.
- New wording in a later patch is unread at first. The tool shows it.
- `coach/warfare.py` still has patterns of its own for the four Warfare Rules.

## A gap in the hero data: what some skills cost (found on 2026-12-25)
29 skills in slot 2 or 3 had cooldown 0 and were not marked as passive. Looked up one by one: **16 use a resource** (5 Focus, 75 to 100 Fighting Spirit, 60 Mana ...), eight simply lack their cooldown of 4 turns, the others are passives. 22 of the 29 rest on two sources, 7 on one;
several figures are old. They belong into the reviewed knowledge, apart from the hero data, each with its sources. A skill without a known cost or cooldown is never taken as ready at the start.

## The awakened form of the skills
Everybody in World Arena is fully awakened with all skills enhanced (owner, 2026-12-25). Until then our texts were a mix, and none had the
third awakening, which improves exactly one skill of every hero. Now the reader gets the last form from the hero pages
([data sources](data_sources.md#skill-texts-as-in-world-arena-hero-pages)); a hero whose page is not here yet keeps the older text. `Skill.form` tells which it is.

- **What changed in the advice:** 56 heroes have other roles by their texts, nearly all of them more: 16 more support, 14 more control or debuff, 8 more
  open for the team. Four are no damage dealers any more, since their damage grows with Health or they were reworked.
- **What the pages write differently** has rules of its own (in `reader._REWRITTEN` and the tables): "30.0%", "an attack that targets all
  enemies" for an attack on the own team, "damage reduction" and "damage share", a target described behind the effect, a skill that "changes to" another.
- **A follow-up skill whose trigger was not read** says so now ("by something the app does not understand"). Before, it counted as part of using the skill, which was a wrong fact.
- **Which skills are passive** the pages do not say, but for three heroes. They name turns for active skills only, so a skill in place 2 or 3 without turns is told by
  its words; what is left are the skills that cost Focus, Fighting Spirit or Mana.
- **Checked:** the improved skills of 24 heroes drawn by chance, fact by fact, and every sentence that a new rule reads (46 heroes). One wrong fact was found and repaired.
