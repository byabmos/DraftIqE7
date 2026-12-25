# Warfare Rules in World Arena (G1)

Research of 2026-12-25; the list of the season was read again in the publisher's own posts the same day.

**When:** ranked World Arena, if **both** players are in Champion league or higher. One rule for each match, at random, shown after the
opponent is found and **before the pre-bans**. ([Notice of 2025-09-11](https://epic7db.com/news/911-thu-update-content), a copy; the
[in-game help](https://www.gacha.gg/epic-seven/modes), a copy without a date, says the same; so does the owner.) In a Mock Battle they can be
switched on or off by the room. So a player below Champion never meets one, and one in Champion may see none, if the opponent is below.

**Spring 2027**, from 2026-12-12, end not announced. In force since 2026-11-19. Source: the publisher on Steam,
[2026-12-09](https://store.steampowered.com/news/app/5019180/view/703287371091673110) and
[2026-11-18](https://store.steampowered.com/news/app/5019180/view/694277726961403298).

| Rule | Effect |
|---|---|
| Support | 10 Soul at the start of battle |
| Defense | A barrier at the start of battle, proportional to level, for 2 turns |
| Special | Evasion decreased by 30% |
| Resistance | Effect Resistance increased by 50% |

The season before (Fall 2026) had other effects under the same names: Offense, Soulburn damage +15%; Defense, recovery and barriers +30%.
A new list comes about three times a year, in the first week of a pre-season; one rule can also change within a season (Defense on
2026-06-04).

## How the app keeps up
The hero channel fetches the publisher's posts from Steam's news service anyway. The channel **Warfare Rules** reads that file after each of
its checks and asks nobody itself (`ingest/warfare.py`, `updates/warfare.py`). It keeps what it read in `updates\warfare.json`.

| Form of notice | Read as |
|---|---|
| Heading "■ Spring 2027 Season Warfare Rules" with lines "- words [Name]" | The whole list, from the first day of that season in the schedule table |
| Table "Warfare Rules / Effect" | The whole list, from the day of the patch. If a line before it names the rules in brackets ("[Defense] Warfare Rules will be updated"), only those change |
| "The new Warfare Rules are scheduled to be updated on 11/19" | The old list ends that day |

- **A new season is recognised** by its row "... Season Beginning" in the schedule, by the heading with its name, or by the announced day.
- **Without a list that can be read the rules are unknown from that day**, never the old list, and the app says why. So it was in Spring 2026, whose
  notice named none. The same holds for a notice that changes the rules in another form.
- **A failed look** changes nothing: the last good list stays. After 14 days without a look, and for a list older than 130 days, the app says that
  it may be out of date. A new season in words the reader does not notice at all shows only by that.
- A rule is known by its **words**, not its name. Words the app does not know are shown and count nothing.
- **Checked** with the 24 posts that Steam holds and 15 copies of older notices: all eight lists and changes in them and all four announcements were
  read, Spring 2026 was reported as unknown, and nothing was found in the others.

**In a draft.** `Draft.warfare` keeps the rule's id, name and words, or "None shown" or "Another rule". `Draft.match` is ranked or Mock Battle; in a
[Mock Battle](https://epic7db.com/news/911-thu-update-content) the room decides, whatever the league. See [draft rules](draft_rules.md#the-warfare-rule-in-a-draft).

## What follows for a draft
Derived from the rules' words and our skill texts (`coach/warfare.py`). **Not confirmed by results**; statistics by rule exist only where automated
reading is forbidden (slendy.gg, E7 RTA Bot). One rule counts at most 3 points for a hero. The same holds for the opponent's heroes.

| Rule | Points | Who | Heroes |
|---|---|---|---|
| Special | −3 | Gains something from evading (Violet, Setsuka, Fern) | 8 |
| | −2 | Steady Evasion of their own (Hwayoung, Lone Crescent Bellona) | 6 |
| | −1 | More Evasion for some turns (Milim, Celine) | 6 |
| Defense | +2 | Stronger against a barrier (Arunka, Haru, Operator Sigret), or turns barriers (ae-NINGNING) | 4 |
| | +3 | Both turns barriers and needs one (Desert Jewel Basar) | 1 |
| | +1 | Stronger with an own barrier (Peira) | 1 |
| Support | +2 | An effect that needs at most 10 Soul (Aubade Ludwig, Frieren), or a Soulburn for 10 that gives an extra turn (Judith, Little Queen Charlotte, Witch of the Mere Tenebria) | 5 |
| | +1 | A Soulburn for 10 that shortens a cooldown, attacks once more or ignores Effect Resistance; takes Soul from the opponent. Ambitious Tywin has both: +2 | 54 |
| Resistance | +2 | Stuns or debuffs that always ignore it (Abyssal Yufine, Psyche) | 2 |
| | +1 | Can ignore it, and does not depend on it (Straze, Ken) | 7 |
| | −2 | Debuffers and crowd control who deal little damage (Peira, Tenebria) | 72 with the next row's 77 |
| | −1 | The same with much damage, or if a skill ignores it with a Soulburn or under a condition | 149 in all |

| Playstyle | Helped by | Hindered by |
|---|---|---|
| Aggressive / tempo | Support | Defense |
| Tank / turn two | Defense | |
| Control | | Resistance |

**How it was checked (2026-12-25).** Every sentence of all 394 heroes that names Evasion (21 heroes), a barrier or shield (87), Soul (29, and 386 heroes
with a Soulburn) or Effect Resistance (42, and 65 Soulburns) was read beside the result, and the sentence behind each of the 149 losses under
Resistance. That is one reader's judgement. **Nearly found, and rightly left out:** Zeno (lowers the enemy's Evasion); Benimaru's Multilayer
Barrier and Ainz Ooal Gown's Mana Barrier; 80 heroes who only give barriers; Ivana, Veronica, Milim and Kane, where only a side effect ignores
Effect Resistance; Rinak, whose sentence is about herself; heroes with Effect Resistance of their own. **Missed:** Angel of Light Angelica and Beehoo
under Resistance, since `coach/roles.py` takes "inflict cannot buff" for something not done.

**Not judged:** Belian (does she hold back this Soul too?), Psyche (does it become Mana?), Saria (the price of her Soulburn is not in our data), artifacts
such as Aubade Orb, and whether barriers add up.

**Unknown:** whether both teams get the effect (read so, since the rule is applied "to that match"); whether 30% and 50% are points or a share;
the size of the barrier and whether it can be dispelled; the odds of each rule.

**Support Heroes** are for players below Champion only, so they never meet a rule; their list is not published. **Heroes banned for a season:**
in Fall 2026 Bunny Girl Mafia Yufine and an artifact; for Spring 2027 the notices name none, which proves nothing.

**To see in the game (owner):** the list of Warfare Rules with its detail texts in the World Arena lobby; a Mock Battle with each rule on.
