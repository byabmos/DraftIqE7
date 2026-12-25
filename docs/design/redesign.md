# A calm face for the whole app: the concept

Concept of 2026-12-24 for F9, F19, F49, F50 and F51 of the [owner's findings](../execution/owner_feedback_0.9.md).
**Parts 1, 2, 5 and 6 are built in 0.12:** the frame, Home, Settings, Heroes, Meta, larger type, and what section 7 says about the frame. Where
each thing is now, and what the owner decided otherwise: section 10. The rest is not built. It builds on the [visual system](visual_system.md). The pictures are drawings with invented
heroes, skills and numbers; they are kept outside the repository and shown to the owner by the coordinator.

**The one idea:** each page answers one question and has one gold button. Whatever only explains comes on demand.

## 1. Four pages instead of seven

| Page | Its question | Holds |
|---|---|---|
| **Home** | Ready to draft? | Start draft; ready heroes, league and playstyle in one line; at most one reminder; the last drafts |
| **Heroes** | Who do I have, and are they geared? | Roster, import, gear, hero details |
| **Meta** | What do others play, and what beats it? | Statistics and library, hero by hero |
| **Settings** | – | Seven lines and one "Advanced" |

**A draft is not a page but a mode.** "Start draft" is on every page. During a draft the four pages disappear; "Leave" keeps
the draft, and the button then says "Back to your draft". After the last ban comes the plan for the fight, then the result.

### Where everything goes

| Today | Then |
|---|---|
| Draft: league, playstyle | One line on Home; the playstyle also in the draft |
| Draft: who picks first | Asked in the draft, in large words (part C decides when) |
| Draft: Why, Opponent, My team, Basis | One page of reasons behind the "?" of a suggestion |
| Draft: all steps, corrections, Redo | "See every step". Redo keeps its key, without a button |
| My drafts | Home, "Your last drafts" and "All" |
| Roster table | Heroes, as pictures. The table stays as "Show as a list", for changing many at once |
| Roster filters | One search that also understands "fire", "knight" or "no gear" |
| "Also recommend Built heroes" | Heroes, in the group "Usable": "Suggest these too" |
| Playstyle | A sheet opened from Home, the draft and the tour |
| Import, undo an import, show the gear | Heroes, "Update from Fribbels"; the gear in the hero's details |
| Statistics: league, most picked, most banned | Meta. For a league "banned most" means after the pick: nobody publishes its pre-bans. Bars show true shares: 25% fills a quarter |
| Statistics: season, first or second pick, order, compare, league aimed for | Meta, "More about this" |
| Library: counters and partners of a hero | Meta, on the page of that hero, with the counted matchups |
| Library: what changed | Meta, "On the rise", and a mark on the hero |
| Library: review of proposals | Advanced. It is work for the owner, not for a player |
| Nicknames | The hero's details; the whole list in Advanced |
| Profiles | Settings, first line. The name stands above only if there are two or more |
| Updates | One line: "Everything is up to date", with the time |
| Backup | One line. Restore and safety copies open from it |
| Animations | Settings, "Movement" |
| Comfortable or Compact | Advanced |
| Data pack, own pictures, signed files, update folder, older data, update log, 14-day trial, rules version, sources | Advanced |
| First steps | The tour; again from Settings |
| Report a Bug | Settings and Help; after a crash it comes by itself |

The date and origin of figures stay on the page that shows them, in one quiet line. That is a rule of the project, not decoration.

## 2. The pages

| Picture | What to notice |
|---|---|
| `01` First start | Two ways in: the Fribbels file, or tapping heroes, those used in RTA now first. The download runs meanwhile |
| `01b` Playstyle and league | Six large choices with one short sentence each |
| `02` Home | One button. One reminder at most, here the missing result |
| `03` Live draft | Whose turn in large words; both teams at 120 to 134 wide; one best choice, four others, a search |
| `04` Before the fight | Where to place the four, then four lines. Meant to be read in ten seconds |
| `05` After the fight | Won or lost, one question, one thing for next time |
| `06` Heroes | Groups instead of filters. "Gear these next" says who is worth it |
| `07` Meta | Choose a hero, read three lines, see who of yours answers |
| `08` Settings | Seven lines |
| `09` Help | Opens over the page; plays one short moving picture |

All but `01b` and `09` exist upright (1080x1920) and wide (1920x1080). `00_overview` shows eight side by side.

**For part C:** the first pictures had both teams side by side with small faces. They now stand one above the other when the
window is upright, so that a face is 134 wide instead of 90; in a window of 640 about 84 fits. Open point: in the turn with
picks 2 and 3, a tap on a hero marked "Goes third" should fill place 3 and then ask for place 2.

## 3. Words

Words of the game stay, since players know them: pre-ban, turn two, speed, league, meta. Words of the program go.

| Now | Then |
|---|---|
| Roster | Your heroes |
| Readiness | "Is the gear ready?", mostly just the group |
| Built (improvable) | Usable |
| In progress | Gearing |
| Planned | No gear |
| Unavailable | I can't use it right now |
| Eligible, can be recommended | Can be suggested |
| Recommend? Yes / No: not owned | (gone; the group says it) |
| Observed, only observed | From counted matches |
| Reviewed, approved | Checked by us |
| Not reviewed, proposal | Not checked yet |
| Basis | Where this comes from |
| Counts +4, points | (gone from the cards; in the reasons "speaks clearly for it" or "a little") |
| 350 matches, as of 2026-12-22 | From 350 matches, until 22 December |
| 8.7 points more than both heroes' results let expect | Wins clearly more often than usual |
| None is on record, no evidence | We know nothing against it |
| Not published, not collected | (gone; an empty value is not shown) |
| Group, bracket, scope | Whose matches: your league, or top players |
| Synergy | Good with |
| Counter | Answer, strong against |
| Composition | Team that works |
| Gap, your team lacks | You still need |
| Threat | Danger |
| Protected | Cannot be banned |
| Final ban | Ban (theirs, yours) |
| Standard | Balanced |
| Tank / turn two | Turn two: survive the first hit, then win |
| Aggressive / tempo | Fast: move first and hit first |
| Counterattack / bruiser | Hit back: counterattack and outlast |
| Flexible | Whatever fits |
| Profile | Player |
| Hero data | Heroes and pictures |
| Import a data pack | Take the heroes from another PC |
| Density, Comfortable, Compact | Room between things: normal, less |
| Animations: System | Movement: like Windows |
| Signed knowledge file | Answers and partners from the owner |
| Safety copy | Automatic backup |
| End draft | (gone; Won or Lost ends it) |

Two rules: no sentence on a page may explain what the app does *not* know unless it changes what the player should do; and
an uncertain statement says so in one word: "probably", "usually", "habit", "general choice", "close call".

## 4. The guide

**The tour, five steps on the real pages:** your heroes; check them (who is ready, by the gear); your style and league;
a practice draft; done. "Skip for now" is always there. Every step is kept, so that the tour goes on where it was left.

**The practice draft** is new. The real live mode runs with an invented opponent, who picks from the heroes most picked in the
league. It is called practice throughout, is not saved among the drafts and never counts. If the figures are not there yet, it
uses three fixed examples. It has a use after the tour as well: try a new hero or playstyle without losing points.

**Help** is on every page and key (F1). A sheet with one moving picture of about six seconds and at most four lines, then
"All help" for the whole guide with a search.

**Moving pictures:** no video files. The app's own parts play a small scene with invented heroes, driven by a list of steps.
So they are sharp at every size, need no download and cannot show an older version of a page. They play once, only when
Help is opened, and can be played again. This is the one exception to the 420 ms limit. With movement off, the scene
stands still as three numbered pictures.

**Again:** Settings, "Show me around".

## 5. Visual rules

Colours stay as in `theme.py`. Dark, gold for the player and the main action, violet for the opponent and for focus.

| Rule | Value |
|---|---|
| One gold button on a page | Everything else is quiet. If two seem needed, the page asks two questions |
| A hexagon is a place in a team | From the logo. Nothing else is a hexagon, except the steps of the tour |
| A hero to choose from is an upright card | Figure, name, one reason |
| Boxes only for what is chosen or urgent | Else a thin line or room. No boxes inside boxes |
| Type, in points at 100% | Turn 45, page 36 to 42, section 18 to 24, text 13 to 16, small 12. Nothing on a main page below 11 |
| Palatino Linotype | Page titles and hero names only. All else Segoe UI |
| Room | 8, 16, 24, 40. Page margin 40, below 700 wide 16 |
| Height of controls | 46 at least, main button 60 to 100 |
| Corners | 12 for buttons, 16 to 20 for cards |
| Contrast | Text at least 4.5 to 1 (muted text on a card has 7.7), signs and focus 3 to 1. A border of 2 to 1 may decorate, never tell |
| Never by colour alone | Side: colour and word. Won and Lost: colour, sign and word. Ban: stripe, grey and word. Chosen: border and tick |
| Focus | A violet ring of 3, 2 away from the control. On a gold card outside the gold edge |
| Keys | Every page by Tab and arrows; in the draft typing goes to the search at once. Digits enter a suggestion only with Alt, since names are typed |
| Movement | As in the visual system. Between steps of a draft under 200 ms; only the turn, the filled place and the cards change |

**With PySide6:** hexagons are cut once per hero and size into a kept picture. Fading edges of figures are part of that
picture. No blur, no mask while drawing, no layer effect. Home shows five figures, still, from the heroes picked most; each
loads in the background. At most 16 figures stay in memory, as today.

**Scaling and narrow windows:** the arrangement follows the width in the app's own units, so 1920 at 200% is the arrangement
for 960. Below 700: teams 84 wide, the four others as two by two, words beside icons only where they fit. Heroes shows the
details over the list. If text is larger, cards become taller, never the text smaller.

**Real artwork will look different.** Epic Seven's figures are taller and busier than these drawings. The first part built has
to be judged with the owner's own pictures.

## 6. Ideas, ranked

| # | Idea | Brings | Cost | Data |
|---|---|---|---|---|
| 1 | **Say the danger before the pick.** One line on the best choice: "Careful: loses to Corvane, still free" | Much: the app knew the danger in one of the owner's games and said it only in the review (F39) | Small | We have it |
| 2 | **Gear these next.** Two owned heroes who would widen the choice most | Much: ten good heroes decide more than the order of five suggestions. Easy to understand | Medium | We have it: gear, roster, statistics. Better with own matches |
| 3 | **Own last 100 matches by link** (planned for v1.1; move it forward) | Much: no typing of results, real weak spots, and where players place their heroes. The first test whether our advice is any good | Large | Seen at the publisher's public page, undocumented. Same judgement about the terms as for the statistics |
| 4 | **Whom to go for, and who is the danger** (F48) | Much for newcomers, some for Master. Wrong advice costs trust, so three kinds of proof only: skill text, counted matchup, low base Health | Medium | Skill texts and matchups: yes. That it *works* in a fight: no data. Say "go for", never "wins" |
| 5 | **Practice draft** | Ease, and a safe place to try | Medium | We have it |
| 6 | **Placing the four** (F47) | Seldom decides, but then fully. Fast to read | Small | Certain for 22 heroes whose skill names a place, and against enemy skills that aim at the front. The rest is habit and is called so. Idea 3 would bring evidence. Nothing tells top from bottom |
| 7 | **Plan by the opponent's usual builds** (F18) | Who probably moves first; whether immunity is likely | Medium, and 13 requests a day become more | Found at the publisher: sets and speed in steps of 16, per league. **Not decided.** No artifacts. Always "usually". Pointless without the own speeds |
| 8 | **Stay on top of the game.** A pin that keeps the narrow draft window in front | Ease for everybody with one monitor | Small | None. It only sits there; it never reads the game. To be tried with the game in full screen |

**Judged and refused**
- An assistant to talk to. It needs an online service or a very large program, and says things nobody can check. The four
  lines before the fight do the useful part.
- A "bot that thinks" inside the app. A fresh pair of eyes with each version (F51) is right; it belongs to the work, not to the program.
- More charts. No chart helped in the ten drafts.
- A score for the player or for a draft. It cannot be explained honestly.
- Reading the screen of the game. Ruled out by the project.

## 7. What to remove

1. **"Helpful" and "Not helpful"**: nothing learns from them. The question after the fight replaces them. Old answers stay stored.
2. **The points on the cards** ("Only observed +6 −4").
3. **The preview of the last hero** beside the list in the draft. It takes a quarter of the page and says nothing new.
4. **Key figures without a value** ("Not published", "Not collected") and the standing panel "What these figures do not say".
5. **Filters for element and class in the draft.** Typing is faster, and a forgotten filter hides a hero.
6. **Foot lines** with the list of sources and the version of the rules, on Heroes and in the draft. They go to Advanced.
7. **The trial and the update log** from the player's sight. For friends who test it, wholly.
8. **"110 to review"** as a heading of the library. A player cannot do anything with it.
9. **"End draft" and Redo** as buttons.

Compact and the league aimed for could go altogether. They are criteria of approved milestones, so they only move to Advanced;
removing them is for the owner to decide.

## 8. Order of building

Each part is shown to the owner before the next begins. Rules, advice and database stay as they are, except where named.

| Part | What | To show |
|---|---|---|
| 0 | 0.10 comes first: advice, readiness from the gear, live mode. No face repairs an empty list | A real draft |
| 1 | Words of section 3 and the removals of section 7, on the present screens | Cheap, and felt at once |
| 2 | The frame: four pages, draft as a mode, Home with the last drafts; type, buttons and hexagons as shared parts | Home with the owner's own figures |
| 3 | Live mode in the new parts, larger teams, the danger before the pick (idea 1) | One match beside the game |
| 4 | Before and after the fight: placing, four lines, one question | Three finished drafts |
| 5 | Heroes: roster and import in one, gear these next | An import of the owner's file |
| 6 | Meta | "Who beats this hero?" found in ten seconds |
| 7 | Settings and Advanced; the list of section 1 is checked point by point, so that nothing is lost | – |
| 8 | Tour, practice draft, help. Last, since it shows the finished pages | Somebody who has never seen the app gets to a finished practice draft without a question |

Every part: upright, wide, 1366x768 and 640 wide; 100 to 200% scaling; by keyboard; movement off; the journey test stays green.

## 9. Doubts

- **Calm hides doubt.** One large best choice looks surer than it is. "Close call" and "General choice" have to stay on the card itself.
- **Whether the advice is good is not known.** 4 won and 6 lost prove nothing. A better face makes people follow it more readily, right or wrong.
- **Fast entry matters more than beauty.** If the large card makes the search slower to reach in a match, the card shrinks.
- **The four lines before the fight** are the riskiest text in the app. Better two lines with proof than four with a guess; an empty line is left out.
- **How long the placing can be changed** in RTA is not known. If the time is short, the page has to open with it, as drawn.
- **When the player learns who picks first** was not checked in the game. The live mode needs to know that for its first step.
- **"Turn two" and "Gearing"** were not tried on a newcomer. The first tester decides.
- **Testers** are people of the household; settled by the owner (F22), nothing goes public.
- **Order within a pair** (Director): the first suggestion is always the hero to tap first. If one of the two belongs in the third place, its partner is offered first when that is place 2, and it is offered itself when the place due is the third.
- Titles are drawn with a stand-in for Palatino and texts with one for Segoe UI. Widths on Windows will differ a little.

## 10. State of building (0.12, 2026-12-25)

**The owner's later word counts more than the text above:** element and class filters stay in the draft (section 7, point 5 is
void); sorting and filtering by speed stays on the roster; the review of counters stays, under Advanced; the game's own names
always stand as the game writes them (`docs/game_terms.md`); the names of the playstyles stay; a profile is called Profile.

