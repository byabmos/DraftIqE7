# Proposed counters, synergies and compositions (R3)

**Proposals only. Nobody has reviewed them, and nothing here is verified.** Each one waits
for the owner's review in the app's knowledge library (M9). Checked on 2026-12-24, season
Spring 2027 (since 2026-12-12).

| File | Holds |
|---|---|
| [proposals.json](proposals.json) | 91 entries: 66 counters, 21 synergies, 4 compositions |
| [sources.md](sources.md) | What was read, what was refused, what was not found |
| [check_proposals.py](../../tools/check_proposals.py) | The checker, see below |

## How an entry was made
1. The current skill texts had to show a mechanism: which skill or effect does what to whom.
2. Outside support was looked for: publisher's notes, guides, tournament reports, and
   results of matchups and pairs.
3. The labels follow fixed rules, not a feeling:

| Label | Given when |
|---|---|
| Community, **high** (10) | The skill texts show it, a written source names the same matchup or effect, **and** the results are much better than expected in 1,000 battles or more |
| Community, **medium** (72) | The skill texts show it, and either a written source or the results support it |
| Community, **low** (2) | As above, but the claim rests on an unconfirmed reading of a skill text |
| Uncertain, **low** (7) | The skill text may be out of date, the mechanism is partly a guess, or the evidence is one match or pairs of a team |

No entry is called official: the publisher says what a hero is good at, never whom it beats.
**50 of the 91 entries have results as their only outside support.** Look at those first.

