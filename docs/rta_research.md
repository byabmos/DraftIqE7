# RTA match data and benchmark (checked 2026-12-23)

Public pages only. No data API was called.

## Can match records be used?
**For private use, yes.** Two routes work today. Neither is connected to the app: that
is M12, after the rules (M7) and draft screen (M8).

| Route | Tested on 2026-12-23 |
|---|---|
| Smilegate's [Hero Analysis](https://epic7.onstove.com/en/gg/herorecord) | Public page, no login, "updated daily". Pick, win and ban rates **by season and league**, rates by pick order, heroes strong with and against, common sets, stat spread. No number of matches is given, so confidence cannot be judged |
| [e7meta](https://github.com/Joordy18/e7meta) statistics | Read and checked by our own adapter: season Spring 2027, 12 to 22 December, **165,540 battles**, 348 heroes, of which 145 have 100 or more matches. Counts for picks, wins, bans, pre-bans and first picks; also pairs, matchups, sets and artifacts. Top players only |

- The official page also shows single players' last 100 battles by nickname. Collecting
  other people's histories is left out on privacy grounds; reading **your own** is a
  candidate for M8 or M12.
- The service behind the page is undocumented and may change. Smilegate's terms limit
  automated collection, so the app makes 13 requests a day at most, about 1.5 MB together (3 files of
  e7meta, 10 lists of Smilegate, 3 seconds apart), never bulk collection.
- Draft order seen in e7meta: two pre-bans each, picks 1-2-2-2-2-1, then one ban. This
  agrees with the official rules in the [register](draft_rules.md). It does not mention pick
  protection.

### Coverage by question

| Question | Official page | e7meta |
|---|---|---|
| By league and season | Yes | Current season, top players |
| First pick, pre-ban, ban after picks | Ban and pick by order | Yes |
| Synergies and matchups with sample size | Names only | Yes |
| Sets and artifacts | Yes | Yes |
| Before and after a patch | Past seasons | Weekly files and daily dates |
| Full draft sequences | Single matches | Not published |

## Other sources

| Source | What it offers | Origin and freshness | Position |
|---|---|---|---|
| Official STOVE match history (`epic7.gg.onstove.com`) | Match history and hero analysis, according to the fan sites | Unknown | See above |
| [slendy.gg](https://www.slendy.gg/terms) | Top-500 and Foundry player drafts, player analysis, pre-ban explorer, rank cut-offs | STOVE; "about once a day" | "no automated scraping of the site or its API beyond normal use". Pending |
| [Epic7RTAStats](https://www.epic7rtastats.com/about) | Pre-ban rate, first/second pick, artifacts, sets, pairings, counters, drafts | STOVE; no schedule given | No API or data licence offered. Pending |
| [E7 RTA Bot](https://e7rtabot.com/terms) | See below | Champion+ matches; retrained by hand | Bans scripts, bulk collection, training on its output and republishing. **Refused** |

## Benchmark: E7 RTA Bot
Only its public description was used, for the list of features. Its models, code, predictions and
data are off limits: its terms forbid it. State of DRAFTIQᴱ⁷: 2026-12-24.

| It has | DRAFTIQᴱ⁷ |
|---|---|
| Live pick and ban suggestions with a score | Built (M10, M11), being improved: with evidence, sample size and age behind each reason, and only heroes the player owns and has ready |
| Predicted outcome, counters, synergies | Counters and synergies built (M9), counted once the owner has approved them. **No predicted outcome**: no honest basis for one yet |
| Win, pick and pre-ban rates per hero | Built (M12): top players with matches, all nine leagues without |
| Personal season profile | Own drafts with results are kept (M8). Figures from them, and the linked match history: after v1.0 (M12A) |
| Draft history graded | A review at the end of each draft (M10). No grade as a number |
| Website that needs a connection | Works offline |

Read again on 2026-12-24 at the owner's wish: home page, FAQ, about and terms, by hand-picked address.
Its robots.txt allows that; its terms forbid scripts on its API and any collecting of its
predictions. Only the list of features was noted.

| It also has | DRAFTIQᴱ⁷ |
|---|---|
| Thumbs up or down for the advice; likely ban of the opponent; trending heroes; artifacts and sets | Built |
| Quick analysis: both teams entered at once, without the steps | Coming in v1.1 (Q1) |
| "Build next": which owned hero to gear next, and why | Coming in v1.1 without gear data (Q2); in full with M16 |
| Who is likely to act first, per pick | Coming in v1.1 with what is known: base speed, the player's own speeds, readiness effects. More with imported gear: M16 |
| Where to place each hero after the bans | Idea Q3: needs evidence about positions first |
| Warfare rule chosen before a draft; "Lunatic" format where heroes used earlier in a set stay banned | Not known to our rules. Community evidence that both exist; to be checked in the game (R1) |
| Whether the hero on the current banner helps the roster | Coming in v1.1 for any hero the player asks about (Q4) |
| Favourite heroes; preview of the next turn for a suggestion | Coming in v1.1 (Q5, Q6) |
| Heroes filled in from recent battles | M12A, with the linked match history |
| Gear optimiser | M16 |
| Win chance as a percentage | Not planned without an honest basis |
| Several languages | Not asked for |

Three more things noted on 2026-12-24 from its public pages
([FAQ](https://e7rtabot.com/faq), [supporter page](https://e7rtabot.com/supporter)):

- It asks for the rank of both players before a draft. DRAFTIQᴱ⁷ asks only for the player's own
  league. The opponent's would matter only with figures that depend on both, and none are published.
- Free use limits the number of live drafts a day; paying lifts the limit.
- Its FAQ and its supporter page disagree about what is free: the FAQ gives the longer suggestion
  list, the likely build of the opponent and real speeds to payers, the supporter page lists them as
  free. Do not rely on either for a comparison.

Where DRAFTIQᴱ⁷ can stand apart: owned and geared heroes first, reasons with
evidence, private local history, and saying so when it does not know.
