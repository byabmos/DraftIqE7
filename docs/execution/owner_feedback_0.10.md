# What the owner found while using 0.10.0 (2026-12-25)

**Fifteen new drafts in Live mode on a new profile: 10 won (one opponent quit), 4 lost, 1 without a result.** With 0.9 it was 4 won, 6 lost, 2 unknown.
Encouraging, but fourteen games can still be chance. The old profile was deleted by the owner on purpose.

| # | Wish or finding, in the owner's sense | Meant solution | For |
|---|---|---|---|
| G1 | **Most important: Warfare Rules.** From Champion upwards each match has a random rule. It has to come first, before the pre-bans, and shape heroes, playstyle and all advice; the season's current rotation, renewed with every update | Research first (`assignments/research_warfare.md`). Then a first step in Live mode, "WHICH RULE?", only from Champion on; each rule with its text, source, season and date; its effect on heroes read from skills and stats, and named in the reasons | 0.11 |
| G2 | The playstyle is the base of everything and is written so: "Best pre-ban for your playstyle" | In every step, picks, protected pick and bans. If the style and the best result disagree, say so (F44) | 0.11 |
| G3 | Under each hero one short reason, for pre-bans, picks, the protected hero and the final bans | Also for heroes already banned or picked, theirs and one's own | 0.11 |
| G4 | Tell the opponent's playstyle from their pre-bans, picks, protected pick and final ban | "Looks like: Aggressive / tempo", with how sure, growing with each step; used for the answers | 0.11 |
| G5 | Placing the heroes, whom to attack first and whom to leave alone at first are missing, in Live and in Details | F47 and F48, in both | 0.11 |
| G6 | Playstyle page away; the choice on the draft screen is good and stays | Also in the first start, with a short explanation of each, only there and in the tutorial | 0.11 |
| G7 | After a win there should be good answers too, not only "wrong ban", "bad draft", "unlucky" | For a win: good draft, good ban, played well, lucky. For a loss as now | 0.11 |
| G8 | Filter by element and class during the draft | In Live mode as well, small, beside the search | 0.11 |
| G9 | Sort and filter heroes by speed | On the Roster page | 0.11 |
| G10 | Each profile has its own Fribbels data; a new import says what changed, how many, and what failed | A summary after each import: new heroes, changed gear and speeds, heroes gone, what could not be read | 0.11 |
| G11 | Arena mode beside RTA: the opponent's team is fixed, no bans; enter it and get a team that beats it. Each week ask for wins and losses on offence and defence | Research first (`assignments/research_arena.md`); a mode of its own, no mixing with RTA figures | 0.12 |
| G12 | Statistics said "2 days ago"; the newest there is, to the hour if possible, from several sources, the most recent chosen | Find out how often each source really changes; show the time of each. Never call something newer than it is | 0.12 |
| G13 | News inside the app: patch notes, balance changes, and a notice when DRAFTIQ has an update | The publisher's notices are read already (Steam); a page for them, and T24 for the app's own versions | 0.12 |
| G14 | Testers' bug reports, questions and wishes over the internet | **Decided by the owner (2026-12-25): a private Discord channel** with a webhook. Its address is a secret: anybody who has it can post there. So it is never in the repository, the program or the installer; the owner enters it once on each PC, or it lies in a small file beside the installer in the household's zip. Before sending, the tester sees everything that goes out and presses Send; the picture only if ticked; at most a few reports an hour; if it fails, the file is kept as today. No mentions of people, no links from the text | Tester version **Changed by the owner on 2026-12-26: no Discord.** Testers save one file and send it to the owner, who passes it on. The app sends nothing |
| G15 | The review in the Library is liked. For testers it becomes questions and answers, where they can also ask; at launch the review stays and the app learns from it. "Ask questions, because these guys have played for long" | Short cards, one question at a time, never during a draft, always to be skipped. **What to ask:** the counters that matter most and wait for a review ("Is X good against Y?" Yes, No, Depends, with a word why); nicknames; who stands in front and at the back; whom to attack first in a well-known team; which rule or number in the app is wrong; what the publisher's texts leave open (when Battle Frenzy begins, whether a Warfare Rule holds for both sides). First: how long they have played and in which league, so that an answer can be weighed. A field for tips and questions of their own. **Answers are opinions:** shown as "3 of 4 testers say yes", never as fact, and they count in the advice only after the owner's yes. They reach the owner like the reports (G14), with nothing sent unseen | Tester version |
| G16 | How a fight works (Battle Frenzy and the rest), researched, used where needed, **and mentioned in the app** | [What is known](../battle_rules.md). **Used:** plan for the fight, places, risks in picks. **Explained to the player:** in 0.11 a "Rules" part that opens from Live and from the plan, two short pages, *Warfare Rules* (this season's list, what each means, from which league) and *Battle rules* (Battle Frenzy, who moves first, elements with Aether, debuffs at most 85%, places; Protector's Punishment for Arena); in 0.12 in the help of the new design and as cards beside the step they matter for. Each line says since when it is known; the table of Battle Frenzy "as published in January 2024, not confirmed for today". Also in the call guide and in the questions to testers | 0.11 used and explained; 0.12 in the new help |
| G17 | **Battle Rules** of a Mock Battle room: Standard, Round Mode, Lunatic Draft, No Duplicate Classes, Draft Mode, Warfare Rules on or off. Asked for several times and first misread by the director as "how a fight works" | [All of them, with sources](../mock_battle.md). The rules engine and the page for the room are begun at once; the draft rules live in one place and grow by these modes | 0.11 if finished with the rest, else right after it |
| G18 | "Read players' passives and skills before better drafts, some drafts don't make sense" | Today skills give roles, the plan for the fight and the Warfare Rules; picks and bans rest mostly on results. Wanted: what a skill or passive does with or against the others in this draft counts before the pick: an own skill that sets off an enemy passive (as in the lost game with Ivana), passives that work together, passives that switch each other off, a team whose skills do not serve one plan. The reactions of the plan for the fight (38 heroes react to attacks, 39 can be set off, 21 name a place) are the start. Each rule compared with the texts of all heroes; counted once where results show the same already; shown as the reason. Tested on the owner's drafts and against 0.11. The owner is asked for an example that made no sense | **Built** for picks and final bans (`coach/interplay.py`), open for pre-bans |
| G19 | "The Ban Protection should help the team drastically, both offense or defense; some didn't make sense, due to low understanding of units" | The slot goes to the hero whose loss would hurt the plan most, judged by what skills and passives do for the whole team: the engine of an attack (speed, stripping, the main damage) or of a defence (healing, revival, protection, taking hits), and by how many others depend on it. Ban rates only settle equals. The reason names it: "Your whole start rests on this hero". If no hero is worth more than the others, say so. Also for the opponent's third slot: what their team can do because of it | **Built** for the own third pick; the opponent's third slot is open |
| G20 | "Check how these units are being played online instead of reading their skills only", from YouTube and everywhere, by agents; "always for all heroes and patches", "updated data always" | Agents research every hero: job, partners, enemies, fight, draft and build, each point with address and date, checked against the skill text, marked as old if the hero was changed since. Round 1: the heroes geared by the owner and the 55 most picked by top players; then all others; after every patch the changed ones again. YouTube's terms forbid automated access, so of videos only what a search shows (title, channel, date, snippet) counts; what a player tells or pastes themselves is welcome. The findings stay out of the repository, like all data of others, and count in the advice only as their own layer with source and date | **Round 1 done** (79 heroes, 532 points, 2026-12-25), not in the app yet; see below |

