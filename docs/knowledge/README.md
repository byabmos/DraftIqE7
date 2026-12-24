# Proposed counters, synergies and compositions (R3)

**Proposals only. Nobody has reviewed them, and nothing here is verified.** Each one waits
for the owner's review in the app's knowledge library (M9). Checked on 2026-12-24, season
Spring 2027 (since 2026-12-12).

| File | Holds |
|---|---|
| [proposals.json](proposals.json) | 110 entries: 76 counters, 30 synergies, 4 compositions |
| [sources.md](sources.md) | What was read, what was refused, what was not found |
| [check_proposals.py](../../tools/check_proposals.py) | The checker, see below |

## How an entry was made
1. The current skill texts had to show a mechanism: which skill or effect does what to whom.
2. Outside support was looked for: publisher's notes, guides, tournament reports, and
   results of matchups and pairs.
3. The labels follow fixed rules, not a feeling:

| Label | Given when |
|---|---|
| Community, **high** (7) | The skill texts show it, a written source names the same matchup or effect, **and** the results are much better than expected in 1,000 battles or more, at least half of them won |
| Community, **medium** (23) | The skill texts show it and a guide, note or analysis supports the matchup or the effect |
| Community, **low** (7) | As above, but another effect works against it, or the results do not clearly support it |
| Uncertain, **low** (73) | Only match results support it, or one tournament match, or the skill text is in doubt. Each entry says which |

No entry is called official: the publisher says what a hero is good at, never whom it beats.
**Two thirds of the entries are uncertain.** They are ideas to try, not advice. An independent
check of 47 entries on the same day led to a second reading of all of them, five removals and
these stricter labels. That check was not the owner's review.

Later on 2026-12-24 the skill texts were brought up to the publisher's balance notices. The 21
entries about heroes whose texts changed were read again: one was dropped, others corrected,
and seven new ones added. Each entry's history says what happened to it.

