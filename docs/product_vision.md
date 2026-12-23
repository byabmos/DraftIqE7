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
- Pre-bans: two each from Champion up and one below, says a
  [fan simulator](https://www.hideoutgacha.com/games/epic-seven/rta-live); another page
  says two for all. It also says each side's third pick cannot be banned and gives the
  order 1-2-2-2-2-1. **Unverified; leads for R1 and R5.**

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