| Of section 1 | Where it is now |
|---|---|
| Draft: league, playstyle | One line on Home, each to change there; the playstyle also at the top of the draft |
| Draft: who picks first | Asked in the draft (since 0.11) |
| Draft: Why, Opponent, My team, Basis | As before: "?" in Live; the four buttons in Details. *One page of reasons: part 3* |
| Draft: all steps, corrections, Redo | "Details". Redo has its key, no button |
| My drafts | Home, "Your last drafts" and "All". Also in Details |
| Roster table | Heroes shows pictures in groups by readiness. The table, whole, is behind "Show as a list"; "Choose several" changes many among the pictures |
| Roster filters | Heroes: one search (name, nickname, initials, element, class, "no gear"), beside it element, class, "Speed at least" and the order; both views share them. Rarity, use in RTA, readiness, "to" of the speed, "No gear" and "Owned only" are in the list |
| "Also recommend Built heroes" | "Also suggest Built heroes", beside the name of the group Built, and in the list |
| Playstyle | A menu from Home and the draft; large choices in the startup guide |
| Import, undo an import, show the gear | Heroes, "Update from Fribbels": gold while nobody is there yet, or while the file last chosen was saved again; then one tap reads it. Undo, what changed and the gear of all stand on that page; a hero's own gear is in its details |
| Statistics: league, most picked, most banned | Meta, first view; true shares. The league is the one of Home |
| Statistics: one hero | Meta, page of the hero: picked, banned, won, with the average |
| Statistics: counted matchups and partners | Page of the hero, "From counted matches": those chance does not explain, "Exact figures" with the range. All others: "More about this" |
| Statistics: whose matches, season, first or second pick, order, long list, league aimed for, compare with a league | Meta, Statistics: the second button, or "More about this" |
| Statistics: sets, artifacts, over time, partners Smilegate names | The same, at a hero |
| Two heroes beside each other (new) | The same, at a hero: "Beside another hero" |
| Statistics: changes in pick rate | Meta, "On the rise"; also those that fell in Statistics |
| Library: counters, partners, strong against, teams | Page of the hero, "Checked by us", with "Conditions" |
| Library: sources, reasons, confidence, history of a hero, filters | "Our entries and their sources" at the hero opens the Library |
| Library: what changed | "What changed in our entries" on the first view |
| Skill texts on two heroes (so far only in the draft) | Page of the hero, "What the skills say", with "Words of the skills" |
| Library: review of proposals | Settings, Advanced, "Check entries"; at a hero "Check 3 entries" |
| Nicknames | Settings, Advanced; in the draft where a name is not found; in the hero's details |
| Profiles | Settings, first line. At the top right only while there are two or more |
| Updates | Settings, one line with "Look now"; "More" opens the details |
| Backup | Settings, one line; "Restore" opens restoring and the safety copies |
| Animations | Settings, "Movement" |
| Comfortable or Compact | Settings, Advanced, Display: "Room between things" |
| Data pack, update folder, older data, update log, trial, sources of each kind | Settings, Advanced, Updates |
| Own pictures, signed files, access key | Settings, Advanced, each by its name |
| Rules version, all sources | Settings, Advanced, About |
| First steps | Settings, "Startup guide"; Home reminds once while it is not finished |
| Report a Bug | Settings. Also the small sign at the top right of every page and match, because its picture shows the page it is pressed on |
| Mock Battle, Arena, Practice | Modes on Home. Their pages are as before |

