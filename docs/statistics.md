# RTA statistics (M12)

What others play, from two approved sources that are never mixed. Everything is collected on
this PC and stays on it; nothing of it is in the repository or the program.

## The two sources

| | e7meta | Smilegate, [Hero Analysis](https://epic7.onstove.com/en/gg/herorecord) |
|---|---|---|
| Whose matches | About 1,100 top players of all servers, and their opponents | One league at a time, all nine |
| Number of matches | Counted | **Not published**, so no range is shown and no confidence claimed |
| Picks, bans after a pick, win rate | Yes | Yes, as shares |
| Pre-bans, first pick of the match | Yes | No |
| Pairings and matchups | Yes, from 30 matches on | Three heroes named on each side, without any figure |
| Sets and artifacts | The five most common per hero | Not collected |
| How heroes do for the side that picks second | No | No |
| Files read | `stats.json`, `table.json`, `builds.json` | The list of seasons, and one list per league |

- One update makes 13 requests, together about 1.5 MB: 3 to e7meta and 10 to Smilegate, with
  3 seconds between those. At most once a day. No login, no player's records, and the requests
  name themselves. A server that refuses or fails is not asked for the remaining leagues.
- The address of Smilegate's page is undocumented and can change. Then the last figures stay
  and are labelled with their age.
- e7meta's opponents of top players are in its counts too. It says nothing about lower leagues.

## What a figure means

| Figure | Counted (e7meta) | Published (Smilegate) |
|---|---|---|
| Picked | Matches in which either side picked the hero | As published. The page does not say what 100% is, so it is **not comparable** with e7meta's |
| Win rate | Of the matches the hero played, not banned | As published |
| Banned after a pick | Of its picks | As published; read as a share of its picks, which the page does not define |
| Pre-banned | Matches in which at least one side pre-banned it | – |
| First pick | Matches in which it was the very first pick | – |

- **Range**: Wilson's 95% interval. It covers chance alone, not who plays the hero.
- Below 100 matches there is no win or ban rate, only the words "too few". Pairings start at 30,
  the source's own limit, always with their sample and range.
- Without a number of matches, heroes picked in under 1% lead no list of win or ban rates: in
  Bronze many heroes "win" 100%, surely from a handful of matches.
- The gap of a pairing is e7meta's: how far the win rate lies from what both heroes' own rates let
  expect. `clear` says whether chance alone can explain it.
- A pick rate is popularity. No figure here is called strength, counter or synergy.

## Rank

Four values, never mixed (`RankChoice`): **found** in the account (M12A, nothing sets it yet),
**chosen** by hand, **target**, and **comparison**, whose statistics to use. `bracket` is the
comparison league, or else the current one. `None` means the player has not chosen.
A league without figures has none: neither top players nor a neighbouring league fill in.

## Storage

`statistics/<group>-<season>-<day>.json` in the user data folder; the user's database is not
involved. A file is checked before writing and on every reading, written beside and moved into
place. A damaged file is passed over for the one before it, and the screen names it.
An update is refused whole if its numbers contradict each other, more than 10% of its heroes are
unknown, it is dated in the future, or it suddenly has half the heroes or fewer matches.
History: every day for two weeks, then one day a week. Only the two newest keep pairings and
equipment.

**Trends** compare snapshots of the same source, group and season with the same first day. Each
point counts from the start of the season to its day. More than 8 days of silence, or a day
without a figure, is a gap in the line.

**Age**: up to date for 3 days, then overdue, out of date after 14. Figures of an earlier season
are named so.

## For other parts of the app

```python
book = StatsBook(StatsStore(data_dir))
scope = Scope(rank.bracket)                  # or Scope(TOP), Scope("gold", "pvp_rta_ss22")
book.hero(hero_id, scope)                    # HeroStats: pick, win, ban, preban, first, ...
book.pair(a, b, scope)                       # PairStats: win of the team with both, gap, clear
book.matchup(hero, enemy, scope)             # the win rate is the first hero's
book.top_prebans(scope)                      # Share(hero, figure), highest first
book.ranking(Measure.WIN, scope)
book.heroes_covering(0.9, scope)             # fewest heroes that make up 90% of all picks
book.trend(hero_id, Measure.WIN, scope); book.changes(Measure.PICK, scope)
book.origin(scope); book.freshness(scope)    # .usable: may advice treat it as the present?
```

Every `Figure` has `value`, `sample`, `interval`, `date`, `source`, `players`. `None` always means
unknown. `rank.bracket` may be `None`: then there is no scope, and advice says that no league is
chosen. A whole draft's lookups take a few milliseconds; the first one reads the file (about 30).

**Updating**, in `ingest/rta.py`, the only part that uses the internet: `StatsUpdate(store, hero_ids, pause=...).check(fetch, today)` asks the sources and
writes nothing; `install(outcome)` stores what is new; `book.reload()`, on the screen's thread,
brings it into use. `fetch` must be made with `download=rta.download`.

## Screen and charts

`ui/stats_page.py` is the screen, `ui/charts.py` its parts: `Ranking`, `TimeLine` and `KeyFigures`,
framed by `ChartPanel`. They know nothing of heroes, so M12A can use them for the player's own
matches. Each panel shows the exact value under the mouse or the arrow keys, and always whose
matches, how many and until when.

| Window | Layout |
|---|---|
| Small | List and overview, or the chosen hero, side by side; filters behind a button |
| Standard | The same with panels in two columns; filters open when there is height for them |
| Wide, very wide | List, overview and hero as three areas; at most 3,600 wide, in the middle; larger text on very large displays |
| Portrait | List above, overview or hero below; filters behind a button |