The `roles` are our reading of the skill texts. A hero without a role is one whose texts leave
it open. `rests_on` names each skill and, where a claim needs it, the definition of an effect.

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
43 heroes of [criterion 17](../release_plan.md#v10-acceptance-criteria), in this order.

**The strict rule:** a hero counts as covered only with at least one counter *against* it and
one synergy *with* it. By that rule **38 of 43** have both, but only **3** have both
with more than low confidence. In brackets: entries above low confidence.

| Hero | Counters against | Synergies with | Counters others | Teams | Strict rule |
|---|---|---|---|---|---|
| Lisette | 4 (3) | 1 (0) | 0 (0) | 0 | both |
| Psyche | 4 (0) | 6 (4) | 7 (6) | 1 | both |
| Rhianna and Luciella | 1 (0) | 1 (0) | 0 (0) | 0 | both |
| Lady of the Scales | 2 (2) | 3 (0) | 2 (0) | 1 | both |
| Bunny Girl Mafia Yufine | 2 (0) | 3 (0) | 2 (0) | 0 | both |
| Bunny Girl Maid Cecilia | 2 (0) | 1 (0) | 1 (0) | 1 | both |
| School Nurse Yulha | 1 (0) | 1 (0) | 1 (1) | 0 | both |
| Notos | 2 (0) | 2 (1) | 5 (0) | 1 | both |
| Harsetti | 1 (0) | 2 (1) | 3 (2) | 0 | both |
| Shepherd of the Dark Diene | 4 (4) | 2 (1) | 3 (0) | 1 | both |
| Sea Phantom Politis | 1 (0) | 1 (0) | 3 (0) | 0 | both |
| Monarch of the Sword Iseria | 1 (1) | 0 (0) | 2 (1) | 0 | **open:** no synergy |
| Estelle | 3 (1) | 2 (1) | 0 (0) | 1 | both |
| Uncharted Pioneer Politis | 1 (0) | 1 (0) | 2 (0) | 1 | both |
| Perfumer Byblis | 3 (0) | 3 (0) | 1 (0) | 1 | both |
| Mort | 1 (0) | 3 (0) | 4 (3) | 1 | both |
| Eye of the Abyss Fumyr | 0 (0) | 2 (0) | 0 (0) | 0 | **open:** no counter against |
| Mei Lin | 4 (0) | 1 (0) | 1 (0) | 0 | both |
| Zio | 1 (1) | 1 (0) | 0 (0) | 0 | both |
| Boss Arunka | 2 (0) | 1 (0) | 2 (0) | 1 | both |
| Tidal Rift Elvira | 1 (0) | 2 (0) | 1 (0) | 0 | both |
| Arbiter Vildred | 2 (0) | 1 (0) | 0 (0) | 0 | both |
| Belian | 1 (0) | 1 (0) | 3 (2) | 0 | both |
| Midnight Gala Lilias | 2 (0) | 1 (0) | 1 (0) | 0 | both |
| New Moon Luna | 1 (1) | 1 (0) | 2 (0) | 0 | both |
| Aubade Ludwig | 3 (2) | 1 (0) | 1 (0) | 0 | both |
| Salome | 1 (0) | 1 (0) | 0 (0) | 0 | both |
| Nil | 1 (0) | 2 (2) | 1 (1) | 0 | both |
| Maid Chloe | 3 (0) | 1 (1) | 0 (0) | 0 | both |
| Rinak | 3 (2) | 2 (0) | 1 (0) | 1 | both |
| Lone Crescent Bellona | 2 (0) | 1 (0) | 2 (0) | 0 | both |
| Haru | 1 (0) | 1 (0) | 1 (0) | 0 | both |
| Genesis Ras | 1 (0) | 1 (0) | 0 (0) | 0 | both |
| Elvira | 1 (1) | 0 (0) | 3 (0) | 0 | **open:** no synergy |
| Ivana | 1 (1) | 0 (0) | 1 (1) | 0 | **open:** no synergy |
| Kawerik | 1 (0) | 0 (0) | 2 (0) | 0 | **open:** no synergy |
| Empyrean Ilynav | 1 (0) | 1 (0) | 2 (0) | 0 | both |
| Schniel | 1 (0) | 1 (0) | 2 (0) | 0 | both |
| Frieren | 2 (1) | 1 (0) | 0 (0) | 0 | both |
| Setsuka | 4 (2) | 1 (1) | 1 (0) | 0 | both |
| Hecate | 1 (0) | 1 (0) | 6 (4) | 0 | both |
| Tactical Archetype Coli | 1 (1) | 1 (0) | 1 (0) | 0 | both |
| Aube | 1 (0) | 1 (0) | 2 (0) | 1 | both |

**Still open**

| Hero | Missing | What was looked at |
|---|---|---|
| Eye of the Abyss Fumyr | Counter against | Good results of Psyche and of Rhianna and Luciella, but no mechanism we can show |
| Monarch of the Sword Iseria | Synergy | Estelle, Salome and Schniel fit the texts, the results show no clear gain |
| Elvira | Synergy | Lady of the Scales and Rhianna and Luciella do well, without a clear mechanism |
| Ivana | Synergy | Belian does well beside her, without a mechanism; a guide names only heroes outside the 43 |
| Kawerik | Synergy | His new texts name no partner, and no pair with a clear gain has a mechanism. A counter against him was found |

Briar Witch Iseria and Sinful Angelica are not among the 43; they are here as answers to
Lisette.

## Check in the game first
- **Jenua:** our text of her third skill may be older than the change of July 2026.
- **Warfare Rules** (Champion and above, one per match): 10 Souls at the start, a barrier at the
  start, 30% less Evasion or 50% more Effect Resistance. Entries about Souls and Evasion name
  their rule. Whatever needs a debuff to land is weaker under the last one.
- **Arbiter Vildred with Bunny Girl Mafia Yufine:** does his death count although he returns?
- **Sea Phantom Politis:** do Souls, Mana and Fighting Spirit count as the "resources" she halves?
- **Frieren:** does her resource bonus raise the Fighting Spirit that comes from lost Health?
- **Eye of the Abyss Fumyr with Genesis Ras:** does a detained enemy count as missing?
- **Notos:** does his battlefield also stop buffs that cannot be dispelled, such as Boss
  Arunka's Ferocious Stand and Yulha's superhumanization?
- **Zio:** does his passive skill hold against Psyche's full lock on pushes?
- **Perfumer Byblis:** does her passive skill still work while Aube holds her?
- **Salome:** can her copy of Notos use his third skill at once?
- **Psyche:** our text does not mention the counterattacks a guide describes.

## Considered and left out
Either the results gave no support, or a second reading found that the mechanism does not hold.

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
| Harsetti against Kawerik | His damage no longer grows with Speed |
| Psyche against Zio | The clearest results of all, but no mechanism found: his damage grows with present Health, so her heal is no reason |
| Ivana against Zio | Being safe from his pushback explains too little |
| Sea Phantom Politis against Frieren | Frieren's own resource bonus undoes most of the cut |
| Zio against Empyrean Ilynav | Her Penetration Resistance works against it |
| Eye of the Abyss Fumyr against Monarch of the Sword Iseria | The next ally in line probably takes the removed hero's place |
| Popular pairs without a visible mechanism | Popularity is not a reason |

## Checking the file
The hero data is private, so give its place on the command line:

```
python tools/check_proposals.py docs/knowledge/proposals.json --heroes <hero_data/heroes.json>
```

It refuses unknown heroes, missing evidence, fingerprints that do not fit the current skill
text or effect, texts over 300 characters, eight or more words in a row from a skill or effect
text, unknown roles, and more than low confidence on match results alone. Without
`--heroes` it checks the form only and says so. After a balance change the fingerprint of a
changed skill no longer fits: read that entry again before correcting it.
