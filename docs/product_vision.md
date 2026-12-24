# Product vision

Agreed by the owner on 2026-12-23. **None of this is implemented unless the
[roadmap](../ROADMAP.md) says so.** This page keeps every requirement, what was found
out about it, and the milestone that delivers it. Existing milestones keep their
numbers; M12A, M15, M16 and M17 are new.

| Part | Milestone | Needs first |
|---|---|---|
| A. Account and RTA match history | M12A | M5; own drafts in M8 help |
| B. Rank-aware intelligence | R5, then M10, M11, M12, M12A | League rules (R5), statistics |
| C. Fribbels and Aria importing | M15: Fribbels in v1.0, Aria once tested and agreed | M5, and a real export of each |
| D. Whole-roster gear optimiser | M16, in v1.1 | M15 |
| E. Authentic game assets | M5 (heroes, done), M13 (the rest) | Source register |
| F. Guild War intelligence | M14 | R4, M10; better with M15 |
| G. One connected system | M10, M14, M16, proven in M17 | All of the above |
| H. Performance analytics | M12 (charts), M12A (the player's own) | Recorded matches; parts A and B |
| I. Every screen shape | Each new screen from now on; M10 (draft), M13 (all) | The visual system of M8 |
| J. Display and experience settings | M13; filters with the screen they belong to | Parts H and I; the visual system of M8 |

**Decided on 2026-12-23:** the Fribbels part of M15 belongs to v1.0 if it passes tests with
real files, M16 to v1.1. What is in which release: the [release plan](release_plan.md).

## A. Account and match history (M12A)

**Must support**
- official STOVE Match History addresses
- server and in-game nickname, where supported
- checking that the chosen profile is the right player's
- unlinking or changing the account
- account preferences stored privately on the PC
- refreshing and caching what is available

**Must retrieve and analyse**
- current league and rank; Victory Points where available
- season wins, losses and win rate
- first-pick and second-pick performance
- hero pick frequency and results per hero
- pre-ban and post-ban patterns
- recent matches and draft history
- common picks, synergies and matchup weaknesses
- change over time

Freshness and sample size are always shown; delays and missing history are explained.

**Found out (2026-12-23)**

| Question | Finding | Trust |
|---|---|---|
| Is there an official source? | [Match History](https://epic7.onstove.com/en/gg) is public and needs no login. The service behind it is undocumented | Seen |
| How is a player identified? | By a player number and a server (Global, Korea, Asia, Japan, Europe). Nicknames are looked up in public lists of 4 to 23 MB per server | From EpicSevenBuilds' code |
| What does a match contain? | Result, date, season, league of both sides, both teams, first pick, pre-bans, bans, artifacts, sets, damage, healing, turns, points and their change | From EpicSevenBuilds' code |
| How far back? | **Only the last 100 matches.** Older ones are lost unless saved in time | Two projects agree |
| How fresh? | E7 RTA Bot says new games appear "after a day or two" | Community |
| Can ownership be proven? | **No official way was found.** Anyone can open any profile. The app can show nickname, server, league and last matches and ask the player to confirm | Finding |
| What does CeciliaBot do? | No account linking was found in its public files | Finding |

**Seen with the owner's own link (2026-12-24)**
- The address is `https://epic7.onstove.com/en/gg/battlerecord/<server>/<player number>`. The page asks
  `getUserInfo` and `getBattleList` of the same official service as the hero analysis (POST, no login), and
  one answer holds the last 100 matches.
- Each match has: day, season, league of both sides, result, turns, both pre-bans, both teams **in pick
  order**, who picked first, the final bans, and per hero artifact, sets, position and results.
- A few matches come without teams (4 of 100 here).
- 100 matches at once make learning from own results useful from the first day. The match history therefore
  moves ahead of the planner, to v1.1.

**Design consequences**
- Ask for the player's own address, confirm on screen, store the number and server
  only on this PC, per app profile. Linking can always be changed or removed, with a
  choice to delete the saved matches. (E7 RTA Bot's link cannot be changed.)
- Save own matches permanently, so history grows beyond 100.
- Fetch on request and at most a few times a day. No other player's history is
  collected; opponents' nicknames are not kept.
- To confirm first: the exact address format, with the owner's own link, and how the
  service's terms treat this personal use.

## B. Rank-aware RTA intelligence

**Must distinguish**
- current rank found automatically
- current rank chosen by hand when it cannot be found
- target rank the player wants to reach
- rank bracket used for comparison

The player's real results are compared with that level's statistics. Advice considers
both present ability and the level being prepared for. **There is never one universal
RTA dataset for every rank.**

**Found out**
- Nine leagues: Legend, Emperor, Warlord, Champion, Challenger, Master, Gold, Silver,
  Bronze ([official notice, copy](https://e7baron.com/news/14606225)).
- The official Hero Analysis page gives rates per league and season. In
  EpicSevenBuilds' code it covers Gold and above, so Bronze and Silver may have none.
- e7meta covers top players only and must not stand in for lower leagues.
- Points needed per league: not found. A copy of the help text says 2% of points are
  lost after 7 days without a match in Gold, 3 days from Master up.
- Pre-bans: two each in every league since the Fall 2025 season, says an official notice. This
  and the other draft rules, with their evidence: [draft rules](draft_rules.md). Confirmed by the
  owner for every league.

## C. Fribbels and Aria importing (M15)

**Must understand**
- owned heroes
- equipped and unequipped gear
- equipment sets
- main stats and substats
- artifacts and other equipment information
- existing builds
- locks and other restrictions, where present

**Found out**

| | Fribbels `autosave.json` | Aria Importer |
|---|---|---|
| Where | `Documents\FribbelsOptimizerSaves\autosave.json` | A Windows program; E7 RTA Bot's gear tool accepts its file |
| Structure | Seen in the project's own test file: two lists, `heroes` and `items` | **Not found.** Nothing public describes its fields |
| Items | slot, rarity, set, enhancement, level, main stat, substats, `locked`, and which hero wears it | Said to add artifact level, Self Imprint and Exclusive Equipment |
| Heroes | name, element, class, rarity, final stats, worn equipment | Unknown |
| Not in that test file | artifacts, exclusive equipment, newer sets | Unknown |

- The two formats must **not** be assumed to be the same. Each gets its own adapter
  with checks, like the hero sources.
- The test file is old. **Needed: a current `autosave.json` and an Aria export from the
  owner's own account**, kept out of the repository.
- Heroes are matched by name in Fribbels files. All 394 names were compared on
  2026-12-23; one differs, by an apostrophe.
- DRAFTIQᴱ⁷ only reads files. It never captures game traffic itself: that is how
  Fribbels' importer works, and whether the publisher accepts it is unknown.
- An import is previewed first and never overwrites readiness choices unasked.

## D. Whole-roster gear optimiser (M16)

It must not optimise heroes one by one and give the same item to several. It must
- evaluate several RTA heroes together
- understand the chosen playstyle
- support priorities and stat targets per hero
- support an order of importance between heroes
- respect current builds and equipment restrictions
- compare different distributions of the gear
- show which heroes gain or lose
- produce a practical list of swaps
- explain why it recommends a distribution
- keep RTA and Guild War priorities separate

**It never changes anything in the game.** The aim is the best use of the real
account, not impossible builds.

**Gear and draft belong together** (owner, 2026-12-24). The gear, artifacts and exclusive equipment say how
strong each hero really is on this account and how it plays. They are therefore used in three steps, each
useful by itself:

| Step | What it gives | Release |
|---|---|---|
| 1. Strength from gear | For each imported hero: does the build do its job? Speed, sets, artifact and exclusive equipment against what the role needs and against the sets and artifacts top players use, with sample and date. The draft may then prefer the hero who is really built for the task | v1.1, needs one real Fribbels file first |
| 2. The optimiser | The best use of all pieces for the heroes, the team and the playstyle the player wants, as a list of swaps | v1.3 |
| 3. Advice that knows the build | Turn order and combinations judged with the real speeds of the player's own team. The opponent's gear stays unknown, and is said to be | v1.3 and M17 |

**Feasibility.** Each item may be used once and each hero has six slots. Trying every
combination is impossible with hundreds of items. A workable way is to find good
candidate builds per hero, then choose a set of builds that shares no item, by
priority, and improve it by swaps. It gives good answers, not provably the best, and
must say so. Stat formulas need checking against the game. It must stay responsive on
a slow PC, be cancellable, and never plan with a locked item against the player's wish.

## E. Authentic game assets

Wanted: hero portraits and icons, element and class symbols, skill icons, artifact
artwork, equipment and set icons, buff and debuff icons, rank and league emblems and
other useful symbols.

| Asset | Source found | State |
|---|---|---|
| Hero portraits and icons | Smilegate's guide server | **In use**, all 394 |
| Skill icons, artifact icons, set icons | Same server; one or two of each opened on 2026-12-23 | Reachable, coverage not checked |
| Element and class symbols | Shown on official pages; files in CeciliaBot's image repository (no licence) | Official files to be located |
| Buffs and debuffs | E7 Sidekick (MIT for its author's work), CeciliaBot | Coverage not checked |
| League emblems | Not found as separate files | Open |

- Official sources come first. Another app using an image is no permission.
- Same rules as portraits: matched by ID, source and version recorded, cached, checked,
  collected onto each PC, never in the repository or the app.
- **DRAFTIQᴱ⁷'s logo, wordmark and identity stay original.** They are never replaced
  by an Epic Seven logo or another game's branding.

## F. Guild War intelligence (M14)

A separate capability that must
- record or select enemy defence teams seen
- analyse enemy combinations
- recommend attack teams from the player's owned and geared heroes
- consider equipment readiness and playstyle
- explain why a team suits
- avoid teams the current rules do not allow
- track available heroes and restrictions across attacks
- learn from past successful and failed attacks

Official rules are verified first (R4). Research: [guild_war.md](guild_war.md).

## G. One connected intelligence system (M17)

These must work together:
1. hero information
2. the account's real roster
3. imported equipment
4. personal RTA match history
5. current and target rank
6. chosen playstyle
7. RTA meta information
8. counter and synergy knowledge
9. Guild War defence and attack information

So an excellent counter is not recommended if the player does not own it, cannot gear
it, or plays a style that another option fits better. **Owning a hero does not make it
ready to draft.** Every recommendation rests on the player's real account and the right
game mode.

**How it stays possible**
- Every part uses the same hero IDs, and one eligibility check runs before any scoring.
- Each part can be missing. Advice then says what it did not know.
- Layers stay separate in storage and join only when advice is made, so each reason can
  name its source, age and sample size.
- RTA and Guild War results never mix.

## H. Performance analytics (M12, M12A)
Added by the owner on 2026-12-23. **Not started; no part of M8.** It extends part A, which
says what is retrieved. This part says what is made of it and how it is shown.

**Purpose:** help the player draft better next time. A figure that supports no drafting
decision stays out.

| Wanted | From | Step |
|---|---|---|
| Matches, wins, losses, win rate, streaks | Own matches | M12A |
| Trend over time, activity, comparison of seasons and leagues | Own matches with date and league | M12A |
| First pick against second pick | Own matches | M12A |
| Per hero: how often picked, won with, banned by opponents | Own matches | M12A |
| With another hero, against a hero | Own matches, only with enough of them | M12A |
| Pick, ban and win rates of the season | Statistics of others, always shown apart from the player's own | M12 |
| The player against their league | Both, with the league named | M12A |
| Which compositions work, common weaknesses | Own matches and the reviewed roles of heroes | M12A, needs M9 |
| Coaching observations in words | Calculated from the figures above | M12A, needs M10 |

**Charts asked for**
- win rate over time as an interactive line
- wins against losses
- match activity
- seasons side by side
- performance per hero
- draft compositions, and how well heroes work together

Filters: dates, season, league, and match type once more than RTA is recorded. How they are
remembered: [part J](#j-display-and-experience-settings-m13-and-each-screen-with-filters).

**On the screen**
- first an overview: matches, wins, losses, win rate, streaks and the trend
- the charts named above, all answering to the same filters
- ranked lists of picks and bans, with hero faces, rates and numbers of matches
- per hero: pick, win and ban rate, and results with and against other heroes
- recent matches, each opening the whole draft
- coaching observations, each with the matches it rests on

**Rules**
- Every figure can be opened to show the matches behind it, or the calculation and its inputs.
- Each shows its number of matches. Below a set minimum it says "not enough matches yet"
  and gives no percentage.
- Nothing is estimated to fill a gap. An empty period is a gap in the line, not a zero.
- Results by hand and results from the match history are told apart, and never counted twice.
- Showing the player's own results needs no permission to learn. Learning from them does.
- A result shows what happened, not why. Observations are worded accordingly.

**What exists already.** M8 stores each ended draft with date, league, first pick, both teams,
all bans and, if entered, the result. That is enough for the first five rows without any
online service. The season is not stored; it follows from the date and a list of seasons.

**Open question.** The observations are planned as sentences built from rules and figures,
on the PC, so that each can be checked. Text written by a language model would need an
online service or a much larger program, and could state things no figure supports. That
would be the owner's decision; until then it stays with "Advanced AI coaching" among the ideas.

**Look.** The [visual system](design/visual_system.md) of M8: dark surfaces, gold for the
player, purple for the opponent or the league, hero artwork where it helps to recognise.
From the owner's ten reference pictures of 2026-12-23, as inspiration only:
- a row of a few key figures, then one main chart, then details
- filters above, always visible; exact values on hover and by keyboard
- pick and ban rates as short ranked lists with faces and bars
- recent matches as rows of faces with a clear result
- "you against your league" as paired bars

**The ten pictures.** They belong to other products and games, so they are described here and
not kept in the repository. None of their figures or layouts is copied.

| # | Shows | Worth keeping |
|---|---|---|
| 1 | Esports team dashboard | Key figures with a small trend each; details when a point is touched |
| 2 | Yearly review | Buttons for the period and for the figure shown; match cards tinted by result |
| 3 | Page of one hero | Artwork banner with key figures; win rate and pick rate side by side |
| 4 | Statistics of early picks | Filters above a sortable table; a row opens the drafts behind it, with both teams' faces |
| 5 | Progress analysis | Earlier, difference, now; several lines with the match shown on touch |
| 6 | Match companion | Share of wins as one bar; most played heroes; recent matches as rows |
| 7 | Training dashboard | Last 20 matches as a strip of wins and losses; advice beside the figures |
| 8 | Pick and ban analysis | Ranked bans; "if we pick this hero, we tend to ban these" |
| 9 | Tournament statistics | Highest and lowest rates with the number of games; most contested heroes |
| 10 | Personal dashboard | The player and their league as paired bars; mistakes in order of weight |

Not taken over: scores without a stated calculation (skill webs, ratings, "tilt"), praise in
superlatives, many colours at once, advertising for paid versions.

## I. Every screen shape (M10, M13, and every new screen)
Added by the owner on 2026-12-23. **Not started; no part of M8.**

**Must work well on**
- 16:9, 21:9 and 32:9 monitors, 4K, portrait monitors and small laptops
- other high-resolution displays, any window size, full screen, and resizing while in use
- Windows scaling of 100, 125, 150 and 200%

**Must**
- rearrange content instead of stretching or shrinking it, in landscape and portrait
- adapt columns, panels, navigation and hero cards
- keep pictures in proportion and sharp, and text readable
- never clip controls, overlap panels, put a control out of reach or leave large empty areas
- never become unreadably small: on large displays cards and text take a step up in size too
- give each main screen a layout made on purpose for every shape below
- let secondary panels be folded away where that helps
- keep the full keyboard use and the speed of drafting

**Today, measured on 2026-12-23 with the M8 version.** Nothing is clipped from 1024×640 to
5120×1440, and 150% scaling is sharp. But the layout does not rearrange itself:

| Window | What is wrong |
|---|---|
| 1080×1920 (portrait) | Both teams stay narrow columns beside the list, and their lower half is empty |
| 3440×1440 | 20 heroes in a row; the teams use a small part of the width |
| 5120×1440 | 35 heroes in a row; eyes travel far between the two teams |
| 3840×2160 at 100% | Everything small; the space goes to more heroes, not larger ones |

**Direction, to be designed with real pictures when it is built**

| Shape | Draft screen |
|---|---|
| Small | Icons instead of words, lower cards (exists) |
| Standard | Three columns (exists) |
| Wide | Larger team cards, suggestions and preview as own columns, the list limited in width |
| Very wide | The draft kept together in the middle; statistics or counters beside it |
| Portrait | The two teams side by side on top as rows of cards, the list below at full width |

| Screen | Wide and very wide | Portrait and small |
|---|---|---|
| Roster and hero details | List and details side by side, details with a second column | Details over the list or below it, less important columns folded away |
| Playstyle | Three cards in a row, a limited width | One card in a row |
| My drafts, match history | Rows with both teams and the chosen draft beside them | Each draft as a card with the teams one above the other |
| Counter library | List, hero and counters as three columns | One step at a time, with a way back |
| Statistics, analytics | Overview on top, charts in two or three columns | One column in order of importance; filters fold into one button |
| Settings, reports, questions | A limited, centred width | Full width, buttons always in view |

The shape is found from the window, not chosen by the player. Comfortable or Compact (part J)
is the player's choice and works in every shape.

No monitor pictures were among the ten references, so these directions are ours.

## J. Display and experience settings (M13, and each screen with filters)
Added by the owner on 2026-12-23. **Not started; no part of M8.**

| Setting | Choices | Starts as |
|---|---|---|
| Animations | **System**: follows Windows, so reduced motion there means reduced here. **On**: always. **Off**: never | System |
| Display density | **Comfortable**: as now. **Compact**: less space between and inside things, more heroes and rows in view | Comfortable |
| Filters | Kept per screen, see below | Nothing filtered |

**Animations**
- Without them every sign stays: colour, border, icon and text change at once. Hover, focus,
  the chosen hero, whose turn it is, bans, errors and confirmations are as clear as before.
- Loading is still shown.

**Density**
- Compact saves space, not legibility. Text keeps a least size, controls stay easy to hit, and
  artwork stays recognisable and in proportion.
- Changes at once, without a restart, and never during a step of a draft in a way that moves
  what the player is about to click.

**Filters**
- Each screen offers those that make sense there:

| Screen | Filters | With |
|---|---|---|
| Roster | Name, element, class, owned (exist); readiness, rarity | M13 |
| Hero list in the draft | Element, class; ready heroes stay first | M10 |
| Counter library | Element, class, owned, readiness, trust | M9 |
| Statistics | Season, league, first or second pick | M12 |
| My drafts, match history, analytics | Dates, season, league, match type, result, hero | M12A |

- Useful choices are remembered per profile and screen. Typed names are not.
- Active filters are always visible, with one step to clear them, so nobody wonders where a
  hero has gone.
- **In a live draft nothing starts filtered**: a forgotten filter must not hide a hero.

**All settings**
- Remembered between starts, on this PC only. Animations and density belong to the
  installation, filters to the profile.
- **Restore defaults** resets these settings and nothing else: never the roster, readiness,
  playstyles, drafts, notes or consent.
- A setting that cannot be read falls back to its default, and the app still starts.
- Everything works by keyboard, has a name for screen readers, and holds at 100, 125, 150 and
  200% scaling.

**What exists already.** M8 follows the Windows animation setting, and one place in the code
decides about all movement. The app remembers its window size and the last profile. There is no
settings screen, no density and no remembered filter.

**One settings screen.** The switch for automatic updates (M6) needs a place first, so the
screen may begin there. M13 completes it. There is never a second one.
