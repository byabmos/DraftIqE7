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
Only its public description was used. Its models, code, predictions and data are
off limits.

| It has | DRAFTIQᴱ⁷ |
|---|---|
| Live pick and ban suggestions with a score | Planned (M10, M11), with the evidence, sample size and age behind each reason |
| Predicted outcome, counters, synergies | Planned (M10, M12); shows "not enough matches" when it is so |
| Win, pick and pre-ban rates per hero | Needs a licensed source (M12) |
| Personal season profile | Own recorded matches, stored on the PC (M8) |
| Draft history graded | Planned review of suggestions (M10) |
| Website that needs a connection | Works offline |

Where DRAFTIQᴱ⁷ can stand apart: owned and geared heroes first, reasons with
evidence, private local history, and saying so when it does not know.
