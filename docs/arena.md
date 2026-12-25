# Arena (G11): what is known (research of 2026-12-25)

Not World Arena. A set team of four defends without its player, one attacks it with four. **No bans** (owner; no source names any).

| Fact | Source | Sure |
|---|---|---|
| Points lost differ by league; the same on offence and defence but in Emperor | [Publisher's notice, copied by E7Baron](https://e7baron.com/news/12120925), 2026-02-19 | High |
| From Emperor V defence formations are "displayed randomly" | The same | High, but the meaning is unclear |
| Changing the opponents keeps a winning streak, five times a day | The same | High |
| Season 2027-1 began on 6 or 7 December 2026 | [Steam news](https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=5019180&count=100&maxlength=0), 2026-11-18 | High; that the week turns at the same hour is inferred |
| The defence attacks by element first, then the lowest share of Health | [One guide](https://e7baron.com/guides/new-player-progression-guide), 2026-09-15 | Medium |
| **Strategy Guide in the game:** win rate and number of matches of teams that attacked the same defence; only below Legend | The notice of 2026-02-19 | High that it was added; whether it is still there is to be seen |
| The in-game help calls it **Attack Guide**: the ten attacks with the highest win rate against a defence of four; "Copy" | [Battle rules](battle_rules.md) | High |
| A long fight punishes the attacker (Protector's Punishment); three opponents at a time; the week is reckoned as one; from Emperor V hidden data | The same | High; [numbers](battle_rules.md#protectors-punishment-arena) from one site |

**No public statistics of attacking teams were found.** The player may read the Strategy Guide in the game and enter what it says: own
input, so nothing stands against it.

**What advice can rest on:** elements; dangers and missing answers from the skill texts (revival, immortality, counterattacks,
invincibility, cleansing); the own geared heroes; the player's own recorded results against such teams, with their number; what
the player copies from the Strategy Guide. **Never claimed:** a chance to win, "this beats that", the enemy's speed or the order of turns.
World Arena figures are not used for it: other rules, other teams.

**Built (`coach/arena.py`):** each geared hero is judged by itself, then the best 22, the two best for each need and for each danger, and the two best
baits are combined to fours. Counted:

| What | Points |
|---|---|
| Each danger of the defence that somebody in the team answers | 3; half if either the danger or the answer waits for its moment (below) |
| Each enemy with the weaker element, for a hero who deals damage; with the stronger one | 1; −1 |
| What skills set off, for a hero and against it | 1 or 2 for each enemy, together at most 2 each way: a passive that four set off is not four times as good |
| Damage, front line, help for allies: each that nobody brings | −4 |
| What two of the team do for each other | −2 to 2 |
| The playstyle | 1 |
| **Bait:** the own hero who is probably hit first is sturdy, their better element draws them, and no other own damage dealer is weak to one of them | 2 |
| The one probably hit first gets something out of it by its own skill | 1 or 2 |
| **Alone:** the one probably hit first is not sturdy, and nobody else brings what it brings | −2 |
| The enemy whom the own team probably hits first gets stronger by it | −1 |
| An own damage dealer whose skill always hits the foremost enemy, by the element of whoever stands there | 1 or −1 |

**These numbers are our own judgement and were never held against results**, since there are none. What a defence forbids itself by a rule for all
heroes is no danger. Who hits whom is worked out for the best 2,500 fours only, which changed nothing in ten trials and keeps it quick.

**Who is probably hit first** (`_Auto`): each damage dealer of the other side goes for a hero it has the better element against, else for a neutral one, last for one
it is weak against; among these for the one who can take the least, which stands for the smallest share of Health after the first hits. That is told by base
Health and Defense (`calc.effective_health`), **without gear**. Whoever most of them choose is named, always with "probably". Sturdy means Tank, or in the upper third of
Health and of Defense. A defence of one's own has no known attackers, so only the last part of the rule is left.

**What waits for its moment** counts half: a revival, Immortality or an answer that only an active skill has, since Auto uses it whenever it is ready. A passive or the basic
skill counts whole. Sentences that need a Soulburn or an amount of Soul are taken out before anything is read, so they are neither help nor danger.

**Places** count only where a skill names one, on both sides: works only in front, helps the foremost ally, always hits the foremost enemy. A defender whose
skill works only at another place is shown so. If a defender always hits the foremost, the own hero who can be spared best stands in front, as in World Arena
(`coach/places.py`).

**The page (`ui/arena_page.py`, parts in `ui/arena_parts.py`).** Three questions, one after the other: who defends, with which four, won or
lost. The defenders stand in a formation as the attacker sees it, their Front towards "You". A tap on a hero takes it in hand, a tap on a place puts it
there; a placed hero is taken up again by a tap and moved, exchanged or corrected. A typed name goes to the next free place in the order Front, Top, Bottom,
Back, or to the place tapped before. The advice is there from the first defender on, 15 ms after the hero is drawn. A tap on a hero of the team exchanges it, also for one who is
not Ready; the team is then judged like a suggested one. Undo goes back step by step and also takes back a kept result. A new hero without data is
entered by name: a team is still suggested, and nothing is claimed about that hero. "Dangers" with no answer among the Ready heroes say so.

**Own results (`db/arena.py`, database format 5).** Four tables, each row of one profile and deleted with it:

| Table | Holds |
|---|---|
| `arena_battles` | Day and time, the four defenders, the own four, won or lost. Both teams sorted, so any order is the same team |
| `arena_weeks` | For each Monday, how many battles the own Defense Team won and lost, or that the question was left |
| `arena_guide` | What the player read in the Attack Guide: team, win rate, matches, day of the entry |
| `arena_defenses` | The own Defense Team at its four places |

- Only battles against exactly the same four count, since nothing says that a similar defense is alike. A team of Ready heroes that won at least as often as it lost comes
  first, best record before the others; the other suggestions still differ from it by two heroes. A team that only lost keeps its place and says so.
  All teams used here before stand in a list with their numbers.
- "You won 3 of 4" from three battles on. Below that only "1 won, 0 lost", with the remark that so few say little. Never a percentage of our own.
- What the Attack Guide says stands by itself, with "by the Attack Guide, entered on ...". It does not change the order of the suggestions.
- The results reach the advice only through `coach/arena.py`; a test looks through the other modules. No draft, no World Arena figure and no Arena
  result ever count for each other.
- The week is the one of the calendar, from Monday. When the Arena's own week turns is not known for sure.
- The places of the defenders are no part of a result. Where they stood is remembered beside it, in one setting of the profile (`db/arena_places.py`), only if the
  player has placed them by hand; the same four typed again stand there again, and the page says so.
- A battle against a hero entered by name is not found again once the hero data has that hero, because the ID is then another one.

**A Defense Team of one's own** (asked for by the owner on 2026-12-25, `Arena.defend`): up to three fours of the Ready heroes, on "My Defense Team",
kept only when taken. Nobody plays a defence, so what counts is what happens by itself: the strongest reaction to being hit (2 or 1), passives that attackers set
off (2 if at least a third of all heroes do that, 1 from a tenth, else nothing), revival (2), Immortality and healing (1 each), at most 5 for one
hero, and revival and Immortality by an active skill count half; needs, links, playstyle and "alone" as above; −2 for each hero beyond two whom attackers of the same element have the better of. Our own judgement, never held against
results. What the computer does with a hero's skills is not known and not said.

## Fought by the computer on both sides (owner, 2026-12-25; research of the same day)

Nobody plays the normal Arena by hand: the team is chosen, then Auto. **No page says how the computer was measured, and the publisher has published nothing about
whom it attacks.** Several texts agree on the following; whether the attacker's Auto does the same as the defence is assumed by them and not shown.

| What | Sure | What it means for the advice |
|---|---|---|
| Target: first a hero it has the better element against, then a neutral one; of these the one with the smaller share of Health, else by chance | Medium: several guides ([one of 2026-09-15](https://e7baron.com/guides/new-player-progression-guide)); one wiki names no element | **A sturdy hero with the weaker element draws the hits** of their damage dealer; an own damage dealer with the weaker element dies first |
| The place in the formation does not steer the target. It counts through skills that name the front or the back row, and through which places an imprint reaches | Medium | Places are kept and used only where a skill names one |
| Skills are used in the order 3, 2, 1 as they are ready; some heroes have rules of their own | Medium | A third skill that is only good at the right moment is worth less; passives and skills that are always good are worth more |
| Skills can be switched off for Auto for each hero; nothing was found that sets the target or anything in the defence | Medium | May be said as a hint |
| **Auto uses no Soulburn** | **High: confirmed by the owner in the game (2026-12-25)** | What a Soulburn adds counts for nothing in the Arena, nor does gaining or draining Souls. A hero who lives from it is worth less there |
| Auto calls no Guardian | Low: only seen in summaries of searches | Not used |
| Invincible heroes are mostly not chosen; some third skills aim at the highest Combat Readiness | Low | Not used |

Not found: which teams win on Auto now, with a number; whether Auto wastes a strip, a cleanse or a revival; the game's names for the two places in the middle (the app says Top and Bottom, as the game's Team Formation of World Arena).

**Tried on 2026-12-25** with the owner's 60 geared heroes against ten defences. What looked wrong, and the rule that was changed: teams of four heroes who all answered the
same danger (each answer had counted again for each of them); a healer in half of all teams because each attack on all counted for it (now at most 2); a hero
who answers a danger was never tried if 22 others had better elements. **Still doubtful:** base stats call some heroes sturdy who are usually geared for damage, for example
Charlotte and Lionheart Cermia, so their "bait" is only as good as their gear.

**To see in the game (owner):** the league and server, and a picture of the Strategy Guide; what the attack screen shows of the defence;
the help text (turn limit, bonuses, flags, reset).

# How fresh the statistics are (G12)

| Source | Changes | Behind | Time of day |
|---|---|---|---|
| Smilegate, by league | Not known yet how often; being watched | Hours: stamped 2026-12-25 10:21:41, time zone not stated; the same stamp in four looks between 03:12 and 13:47 UTC that day, so not renewed within ten hours | Yes, `regDate`; the app has thrown the time away |
| e7meta, counted matches | Daily, by its own words | One to two days | No |
| Steam news, patches | With each notice | Within a day | Yes |

They count different players, so they are never merged, and the newer one does not replace the other. **To build:** keep and show the
time; "matches until ..." and "looked at ..." apart; ask the official page again during the day only if its time really moves.
Both are totals of a season: new figures are not the same as the meta of today.
