# Battle Rules: Mock Battle with friends (G17)

**"Battle Rules" is the game's own word for the mode of a Mock Battle room** (picture from the owner, 2026-12-25: the list of rooms shows Standard, Round
Mode, Lunatic Draft). Not to be confused with [how a fight works](battle_rules.md) or [Warfare Rules](warfare_rules.md). In the game a room is made under
World Arena, Mock Battle, Create Room. The app cannot see the room: the player sets the same in the app, and every draft of the series follows it.

| Battle Rules | How the draft goes | Source |
|---|---|---|
| **Standard** | As in ranked: two pre-bans each, 1-2-2-2-2-1, third pick protected, one ban each | [In-game help](https://www.gacha.gg/epic-seven/modes), a copy; the protected pick: "not available in Draft Arena or regular Arena" |
| **Round Mode** | One round, best of 3, 5 or 7. First round 0 to 2 pre-bans each, by the room's setting; **from then on one more each in every round**. All pre-bans stay for the later rounds. After the first round **the loser chooses who picks first** | [Notice of 2022-03](https://epic7x.com/3-02-update-specialty-change-adin-glenn-tywin-banner-and-new-chapter/); best of 7, "0-2" and "16 in the end": the help. It adds up: 4, and 2 in each of 6 more rounds, are 16 |
| **Lunatic Draft** | Rounds and first pre-bans set in the lobby; pre-bans add up; **all ten heroes picked in the round before are banned for both in the next one**, then free again. Only for players with more than 8 heroes of each class | [Notice of 2025-04-24](https://epic7db.com/news/424-thu-update-content); "reset each round", up to 38: the help. **Contradiction:** it also says that pre-bans work as in Round Mode, which is one more each in every round, so 16 and 10 are 26. 38 fits only if each player pre-bans two in every round (28, and 10): **inferred**, and the app's starting value |
| **No Duplicate Classes** | Five heroes of five different classes, then one ban each | The help. It names no pre-bans, and no order of picks |
| **Draft Mode** | Both choose one of three random heroes at the same time, with given gear, five times; then one ban each. Whether both can get the same hero, and when the other's picks are seen, no source says | [Notice of 2023-07-06](https://epic7x.com/july-6th-patch-ocean-breeze-luluca-and-lethe-coming-soon/); the help |

**Warfare Rules** can be switched on or off in the room ([notice of 2025-09-11](https://epic7db.com/news/911-thu-update-content)), whatever the league. If both pre-ban
the same hero it is shown twice in that round and counts once later ([notice of 2022-06](https://epic7x.com/6-9-patch-update-new-balance-changes-implementation/)).
The moderator can pause a match. Imprints from the Imprint Circuit do not count (April 2026).

**To see in the room settings (owner; a picture of Create Room):** the exact options and their limits today; how many pre-bans each round in Lunatic Draft;
whether the third pick is protected in every mode; whether modes can be combined. Until then these can be switched in the app and say "check in the room".

Since April 2026 the game has a **Ban Pick Assistant** of its own in World Arena ([event notice](https://epic7db.com/news/ban-pick-assistant-release-celebration-world-arena-play-event)).
What it shows is not known here. The owner may say what it does well, so that ours does more than repeat it.

## In the app
The page **Mock Battle** (`ui/mock_page.py`) asks for the Battle Rules and the options of the room, remembers them and saves them under a name. Each round is
drafted on the Draft page; afterwards the page comes back by itself with the score, who is gone in the next round, who picks first, and "Start Round 2". Options
can be put right in the middle of a match. Draft Mode stays on the page (`ui/draft_mode.py`): three heroes side by side, without the player's roster.

| Option | Offered for | At first | Check in the room |
|---|---|---|---|
| Rounds: Single Round, Best of 3, 5, 7 | Round Mode, Lunatic Draft | Best of 3 | |
| Pre-bans of each player (Round 1): 0, 1, 2 | Standard, No Duplicate Classes, Round Mode, Lunatic Draft | 2; No Duplicate Classes 0 | all but Round Mode |
| Pre-bans of each player, later rounds: 0, 1, 2 | Lunatic Draft. Round Mode always has 1 | 2 | yes |
| Ban Protection for the third slot | all | On; Draft Mode off | yes |
| Warfare Rules | all | Off | |

**Rules** (`draft/mock_battle.py`). `Round.rules(ranked)` is the ranked rule set with what the room changes, so there is one engine for all. None of these rules was
checked by the owner in the game, so a step against them is marked, not refused, and never suggested.

**Stored** in the record of each draft under `mock`: the match, the options, and of every round before who won, its pre-bans and picks. So each round stands by itself,
and score and barred heroes are read from the drafts, also after a restart, a correction or a deleted draft. The database and the format of a draft (1) stay as they
are. Older versions pass over `mock`; one that changes such a draft drops it, and the match goes on from the round before. The options, the saved sets and the open match
are the setting `mock_battle:<profile>`, which is part of a backup. The friend's name stays on this PC and out of problem reports.

**For other screens**

| Ask | Answer |
|---|---|
| `draft.mock` | The round, or None outside a Mock Battle; `.number`, `.score`, `.room.name`, `.room.friend` |
| `draft.barred()` | Heroes of earlier rounds who are gone, each with the reason in the game's words. Not those pre-banned in this round |
| `draft.legal`, `draft.check` | Know all of it already; `Problem.brief` is the reason in a few words |
| `draft.mock.spends_picks` | Lunatic Draft with a round that may follow: whoever is picked now is missing there |
| `draft.mock.another_may_follow` | Whether the match can go on after this round |