**Order of the modes (owner, 2026-12-25):** RTA first, then the **normal Arena**, then Mock Battle and Practice, Guild War after 1.0. "Start draft" asks for
the mode and remembers the last one; roster, gear and playstyle are shared, results are kept apart for each mode. If 0.12 grows too large, Arena and
the new look come first and the rest becomes 0.13.

## The new drafts replayed with 0.11 (2026-12-25, read from a copy with the owner's yes)
- In one lost game the owner noted that a hero they left unbanned had decided it. 0.11 calls that ban a close call, names that hero second, and
  warns in the plan for the fight that an own skill gives this very hero Combat Readiness.
- After a win the owner wrote: good draft, "I need to work on how I set up my plays and who I focus on". That is what the plan for the fight is for.
- The hero the owner opens with was banned at the end in four of the fifteen drafts and never stood in the slot with Ban Protection.
- The opening pre-bans were always the same two.

## Research on how heroes are played, round 1 (2026-12-25)
79 heroes, 532 points, 12 sites; kept outside the repository. Checked by a script: every hero is there, all partner names
exist, no address of a source that is closed to us. 62 points have no date. 319 could not be held against the skill text, 19 contradict it.
- **Most of it is match statistics** of other sites, which the app has from the source itself. New are: in which slot a hero is
  taken, usual sets and artifacts (F57), and reasons in words. Written advice for the fight is scarce: 23 points.
- **One page is not to be trusted:** the "counter" tiles of Epic Helper repeat the same heroes and figures on many pages. Its tables of
  matchups look sound. 19 points mention counters and have to be read again before use.
- **Videos** gave titles only (12), which prove nothing.
- Three of the four researchers were cut off by the usage limit after their files were complete, so their own remarks are missing.
- **Before it counts in the app:** the slot a hero is usually taken in, as a habit of other players, and sets for F57. Reasons in words only
  once each was held against the skill text. Next rounds: the other 315 heroes, one researcher at a time to save usage.

### Round 2 (2026-12-25): the next 30 heroes, 206 points
- All 30 have a current source, but nearly everything rests on two sites, and the reasons of one of them read as written by a machine.
  No written guide was found for the heroes tried. Useful: the usual slot, sets, and an order of skills for some heroes.
- **15 heroes whose skills a site describes differently from our texts.** For five of them one of our disputed texts comes from a notice of the publisher (Lethe,
  Chaos Sect Axe, Faithless Lidica, Little Queen Charlotte, Schuri), and the pages of the site carry no date, so the site proves nothing
  against us; for Lethe, Little Queen Charlotte and Schuri our own notes ask for a check in the game or cover other skills. **To check in the game:** Moro (skill 3), Peira (3), Holiday Yufine (2),
  Wanderer Silk (3), Astromancer Elena (3), Festive Eda (3), Blooming Lidica (3), Politis (3), Nahkwol (3), Little Queen Charlotte (2), Schuri (3).
  Until then our texts stay as they are.
- **Decision of the director:** no further rounds for now. 109 heroes are collected, among them all the most picked ones and all the
  owner's geared ones. The other 285 are seldom picked, so the same sites would say even less. First the findings are used (slot, sets); then after each patch
  the heroes it changed.