## What the results can and cannot say
They come from [e7meta](https://github.com/Joordy18/e7meta): 165,540 battles of about 1,100
top-ranked players and their opponents, 12 to 22 December 2026. An entry says only how many
battles there were, roughly, and in which direction they point. The figures themselves are
other people's statistics and stay outside the repository.

| Words in an entry | Meaning: win rate above what both heroes' own win rates predict |
|---|---|
| "much better" | 5 points or more, at least 4 standard errors |
| "better" | Less than that, but at least 2.58 standard errors |
| "not provably better" | Could be chance. Named as a limit |

- They show that something happened, not why. The rest of the team also plays a part.
- e7meta itself found that only **about a fifth** of such gaps held in later battles.
- The results were known when the entries were chosen. A mechanism found for a visible
  result is weaker evidence than one predicted before. The statistics of later weeks (M12)
  are the real test.
- "Better than expected" can still be a losing matchup. Such entries say so in their limits.

## Heroes covered
The heroes that together make up 90% of all picks and pre-bans in e7meta's public
[statistics](https://raw.githubusercontent.com/Joordy18/e7meta/main/public/data/rta/stats.json)
of 2026-12-23: picks and pre-bans were added up per hero, sorted, and counted until 90% was
reached. Codes for monsters were left out, and the codes of one hero joined. That gives the
43 heroes of [criterion 17](../release_plan.md#v10-acceptance-criteria), in this order:

| Hero | Counters others | Is countered | Synergies and teams | Note |
|---|---|---|---|---|
| Lisette | 0 | 4 | 1 | |
| Psyche | 6 | 1 | 4 | |
| Rhianna and Luciella | 0 | 1 | 1 | |
| Lady of the Scales | 2 | 2 | 2 | |
| Bunny Girl Mafia Yufine | 2 | 2 | 2 | |
| Bunny Girl Maid Cecilia | 1 | 2 | 2 | |
| School Nurse Yulha | 1 | 0 | 1 | |
| Notos | 2 | 2 | 3 | |
| Harsetti | 4 | 1 | 1 | |
| Shepherd of the Dark Diene | 2 | 4 | 3 | |
| Sea Phantom Politis | 3 | 1 | 1 | |
| Monarch of the Sword Iseria | 1 | 2 | 0 | |
| Estelle | 0 | 3 | 3 | |
| Uncharted Pioneer Politis | 2 | 0 | 2 | |
| Perfumer Byblis | 0 | 3 | 3 | |
| Mort | 4 | 0 | 4 | |
| Eye of the Abyss Fumyr | 1 | 0 | 1 | |
| Mei Lin | 1 | 3 | 0 | |
| Zio | 1 | 3 | 0 | |
| Boss Arunka | 2 | 2 | 2 | |
| Tidal Rift Elvira | 1 | 1 | 2 | |
| Arbiter Vildred | 0 | 1 | 1 | |
| Belian | 3 | 0 | 0 | |
| Midnight Gala Lilias | 1 | 2 | 0 | |
| New Moon Luna | 2 | 0 | 1 | |
| Aubade Ludwig | 1 | 3 | 0 | |
| Salome | 0 | 1 | 1 | Only low confidence: **open** |
| Nil | 1 | 1 | 2 | |
| Maid Chloe | 0 | 3 | 1 | |
| Rinak | 0 | 3 | 3 | |
| Lone Crescent Bellona | 1 | 2 | 0 | |
| Haru | 1 | 0 | 1 | |
| Genesis Ras | 0 | 1 | 1 | |
| Elvira | 2 | 1 | 0 | |
| Ivana | 2 | 0 | 0 | |
| Kawerik | 1 | 1 | 0 | Only low confidence: **open** |
| Empyrean Ilynav | 2 | 2 | 0 | |
| Schniel | 2 | 0 | 1 | |
| Frieren | 0 | 3 | 1 | |
| Setsuka | 1 | 3 | 0 | |
| Hecate | 5 | 1 | 0 | |
| Tactical Archetype Coli | 0 | 1 | 1 | |
| Aube | 2 | 0 | 2 | |

**Still open:** Salome and Kawerik have only entries of low confidence. Many heroes appear in
no entry as the one who counters (a 0 in the first column); nothing was added to fill the gap.
Briar Witch Iseria and Sinful Angelica are not among the 43; they are here as answers to
Lisette.

## Check in the game first
- **Kawerik and Monarch of the Sword Iseria:** a
  [guide](https://allthings.how/epic-seven-9-17-balance-patch-kawerik-rework-and-frida-buff/)
  describes changes of 17 September 2026 that our hero data does not show. The same holds
  for Frida, Elena and Desert Jewel Basar, who are not covered here.
- **Sea Phantom Politis:** do Souls and Fighting Spirit count as the "resources" she halves?
- **Frieren:** does her resource bonus raise the Fighting Spirit that comes from lost Health?
- **Eye of the Abyss Fumyr with Genesis Ras:** does a detained enemy count as missing?
- **Notos:** does his battlefield stop Boss Arunka's Ferocious Stand?
- **Salome:** can her copy of Notos use his third skill at once?
- **Psyche:** our text does not mention the counterattacks a guide describes.

## Considered and left out
The idea looked right in the skill texts, but the results gave no support or contradicted it.

| Idea | Why not |
|---|---|
| Ivana against Lady of the Scales | A guide recommends it; results show no gain |
| Ivana against Elvira | No gain |
| Rhianna and Luciella against Estelle, by ignoring shared damage | No gain |
| Eye of the Abyss Fumyr against Boss Arunka | Won one tournament set; results show no gain |
| Midnight Gala Lilias against Estelle | No gain |
| Hecate against School Nurse Yulha's revival | Slightly worse than expected |
| Lisette with Notos | Clearly worse, although a guide suggests a team with both |
| Rinak with Perfumer Byblis | Used in the world championship; results show no gain |
| Zio with Aube or Uncharted Pioneer Politis | Won one championship set; results are worse than expected |
| Popular pairs without a visible mechanism | Popularity is not a reason |

## Checking the file
The hero data is private, so give its place on the command line:

```
python tools/check_proposals.py docs/knowledge/proposals.json --heroes <hero_data/heroes.json>
```

It refuses unknown heroes, missing evidence, fingerprints that do not fit the current skill
text, texts over 300 characters, and eight or more words in a row from a skill text. Without
`--heroes` it checks the form only and says so. After a balance change the fingerprint of a
changed skill no longer fits: read that entry again before correcting it.
