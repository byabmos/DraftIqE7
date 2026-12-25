# RTA statistics (M12)

What others play, from two approved sources that are never mixed. Everything is collected on
this PC and stays on it; nothing of it is in the repository or the program.

## The two sources

| | e7meta | Smilegate, [Hero Analysis](https://epic7.onstove.com/en/gg/herorecord) |
|---|---|---|
| Whose matches | About 1,100 players: the leaders of the leaderboards and the opponents they meet most often. The app calls this group "top players" | One league at a time, all nine |
| Number of matches | Counted | **Not published**, so no range is shown and no confidence claimed |
| Picks, bans after a pick, win rate | Yes | Yes, as shares |
| Pre-bans, first pick of the match | Yes | Not collected |
| Pairings and matchups | Yes, from 30 matches on | Three heroes named on each side, without any figure |
| Sets and artifacts | The five most common per hero | Sets: up to five per hero, see [Usual builds](#usual-builds-and-speed). No artifacts |
| Speed and the other stats | No | Counted in ten ranges per hero and league, see there |
| How heroes do for the side that picks second | Not collected | Not collected |
| Files read | `stats.json`, `table.json`, `builds.json` | The list of seasons, and one list per league |

- One update makes 13 requests, together about 1.5 MB: 3 to e7meta and 10 to Smilegate, with
  3 seconds between those. Once a day; further short looks only while Smilegate's time moves
  (see data_sources.md). No login, no player's records, and the requests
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
- Leagues have **no list by win or ban rate**: without a number of matches, a hero with a handful
  of lucky ones would come first. A hero's own rates are shown, with that warning.
  `HeroStats.evidence` is true only for a known and sufficient number; advice requires it.
- **Average win rate** (`StatsBook.average`): each hero counts as often as it played, for leagues
  by pick share less bans. It is 50% for the counted matches, but 27% in Bronze and 67% in Legend
  (2026-12-24), so win rates are drawn around the group's own average, never around 50%.
- The gap of a pairing is e7meta's: how far the win rate lies from what both heroes' own rates let
  expect. `clear` says whether chance alone can explain it.
- A pick rate is popularity. No figure here is called strength, counter or synergy.

## Rank

Four values, never mixed (`RankChoice`): **found** in the account (M12A, nothing sets it yet),
**chosen** by hand, **target**, and **comparison**, whose statistics to use. `bracket` is the
comparison league, or else the current one. `None` means the player has not chosen.
A league without figures has none: neither top players nor a neighbouring league fill in.

## Usual builds and Speed

`ingest/builds.py` asks, `stats/builds.py` keeps and explains, `coach/builds.py` says it in words. The
address is the one behind the page of a single hero under Hero Analysis, `getHeroAnalysis`. It answers for
one hero, season and league. An earlier version of this page said that Smilegate shows no sets; that
was wrong.

**What the ranges mean.** Read on 2026-12-25 from the script of that page (`CellAbility`): each stat is a
list of ten counts, drawn between eleven borders. For Speed they are 110, 126, 142, and so on in steps of 16 up to
270. The page calls the figures "Max Level, Max ★ Grade, Fully Equipped Hero Data".

- *The first range also holds what is below it, the last one what is above it.* All ten together give the same number for
  Attack, Defense, Health, Speed and both critical stats, also for heroes far outside. So of a
  very fast hero only "254 or more" is known. Effectiveness and Effect Resistance leave out who has none.
- *The large first count is the hero without gear.* These entries all stand in one range of each stat, the
  one its own Attack, Defense, Health and Speed fall into: for a hero of high base Speed that is the second or
  third range of Speed, and it is the same number in all stats. The page does not say why
  battles were counted without gear. **It is taken out.**
- *Proof:* the shares of the sets are whole numbers of heroes only if one divides by the rest without
  these entries. That held for every set in 17 heroes looked at. For the six counted less than 3,000 times it
  cannot be chance, and dividing by all entries fails there.
- Two of the four stats have to agree on that number within 10%, else nothing is said about Speed.

**Sets.** Shares of the heroes counted with their gear. A win rate of 0 is no win rate but means a set hardly
anybody has, and the source lists these first, so that the common ones may be missing from its five.
Then, if the rest covers less than half, the sets of the top players are shown and named as theirs.

**Sample.** At least 100. A player counts again in every battle, so a league with few battles shows a few
players only. The number says how often the hero was counted, not by how many people.

**Collecting.** 30 heroes a day on one PC, 3 seconds apart, and one request for the season: 31 requests, about 100 KB. Only the
player's own league. First the 100 most picked who were never asked for, then those again after 7 days, then all
others, again after 28. After 35 days figures no longer count.
The first few battles of a new season do not replace what the last one gave until then. A server that refuses ends the
day; so do three broken answers in a row. Cancelling keeps what was read.

**Checks.** Hero, league and season asked for; ten whole numbers for each stat with equal totals; shares that
are shares; no future day; not older and not half of what was counted before; and the bare hero stands where its base
Speed belongs. The last would show that the borders were moved, which the answer itself does not tell.
What fails is not used, and the earlier figures of that hero stay.

**Files.** `statistics/builds-<league>.json`, with the state before it as `builds-<league>.before.json`. A damaged
one is set aside and gives way to that.

```python
usual = Builds(book, league, name)             # coach/builds.py
usual.usual(hero).text                         # sets with shares, and the middle half of Speed
usual.faster(280, enemy)                       # Faster(least, most, sample, day, ...) or None
usual.likely(hero, team, slot)                 # one build, or "both are common"
```

`faster` has two figures because above 254 nobody can tell: at least and at most.

## Storage

`statistics/<group>-<season>-<day>.json` in the user data folder; the user's database is not
involved. A file is checked before writing and on every reading, written beside and moved into
place. A damaged file is set aside as `.damaged` and passed over for the one before it. The screen names
it until the next update, which removes it.
An update is refused whole if its numbers contradict each other, more than 10% of its heroes are
unknown, it is dated in the future, or it suddenly has half the heroes or fewer matches. It is
also refused if the source seems to **count differently**: e7meta's picks, teams and wins must
add up to 10, 8 and 4 per match (5% off at most) and its pairings must agree with the heroes' own
win rates; a league's picks must add up to 200 to 1,000%, its bans to 8 to 40% of them.
History: every day for two weeks, then one day a week. Only the two newest and the
first of each month keep pairings and equipment; the latter for a test of advice on later matches.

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

## Not delivered

| Wanted for M12 | Why not |
|---|---|
| Draft sequences | Neither source publishes whole drafts in the files read. e7meta says that it keeps them privately. The official page shows single players' matches, which are not collected |
| Player tendencies | They need the matches of named players. Collecting other people's histories is left out on privacy grounds; the player's own belong to M12A |
| Pre-bans, pick order, sets per league | Pre-bans are not in the lists read. Sets and Speed are collected since 2026-12-25, for the player's own league and 30 heroes a day. The pick order is in the same answers and not used yet |

## Screen and charts

**Meta** (`ui/meta_page.py`, 0.12) is the first thing seen. `ui/meta_facts.py` works out what it says, without a screen and in one
background thread; `ui/meta_parts.py` draws it. Three rules of its own:

- A counted matchup is an answer only if the advice would call it clear (`Observations.clear`: 100 matches, a gap half as large
  again as the 95% range) **and** the cautious end of its range is better than the average. Losing less than usual beats nobody.
  They are ordered by the part of the gap that chance does not explain. They come from the group that counts matches, today the
  top players, and the page names it.
- "Banned most" is the pre-ban rate where it is counted. For a league it is the published ban rate after a pick, among heroes
  picked at 5% or more (`OFTEN`): below that it may rest on a few matches. The figure shown is the published one.
- "On the rise" compares with a state at least a week older: half a point or more, and nothing that chance explains where that
  can be told.

Shares are drawn as they are: the line is all matches, so 25% fill a quarter. Only win rates and changes have a scale of their own.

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