| Of section 7 | State |
|---|---|
| 1 Helpful, Not helpful | Gone. Old answers stay stored with their drafts |
| 2 Points on the cards | Gone. The words behind a suggestion still name them |
| 3 Preview of the last hero | Part 3 |
| 4 Figures without a value | Gone, with the panel "What these figures do not say"; what it said is in About, Known gaps |
| 5 Filters in the draft | Stay (owner) |
| 6 Foot lines | The date of the hero data stays below the heroes; sources and rules version are in About |
| 7 Trial and update log | Under Advanced |
| 8 "110 to review" | Gone from the library |
| 9 "End draft" and Redo | Gone as buttons. Won or Lost ends a draft; "New draft" gives one up |

**Part 6, otherwise than drawn:** faces are square, since a hexagon is a place in a team; no line of the first view stays
beside the hero, because the search is always there; Statistics and Library keep their pages for what is seldom needed, and the
Library has no button of its own until it is open. Words of section 3 are on Meta and mostly on the Library.

**Of part 5, otherwise than drawn:** the groups keep the names Ready, Built, In progress and Planned, since the draft, the library, the
startup guide and the advice use them; "Unavailable" is a group of its own. "Gear these next" (idea 2) is not built: whom to gear is advice, and
that belongs to the coach. "Good against" and "Good with" are one tap away under Meta instead of a second copy here.

**Not built although drawn:** the size of text as a choice in Settings (it follows Windows), Help on every page (part 8), the
words of section 3 on the older pages, controls of 46 on the older pages where a table or a small window has no room for them.
