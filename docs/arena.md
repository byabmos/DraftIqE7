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

**Built (2026-12-25, `coach/arena.py`):** each geared hero is judged by itself, then the best 22, and the two best for each need, are
combined to fours. Counted: 3 for each answer to a danger, and 3 once more for each danger the team answers; 1 for each enemy
with the weaker element and −1 for each with the stronger, only for heroes who deal damage; what skills set off, for and against; −4 for each of
damage, front line and help that nobody brings; 1 for the playstyle. **These numbers are our own judgement and were never held against
results**, since there are none. What a defence forbids itself by a rule for all heroes is no danger.

**To see in the game (owner):** the league and server, and a picture of the Strategy Guide; what the attack screen shows of the defence;
the help text (turn limit, bonuses, flags, reset).

# How fresh the statistics are (G12)

| Source | Changes | Behind | Time of day |
|---|---|---|---|
| Smilegate, by league | Not known yet how often; being watched | Hours: stamped 2026-12-25 10:21:41, time zone not stated | Yes, `regDate`; the app has thrown the time away |
| e7meta, counted matches | Daily, by its own words | One to two days | No |
| Steam news, patches | With each notice | Within a day | Yes |

They count different players, so they are never merged, and the newer one does not replace the other. **To build:** keep and show the
time; "matches until ..." and "looked at ..." apart; ask the official page again during the day only if its time really moves.
Both are totals of a season: new figures are not the same as the meta of today.
