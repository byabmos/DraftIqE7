# What the owner found while using 0.9.0 (from 2026-12-24)

Being collected. **Nothing here is built before the owner says "I'm done".** The owner plays ten real drafts with it.
After three games: one won, two lost. First one: won, "a very good pick"; one hero died through play and not through the draft.

| # | Finding or wish | Meant solution | State |
|---|---|---|---|
| F1 | Setting readiness by hand is a hassle | Set from the imported gear, with the reason, always changeable | Collected |
| F2 | Ticking every new hero is needless | All ticked; the player unticks | Collected |
| F3 | "Not owned" in the import confuses | "New" | Collected |
| F4 | Heroes without gear show "unknown" speed | Base speed fully awakened, marked "no gear"; with artifact and exclusive equipment where the file has them | Collected |
| F5 | Some import the whole roster | Tell heroes used in RTA from the rest | Collected |
| F6 | Choose RTA heroes in one go | "RTA units used right now", from the statistics, then the player checks who is missing | Collected |
| F7 | Then look at the gear | Which of these are geared and which are not | Collected |
| F8 | "Unavailable" is not understood | Hide it or name it clearly | Collected |
| F9 | No guide | A tour at first start, moving pictures, a plain word beside each setting | Collected |
| F10 | Pre-bans need a button first | There at once when the draft opens | Collected |
| F11 | Pre-bans ignore the playstyle | Checked in the code of 0.9.0: true. The playstyle gives picks 2 points at most and pre-bans none | Confirmed |
| F12 | Not visible whether the playstyle works | Show it in the draft | Collected |
| F13 | Speed column of the roster was empty | Unclear whether also for geared heroes; asked | Open question |
| F14 | Notes and Won/Lost are liked; use them to see a player's weaknesses | Tell "good draft, badly played" from "bad draft"; quick answers beside the free text | Collected |
| F15 | Be more straight to the point | Short: whom, why, done. Details on demand | Collected |
| F16 | The review speaks of what nobody can know ("nothing on record", the opponent's stats) | Leave that out; judge by the own builds and playstyle; how the team helps and how to play it | Collected |
| F17 | Playstyle changes gear and draft | Playstyles worked out from real data and used throughout | Needs a source |
| F18 | Guess the opponent's usual builds and what may happen | Only as "usually built", never as fact | Needs a source |
| F19 | Statistics page strains | Simpler | Collected |
| F20 | Icons of the gear; gear shown much as in the game | As far as sources and rules allow; the file is never packaged | Needs a source |
| F21 | The owner's name as developer in the app | In About: "Abmos" (spelling confirmed 2026-12-24) | Collected |
| F22 | A version for testers: zip with installer and readme, guide inside | After the redesign. **Settled, do not ask again** (owner, 2026-12-24): "friends" always means people of the household; nothing goes public, and the owner will say so if that ever changes | Planned |
| F23 | What the app needs must come with it, and it should update itself | Everything is in the installer already; own updates are built (T24) and need a key | Mostly done |
| F24 | An assistant that gets to know the player | From results, notes and own drafts, on this PC only | v1.2, `assignments/learning.md` |
| F25 | Better integration of the parts | Import, roster, playstyle, draft and review as one path | Collected |
| F26 | Under Won/Lost, invite the player to write how it went, with an example ("I sent my hero into that one, and it died") | A visible field with an example and a word on what it is for | Collected |
| F27 | Learn from that note: was the matchup bad, which own hero would have been better, which passive mattered | The app finds the hero names in the note, then shows the skill texts and figures of that matchup and better own heroes. What the opponent wore stays "possible". It does not claim to understand more than the names and a few plain words | Collected |
| F28 | Testers' bug reports reach the owner by themselves | Possible with a place that receives them, without a password in the app. The tester sees what is sent and presses Send; no notes or names without consent. Today the app sends nothing | Needs a receiving place; part of F22 |
| F29 | Testers can send wishes | The same way, "Suggest something" beside "Report a Bug" | Part of F22 |
| F30 | "Why don't you put who to ban?" The final ban advice was not noticed | Replayed in 0.9.0 at 1080x1880: "Whom to ban" stands at the bottom, small, and opened with "Nothing speaks clearly for any of these bans". Wanted: one large "BAN THIS" with one reason, at the place where the ban is entered; if it is close, say so in a word and still name one | Confirmed fault of the screen |
| F31 | Keeping up is hard: a live mode with one large screen for each step | Pre-bans (mine, then theirs), picks in turn order with the side in large words and colour, my final ban, theirs. One tap enters the hero for whoever's turn it is and goes on by itself. Best suggestions largest on my turn, the most met heroes first on theirs, search always there, one large Undo. The order of steps exists already; this is a new face for it. The full screen stays for afterwards | Collected, high priority |
| F32 | Second draft: lost, "everything was good" about the draft itself | Look at the record together with the other games | Collected |
| F33 | A hero without gear was suggested in a match | All 77 were marked Ready in the import, on the director's own advice, so the app could not know. F1 has to prevent this: without gear never Ready by itself, and the import says so. The results of games 1 to 3 are to be read with this in mind | Confirmed; highest priority |
| F34 | A tap on a suggestion should enter it at once | Now a tap only explains, and "Enter this hero" enters. Turn it round: tap enters, a small "?" explains, Undo is large | Collected, with F31 |
| F35 | The words under the names in the suggestions cannot be read whole | One short reason that always fits, larger; the rest behind "?" | Collected; a screenshot was asked for |
| F36 | The gear optimizer in version 1 | Director's advice: readiness from the gear (F1) and "who to gear next" first, since they repair what went wrong here; the optimizer (M16) after v1.0, since it is a large part of its own and Fribbels does it meanwhile | The owner decides at the end |
| F37 | Followed every first suggestion, and the review then said "your team lacks help for allies" (game 4) | Checked in the code of 0.9.0. Picks are judged one at a time: a matchup or partner counts 2 to 6 points, filling a gap 1, playstyle at most 2, "Standard" only 1 and only for a gap. So the team is never planned as a whole, and the gap is found at the end. "Nobody left" also counts after the final ban, so the healer may have been banned. Wanted: plan the five from the start (keep a place for what is missing, allow for one ban), let the playstyle shape that plan, and never blame the player in the review for a pick the app put first | Confirmed fault of the logic; highest priority, with F1 |
| F38 | "What is this based on? Is it a counter, a playstyle?" | One line per suggestion in plain words, for example "Strong against X", "Your team still needs a healer", "Fits your playstyle". The playstyle always in view (F12) | Collected, with F31 and F35 |
| F39 | The owner let the director read the saved games (2026-12-24, a copy, opened for reading only) | First five games of 0.9.0 replayed: 23 of 25 picks were among the suggestions, 15 the first one; 4 of 5 final bans were the first suggestion. Won 1, lost 3, one without a result. So the results speak about the advice, though five games prove nothing. In game 5 only one hero was offered for the last two places, and none who helps allies: a clear case for F37. A danger the review named (game 2) was the one that decided the match by the owner's note: say it before the pick and not after | Read again after ten games; the games themselves stay out of the repository |
| F40 | **Bug:** no hero suggested for the second pick, on the player's turn (game 6) | Reproduced with 0.9.0. The opponent opens with School Nurse Yulha, the player answers with Commander Pavel, then the list is empty: `Advisor._best` keeps only heroes with proven points for them, and says "No suggestion is better than a guess". Wanted: on the player's turn always five ranked heroes as long as five are ready and free; without proof for this matchup rank by overall results in the league, the team's needs and the playstyle, and call it "general choice". Nothing is invented by that. Test: over many random drafts the list is never empty while a ready hero is free | Confirmed bug; highest priority |
| F41 | Not clear what the order of the suggestions means | "1 Best choice", then "2 if it is taken or you do not want it", in words on the screen | Collected, with F31 |
| F42 | A folder for bug reports | Made on the owner's PC: `build\bug reports`, ignored by Git. "Report a Bug" should offer it, or a folder of its own, by itself | Folder made; the offer is collected |
| F43 | First bug report from the app itself (game 6), with a picture of the real screen, 1080x1920 | It is F40, confirmed on the owner's PC; draft, version and picture arrived whole and the profile name was covered. Also seen: the lower third of the screen stays empty, the hero list stands in alphabetical order and not by fit, and heroes without gear are still in it | Report works; the rest goes to F1, F31 and F40 |
| F44 | What "best hero" has to mean | First only heroes the player owns and has geared. Then in this order: good against the opponent's whole team and not one hero of it, also against what is likely still to come; good for the own team (what is missing, who works together, what is left after one ban); fits the playstyle. In 0.9.0 the first two are there in part, pick by pick, and the playstyle hardly counts (F37) | Defines F37; highest priority |
| F45 | Base it on the meta, on RTA statistics and on what people pick in their matches | The counted matches of the leagues and of the top players are used already, mostly for pairs. To add: which whole teams and combinations win now, who is rising since the last patch, and the usual builds (see the research below). Popular is not the same as good: both are shown apart | With F37 and F44 |
| F46 | The protected third pick is for a hero who can turn the whole game | Now the third place counts 1 point, and only for half of a combination. Wanted: the plan (F37) decides early which hero the team stands on and puts that one in the third place, since it cannot be banned. The third pick always falls into a pair (2 and 3, or 3 and 4), so the app says which of the two goes third. The same for the opponent: their third pick cannot be banned either, so warn at once and answer it with the picks that are left. In game 2 the hero that decided the match by the owner's note was the opponent's protected third pick | With F37 and F44 |
| F47 | After the bans, show how to place the four heroes: one in front, one above, one below, one at the back | Was idea Q3, waiting for evidence. Found now: the skill texts of 22 heroes name a place (front row, back row or "foremost", in the texts of 24 December) (for example Boss Arunka in front; Uncharted Pioneer Politis attacks in front and defends at the back; Juni takes 30% of the damage of whoever stands at the back; Christy's effect fails if she stands at the back herself). Enemy skills count too: Eye of the Abyss Fumyr's third skill hits "the foremost enemy Hero" and detains it, so the plan says who must not stand in front against Fumyr (game 2 may have been lost there; the owner is asked who stood in front). Shown as a picture with the reason at each place. Certain where a skill says so; otherwise "habit: sturdy in front, fragile at the back", named as such, until there is evidence. Upper and lower place: nothing found that tells them apart. The owner: the game does not always place them well by itself, so the app shows it right after the picks and bans; a hero in front may draw single attacks but not attacks on all. Until when it can be changed in RTA is to be seen in a match | Collected; small, after F1, F31, F37 and F40 |
| F48 | After the draft always a plan for the fight: who is the threat, what they can do with their usual build, whom to deal with first, what to do at the start | Three or four short lines, not a text: **Danger** (who, and through which skill), **First target** (and why, or "leave alone at first"), **Your start** (who probably moves first: own speed from the import against the usual range of theirs), **Careful** (a passive that the own heroes would set off, as in game 1). From skill texts, counted matchups and usual builds (F18); what is guessed says so. Beside the formation (F47). Can be read in ten seconds | After F37; needs the usual builds |
| F49 | The whole interface needs a rework: "I like the vibe, but it's too technical. Make it modern, easy for anyone to use" | Keep dark, gold and violet. New: fewer things on each page, plain words, large pictures. First pictures of every page for the owner to see, then building, after 0.10's parts are in | **Direction and all pages seen and approved by the owner** (2026-12-24, "Good"). To be built after 0.10 (`docs/design/redesign.md`) |
| F50 | The guide belongs into the app, for setup and for everything | With the redesign, so that it is written once | Design begun |
| F51 | Somebody who thinks about better ways all the time | One look at the whole product with each version, by a fresh pair of eyes, with few and ranked ideas | Begun |

## Research for F1, F4, F5, F11, F17, F18, F20 (2026-12-24, reported by one specialist, not yet tried in the app)

- **Usual builds exist at the publisher.** The Hero Analysis page asks
  `POST https://e7api.onstove.com/gameApi/getHeroAnalysis` (hero, season, league) and gets the five most used set
  combinations with share and win rate, and how final Speed, Attack, Health and others are spread, per league.
  The total of a spread is the sample (42,251 for one popular hero in Master, 26 for a rare one). No artifact and
  no main stats. Speeds come in steps of 16, so only ranges can be shown.
  robots.txt allows it. The terms bar "unauthorized" collection: the same judgement and the same risk as for the
  statistics collected today, and no permission. If used: only owned, picked and likely heroes, kept for a day.
  To decide before building: how many requests a day, against 13 now.
- **Artifacts and sets of top players:** in the e7meta data the app has already; 206 heroes, with samples. Its speed targets
  come from hunts, so they are not for RTA.
- **Not used:** Hideout Gacha (terms and robots.txt forbid it), Epic7RTAStats (offers no access to its data),
  Epic7DB (reportedly a year old, not checked), e7rtabot and slendy (as before).
- **Playstyles:** no authoritative definition found. The app's own, named as such: aggressive = high usual speed, openers;
  turn two = tanks, much Health and Defense; bruiser = Counter or Lifesteal sets; control = stuns and debuffs,
  Effectiveness; standard = fills the gaps; flexible = fits several. The same for pre-bans.
- **Speed without gear:** the hero data has it for level 60, fully awakened. Imprints are separate. The account file names
  the artifact, but exclusive equipment only by a number. Whether the file's speed already holds it is not confirmed:
  add nothing on top before that is known.
- **Icons:** set icons lie on the host the portraits come from; collected on each PC, never packaged. None found for
  the pieces: draw our own in the manner of the game.
- To correct when this is built: `docs/statistics.md` and `docs/data_sources.md` say that the publisher shows no sets
  per league and no sample.
- For the record: Hideout Gacha's page and terms were read before its robots.txt, which bars this; reading stopped there.
  At the publisher about 80 public script files and two hero requests were loaded to find this. No login, no player data.
