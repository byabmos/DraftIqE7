# DRAFTIQᴱ⁷ user guide

DRAFTIQᴱ⁷ helps you draft in Epic Seven Real-Time Arena (RTA). You type in what happens in the
draft. The app answers with picks and bans from the heroes you really own, and says why.

It never touches the game. It does not read your screen and does not press anything.

It is a private app for one household. Do not pass it, or its data, to other people.

## 1. Install

You get one file, `DraftIqE7-Setup-…exe`. Start it and follow it; it needs no administrator rights.
Windows may warn because the app is not signed: choose **More info**, then **Run anyway**.

- If someone gives you the folder `DraftIqE7`, copy it anywhere you like, for example to
  Documents. Start `DraftIqE7.exe` inside it. You need no administrator rights.
- If you have the source code, install Python 3.11 or newer, then run `build_windows.bat`. The
  folder appears in `dist\DraftIqE7`.

You need Windows 10 or 11, 64-bit. You need no Java, no Epic Seven and no other program.

The program is not signed. Windows may warn you at the first start. Choose **More info**, then
**Run anyway**, but only for a copy that you trust.

Your data is kept apart from the program, in `%LOCALAPPDATA%\DraftIqE7`. To update the app, run
the newer installer, or let the app do it: see [Updates](#6-updates). If you were given the folder
instead, replace the folder. Your data stays. To remove the app, delete the program folder. To
remove your data too, delete the data folder.

Only one copy of the app can run at a time.

## 2. First start: the startup guide

At the first start, and for every new profile, the app takes you through five steps. Everything
is kept as you choose it. **Skip for now** leaves at any time. Closing the app in the middle
goes on at the same step.

1. **Your heroes.** **Choose the file** reads the save file of the Fribbels optimizer (see
   [Update from Fribbels](#update-from-fribbels)); afterwards press **Next: check who is ready** at the top. Or press
   **Show me the heroes** and tap each one you have geared: it counts as **Ready**. Those used
   in RTA now come first. Tapping again takes back what you just tapped; heroes you had before
   are changed under **Heroes**.
2. **Check them.** One group at a time: Ready, Built (improvable), In progress, Planned. Choose
   a hero, then the right word. Only Ready heroes are suggested.
3. **Style and league.** Tap one or more styles. They change the order of suggestions and never
   hide a hero. Then tap your league, or **I don't know**.
4. **A practice draft** (see [Practice](#practice)). You can skip it.
5. **Done.**

Without hero data the first step offers **Collect hero data** (about 140 MB, once; about
400 MB of free space) or **Import a data pack** from another PC of your household. You can go on
while the collection runs.

To go through it again: **Settings, Startup guide, Show me around**. After **Skip for now** it
opens where you left it, and Home reminds you once that it is not finished. If you used the app before there was a guide, one line says once that
it exists; nothing opens by itself.

In the **tester version** a tour takes the guide's place at the first start. It lies over the whole window: the real
page is dark but for the part it speaks of, and one or two short sentences stand beside it. **Next** (or the right arrow
key, or a tap on the lit part) goes on, **Back** (left arrow) goes back, **Skip the tour** (Esc) asks once and leaves. Where there is something to do,
the lit part can be used, and **Do it for me** does it. It leads through your heroes, how you like to win, your league, a practice draft
from the pre-bans to the plan, Arena, Meta, News, the questions and how to report. Too few Ready heroes? For the practice draft the app lends you some; your list stays as it is.
It comes by itself once, and goes on where it was if you close the app. **Settings, Startup guide, Show me around** opens it again.
On the [patch notes](#patch-notes) it has a second button, **Show me**, which leads to the new places. The window
[Report a Bug](#12-report-a-bug) is called **Report or ask** there and takes questions and wishes too, and the Library asks short questions. More: [the tester version](tester.md).

### Why there may be no suggestions yet

The app only suggests what it can explain. It needs:

- heroes of yours that are **Ready**, and
- counters and synergies that you have approved, in **Settings, Advanced, Check entries**, or
- counted matches. If your league publishes none, those of the top players are used, and the
  screen says so.

Without these it says so. It does not guess.

## 3. Profiles

A profile holds one player's heroes, playstyles and drafts. **Settings**, first line: **New
profile**, **Rename**, **Delete**. With two or more, a box at the top right of every page changes
from one to another. Deleting a profile deletes its roster
and drafts for good. Save a backup first if you may want them back. Backups and safety copies
made earlier still hold that profile.

## 4. Four pages, and the match

| Page | Holds |
|---|---|
| **Home** | The match, your last drafts, and what the advice rests on |
| **Heroes** | Your heroes with their gear, and **Update from Fribbels** |
| **Meta** | Who beats a hero, what others play, **Statistics** and **News** |
| **Settings** | A few lines, and **Advanced** |

A match is not a page. While it is on, it has the whole window. **Leave** at the top left (or
Alt+Left) goes back to Home and keeps what you entered.

### Home

**Ready to draft?** One gold button starts the match. The first time it asks what you play:
World Arena (RTA), Arena, Mock Battle or Practice. After that it starts what you played last;
the other three are the small buttons below it. If something is open, it says **Back to your
draft** (or attack, or round). On the other pages the same button is at the top right.

Below it, in one line: how many heroes are ready, your league and your playstyles. Tap one to
change it.

At most one reminder is shown, for example **How did your last draft end?** with **Won** and
**Lost**. The small x puts it away.

**Your last drafts** shows how they ended, both teams (a banned hero is grey with a stripe) and
the day. Tap one to open it in **My drafts**, or **All** for the whole list. There you set **Won**
or **Lost**, write a note, open a draft again to correct it, or delete it. If you play Arena or
Mock Battles, their last results stand below.

### Heroes

Your heroes as pictures, in groups by how ready they are. The number beside a group says how many;
a tap on its name folds it. Under each name stands the speed, or "No gear".

| Group | Meaning | Suggested? |
|---|---|---|
| Ready | Fully geared | Yes |
| Built | Usable, could be better | Only with **Also suggest Built heroes**, beside the group's name |
| In progress | Being geared | No |
| Planned | Not geared yet | No |
| Unavailable | You ticked **I can't use it right now** | No |
| Not owned | Shown only with **Add heroes** | No |

**Find.** The search takes a name, a nickname, initials, an element or a class, also together, for example
`fire knight`; `no gear` finds those who wear nothing. Beside it: element, class, **Speed at least**
and the order (fastest first, slowest first). They are remembered for each profile.

**One hero.** Tap it. One more tap sets how ready it is. Below: **Speed** (optional), **I can't use it
right now** (its readiness comes back when you take the tick away), the gear of your last import and what
it suggests, how others play the hero if the statistics have it, skills, build, sources and the whole
picture, and your **Nicknames** for it. **Counters and synergies** leads to the library. Esc closes it. Facts
that are missing are marked unknown.

**Many heroes.** **Choose several**, tap them (or **All** beside a group), then tap how ready they are. **More…** makes
them unavailable or takes them out. Or **Show as a list**: all heroes in rows, with every filter: also
rarity, use in RTA, readiness, **Speed … to …** and **Owned only**. There a tap on the **Speed** heading sorts;
a hero without gear shows its base speed, marked "no gear". Type a name, press Enter, then the first letter of
the readiness, and type the next name. **Pictures** leads back.

### Draft

From Home: **Start draft**. The large words say what to do now: YOUR PRE-BANS, THEIR PRE-BANS, WHO PICKS FIRST?, YOU PICK 2,
OPPONENT PICKS 2, BAN THIS, WHOM DID THEY BAN?, TEAM FORMATION. Gold is you, purple the opponent.
**Tap a picture and the hero is entered.** Then the next step comes by itself.

- **Your playstyles** are at the top left. Tick one or several; the menu stays open until you tap
  beside it. The suggestions are made for them, and the heading names them.
- **Your turn:** the large picture is the best choice, the small ones are for when it is taken.
  **?** says why. "General choice" means: nothing is on record for this very draft, so the overall
  results decide. "Put this one third": your third pick gets Ban Protection, so keep it for
  this hero.
- **Their turn:** the heroes met most often come first.
- **At any time:** type part of a name and press Enter, or narrow the list with element and class
  beside it. They stay set for this draft; the **x** beside them clears both. Large **Undo** takes
  back the last tap.
- **The two rows on top** say in a few words why a hero was taken or banned, as far as that is
  known. In a small window tap the hero to read it. The same tap lets you correct that step;
  **Cancel** leaves it as it is. "Looks like ..." beside THEM is how the opponent seems to want to
  win; tap it to see why.
- **After the bans** comes TEAM FORMATION: where to place your four, and how to play it.
  "Skill" means a skill's own words say so, "Habit" that it is only usual. Tap a line to see where
  it comes from. What is not known is left out; without any plan you are only asked Won or Lost.
- **Afterwards:** tap Won or Lost, then what fits, for example "Good ban" or "Good draft, I
  misplayed", and write a few words if you like. They are kept with the draft on this PC. Nothing
  learns from them.

By keys alone: arrow keys go to the pictures, Enter takes one, M or O answers who picks first, W or
L how it ended.

**Details** shows everything at once: both teams, filters, all reasons and figures, the league and
**My drafts**. **Live** leads back. A new draft begins in Live mode, a draft from **My drafts**
opens in Details, a finished one with its plan for the fight under **Fight**. Everything below holds
there; typing and the keys work in both.

Initials work too (`bbk` for Blood Blade Karin), and `ml` asks for the Light and Dark
versions (`ml ken`). Give a hero a name of your own with the button that appears when nothing is
found, or under **Settings, Advanced, Nicknames**.

On the opponent's turn the list begins with the heroes met often in your league, marked "Often
picked" or "Often pre-banned". That says how often they are met, not how strong they are.

| To | Do |
|---|---|
| Choose another match | Arrow keys, or click a hero |
| Take a step back or forward | Ctrl+Z, Ctrl+Y |
| Change an earlier step | Click its place in the team, then enter the right hero |
| Enter a hero who is not in the list | Type the whole name, then **Enter as typed**, or Ctrl+Enter |
| Leave out pre-bans | **Go to the picks** |
| Explain a suggestion | Ctrl+1 to Ctrl+5 |
| Enter a suggestion | Alt+1 to Alt+5 |
| Ask why (not) the marked hero | Ctrl+0, or right-click it |
| Close the words, or leave a change | Esc |

A step against a confirmed rule is refused, with the reason. Every step is saved at once.

The league on Home, the **League** box in Details and **Your league** under Statistics are one
setting.

If your league publishes no counted matches, those of the top players are used by themselves. To use
your league's alone, choose it under **Basis**.

The advice panel shows five suggestions with reasons and weaknesses, what the opponent threatens,
and what your team lacks. Heroes that are not Ready are never suggested.

**Won** or **Lost** ends a draft: **Start the next draft**, or **Leave**, and it is in **My
drafts**. To give up a draft in the middle, press **New draft**; it is kept too. There is one
draft at a time: starting one of another mode asks first.

### Practice

**Practice**, on Home, lets you try a draft, a hero or a playstyle without losing
points. It asks only who picks first (**I pick first**, **Opponent picks first**, **By chance**;
keys M, O, C). The app then takes the other side's pre-bans, picks and ban by itself, one after
the other. The suggestions for you are the real ones. **PRACTICE** stands at the top all the
time.

- The practice opponent is invented. It takes heroes as often as top players or your league take
  them, and bans one of yours that is often banned, never the one with Ban Protection. It is not
  a strong player. Without match figures it draws from the hero list and says so.
- **Undo** takes back your last step together with what the opponent did after it.
- At the end you see the plan for the fight, then **Again** or **Done**. It never asks won or
  lost. Nothing is saved, counted or listed in My drafts.
- A real draft you had begun is put aside and comes back with **Done** or **Stop**.
- With fewer than five Ready heroes it says how many are missing. You can go on; then all heroes
  you own are suggested, also those not Ready, and it says so.

### Mock Battle

For a room with friends. Choose the same **Battle Rules** and options as in the room; **Check in the room** marks what no
source settles. You can save a set of options under a name. **Start Round 1** opens the draft. After **Won** or **Lost** and
the next button, the page shows the score and who is gone, asks who picks first, and starts the next round. Heroes of the
**Lunatic Ban list** and earlier **Pre-bans** are greyed out in the draft and never suggested.

In **Draft Mode**, enter the three heroes the game offers; the page compares them. Your roster plays no part there.

During a round **Score and options** at the top leads to the page of the match. If an option was wrong, press **Change
the options** there; the draft goes on. **Not now** puts off a round without a step.

### Arena

For the Arena, where a Defense Team of four stands and you attack it with four.

1. **Who defends?** Tap a hero, then the place where it stands: Front, Top, Bottom or Back. Or type its name and press Enter: it
   goes to the next free place. Tap a placed hero to take it up; then tap another place to move it, or choose who stands there
   instead. **Undo** goes back one step. A new hero who is not in the hero data can be entered by name.
2. **Attack with these four.** From the first defender on you see a team of your **Ready** heroes at their places, each with one
   reason. The Arena is fought on Auto, so the team is chosen for that: whom they probably hit first, whom your team hits first, what
   is dangerous and who of yours has an answer, and who gets stronger when hit. **Bait** is a sturdy hero of yours who draws their
   first hits. All this goes by skills, elements and base stats, not by gear. Tap a line to see where it comes from. **Another
   team** shows up to two alternatives.
3. After the battle press **Won** or **Lost**. If you used somebody else, tap that hero first and choose the one you used. Then
   **Next defense**.

If you meet the same four again, wherever they stand, the app shows how your teams did against them, for example "you won 3 of 4 with this team", and
puts a team that won first. That is what happened, not a promise. If you had placed them by hand and now only type their names, they
stand as last time.

**What does the game's Attack Guide say?** Enter a team from the game's Attack Guide with its win rate and matches. It stays your
entry, with its date.

Once a week the page asks how many battles your own Defense Team won and lost. Press **Not this week** to leave it. Under
**My Defense Team** you can keep your four heroes at their places and see the weeks before.
**Suggest a defense** there shows up to three teams of your Ready heroes with their places. It goes by skills and elements, not
by results. Your own team stays until you press **Use this team**; afterwards each hero can still be changed.

Arena results are kept apart from your drafts and never change the advice for World Arena.

### Meta: what others play, and who beats a hero

**Who beats this hero?** Open **Meta**, type a name, press Enter. The arrow keys choose if several fit. Below the picture stand
three questions, each answered from up to three kinds of knowledge that are never added up:

| It says | That is |
|---|---|
| **From counted matches** | Results of top players' matches that chance does not explain. **Exact figures** shows them with their range |
| **Checked by us** | Counters and synergies the owner has approved. **Conditions** says when they hold |
| **What the skills say** | What one hero's skill text does about the other. **Words of the skills** shows the sentence |

Your own heroes come first, with a tick and **Ready**. Tap any hero to go on to it; Esc or Alt+Left goes back, Ctrl+F returns to
the search, and typing anywhere asks the next question. If the game changed a hero while the matches were counted, its page says so.

**The first view** shows who is picked most, who is banned most, and who is on the rise once there are figures at least a week
apart. The line below a hero is its true share: 25% fill a quarter. For a league, "banned" means after the pick: of heroes in
at least 5% of the picks, how often that happened. Nobody publishes a league's pre-bans; those of top players are counted.

The league at the top right is the one of Home. Counted matches between two heroes exist for top players only; the last line
of the page says so, with dates and source. Often picked does not mean strong.

### Statistics

**More about this**, or the second button under **Meta**: every hero, by season, by first pick and in several orders, the league
you aim for, how figures went over time, sets and artifacts worn, and **Beside another hero** for two heroes next to each other.

Two sources, never mixed: e7meta (about 1,100 top players, with numbers of matches) and Smilegate's official page (each league,
without numbers of matches). In a chart, the arrow keys show exact values.

**How fresh.** For counted matches the page says until which day they run. For Smilegate's figures
it shows the day and time Smilegate gives them; Smilegate names no time zone, so the time is shown
as published. **Looked at** is when this PC last asked, by its own clock.

### Library

**Our entries and their sources** on the page of a hero, or **What changed in our entries** on the first view. Counters, synergies
and teams that work, each with its reason, its limits, its sources and its history. Filters by trust and by your own heroes.

An entry counts only after you have approved it. **Settings, Advanced, Check entries** opens the
review, one entry at a time. **Check 3 entries** at a hero begins with that hero.

| Key | Does |
|---|---|
| A | Approve |
| R | Reject |
| L | Later |
| N, then Esc | Write a note |
| G | Seen working in the game |
| Z | Take back the last decision |

If a skill changes in the game, an entry that relies on it is marked **check again**.

### News

The publisher's notices from Steam, as far as they concern you: heroes of yours that changed,
other changed heroes, new heroes, new seasons and the Warfare Rules. Anything else stands there
by its title. **Open notice** opens it in your browser. The page works without a connection and
says when it was last looked at. The notices arrive with the hero data's daily update. A new
version of the app is named at the top.

### Update from Fribbels

Under **Heroes**. Reads the save file of the Fribbels Epic 7 Optimizer. Tried with one real, current file.

1. Press **Choose file…** and pick `autosave.json`, usually in
   `Documents\FribbelsOptimizerSaves`. The app never looks for it by itself.
2. The app asks **Take these heroes?** Readiness comes from the gear, empty speeds are filled.
3. Press **Yes, take them**, or **Change details** first.
4. **Undo this import…** takes the last import back.

**The next time** the button under Heroes is gold if the file you chose was saved again since. One tap reads it and
asks as before. The app looks at that one file only, and stores nothing before you say yes.

After each import, and later under **What changed**, the app says how many heroes are new, have
changed gear, speed or readiness, or are not in the file any more, and what it could not read.
Tap a line to see who. **Show the gear** lists the gear of every hero in the file, also of those the app does not know.
Each profile has its own import.

If you imported with 0.9, the app offers once to set readiness and speeds from the gear it
already holds. It asks first and can be undone.

No other program's file is read. More: [account import](account_import.md).

### Settings

| Line | For |
|---|---|
| Profile | A new one, its name, deleting it |
| Whether everything is up to date | **Look now**; **More** opens the details |
| Your last backup | **Save a backup**; **Restore** also opens the safety copies |
| Startup guide | Going through it again; which edition this is |
| What is new | The [patch notes](#patch-notes) of every version |
| Movement | Like Windows, On or Off |
| Something wrong, or an idea? | **Report a Bug** |
| Ask me after a draft | **On**: the app asks why you went your own way, and what decided the battle. Off at first, on in the tester version |

**Advanced** holds what is seldom needed. Tap a line to open it.

| Under Advanced | For |
|---|---|
| Updates | Each kind of data with its sources and dates, older data, a data pack, new versions of the app, the two-week trial, what the updates did |
| Display | The room between things (Normal, Less) and restoring the defaults |
| Nicknames | Your own names for heroes |
| Check entries | The review of counters and synergies |
| Your own pictures | Using your pictures of heroes |
| Signed files | Opening knowledge the owner has signed |
| Edition | Normal, or the version for testers |
| Access key | Only once keys are set up |
| About | Version, changes, sources, draft rules, privacy, known gaps |

## 5. Keyboard

Every control can be reached with Tab and Shift+Tab. Space presses a button and ticks a box. On
Home, Enter starts the match. Alt+Left leaves it.
Arrow keys move in lists and tables. The keys of each screen are listed above.

## 6. Updates

The app keeps hero data and statistics current by itself. It checks when it starts and every six
hours while open. Each source is asked once a day. Only while Smilegate's time is seen to move
during the day is it asked again, at most four times a day; after three looks with the same time,
once a day again. New data never comes into a running draft.

In **Settings, Advanced, Updates** you can see how old each kind of data is, press **Check for updates**,
go back to the version before, or switch automatic updates off. Draft rules, counters and
synergies come with the app and change only after the owner's review.

**New versions of the app.** In **Settings, Advanced, Updates, New versions of the app** choose the folder in
which the owner puts new versions, for example one shared in your household, or a USB stick. The app
looks there when it starts, only reads, and never shows anything during a draft. If there is a newer
version signed by the owner, a strip appears above the four pages:

- **Update now** copies the installer, saves a safety copy of your data, closes the app, installs
  and opens the app again. If a step fails, your version goes on working and the strip says why.
- **Later** hides it until the next start. **Look now** in the settings brings it back.

### Patch notes
At the first start of a newer version the app shows once, over the whole window, what has changed: **New**, **Fixed** and **Better**.
Whoever left out some versions sees the newest first and the others below it; tap one to fold it. **Let's go**, Enter or Esc closes them, the arrow
keys scroll. They never cover a running draft: then they come the next time Home is in view without one. A new installation shows none.
**Settings, What is new** opens the notes of every version since 0.9.0; the last line of **About** does, too.

### If you name no folder
Without a folder the app never asks. Until the owner has set up signing, the settings say so and
nothing is looked for.

**Data pack.** To bring hero data to another PC of your household, see
[hero import](hero_import.md). On that PC press **Import a data pack**.

## 7. Backup and restore

In **Settings**, the line about your last backup.

### Save

Press **Save a backup** and choose where. Choose somewhere off this PC, such as a USB stick.
The app reads the file back and checks it before it gives it its name. Then it lists what is in
it.

In the file: all profiles, rosters, readiness, speeds, playstyles, drafts with results, notes
and feedback, Arena results, settings, imported gear and your reviews of counters and synergies.

Never in the file: your access key, hero data, pictures, statistics or logs. A new PC collects
those itself.

The file is not encrypted. It holds your profile names and notes.

### Restore

1. Press **Restore**, then **Choose a backup file…**. The app checks the whole file.
2. It shows what the file holds and what is on this PC now. Nothing has changed yet.
3. Choose one:
   - **Add its profiles beside mine.** Nothing here is changed. A name that is taken gets
     "(restored)". Reviews are taken only if you have none here.
   - **Replace everything here.** Profiles, rosters, drafts, settings and imported gear become
     those of the file. Reviews are replaced only if the file holds some.
4. Press **Restore**. A restore happens completely or not at all.

Before each restore, and before it updates itself, the app saves a **safety copy** of what was there. To undo a restore, press
**Safety copies…**, choose the newest one and restore it with **Replace everything here**. The
ten newest of each kind are kept, in `%LOCALAPPDATA%\DraftIqE7\safety_copies`.

You can also choose a plain database copy, such as `user.db.v3.bak`, or the file made by **Save
my profiles** when a key is refused. These hold no reviews. A backup from an older version of the
app is upgraded. One from a newer version is refused: update the app first.

### Move to another PC

1. Save a backup on the old PC.
2. Start the app on the new PC and collect the hero data.
3. Restore the file there with **Replace everything here**.
4. A new PC needs its own access key.

## 8. Your own pictures

**Settings, Advanced, Your own pictures, Choose a picture folder…**

Name each file after the hero, by game code or by name.

| File name | Picture |
|---|---|
| `c1144.png` or `Abigail.png` | Large portrait |
| `c1144_s.png` or `Abigail_icon.png` | Small picture |

PNG, JPG or WebP, up to 5 MB each. Folders inside the chosen folder are read too. The app keeps
its own copy, so you may move your folder afterwards. It lists names that match no hero.
**Remove my pictures** brings back the collected ones. Your pictures are not in backups.

## 9. Signed files

The owner can sign a file of counters and synergies with the key maker (channel `knowledge`).
**Settings, Advanced, Signed files** opens it. The app checks the signature, the channel and the number. A
file that is not newer than the one in use is refused. Where the app's own entries are newer than
the signed file, the app's own are used.

Until the owner has set up signing, the app says so and opens nothing.

Signed files of **draft rules** cannot be opened. Every saved draft keeps the rules it was made
with. A rules file that only one PC has would make its drafts unreadable after a restore
elsewhere. Rules therefore come with the app.

## 10. Access keys

The owner decides who can use the app. **Until the owner has set this up, the app asks for
nothing.**

Once it is set up:

1. On a new PC the app shows an **installation code**. Send it to the owner.
2. The owner sends back a key. Paste it, or press **Open a file…**, then **Use this key**.

A key works only on that PC. It may have an end date. If a key is refused, the app says why. You
can still **Save my profiles** and make a problem report. Your profiles are never locked away or
deleted. More: [access keys](access_keys.md).

## 11. Privacy

Everything you enter stays on your PC. There is no account and no tracking. Nothing is sent. The
app uses the internet only to fetch hero data, pictures and statistics. Those sources see your
internet address, like any website.

## 12. Report a Bug

Press **Report a Bug**: the small warning sign at the top right of every page and match, or the
line in Settings. For an earlier draft: open your drafts from Home, choose it, press **Report this
draft**.

1. Say whether something is wrong, or you have a question or a wish. A few words are enough.
2. Choose the draft it is about. The one on the screen is chosen already.
3. **Next: read it** shows everything that will be in the file. **Take this out** removes a part.
4. **Save the file** makes one ZIP file, for example `DRAFTIQ report 2026-12-26 0915.zip`. The save
   window begins on your desktop. **Show the file** opens the folder it is in.

The app sends nothing: you hand the file on yourself. It holds what you wrote; version, Windows and
how old the data is; the draft with every step, what the app suggested at each of yours and why, and
the plan for the fight; your heroes with readiness and Speed; the notes of the app; a picture if you
chose one. Your note about a draft is not in it.

Names of the PC, its user and your profiles, e-mail addresses, keys and long numbers are replaced,
but not everything can be recognised, and **nothing in a picture is**: look at it before you pass the
file on.

**Go your own way.** The suggestions are not good enough yet. With **Settings, Ask me after a draft** the app
asks for your reasons: a small **Why?** after a pick or ban that was not suggested first, and a few short questions
after **Won** or **Lost**. Everything can be skipped, **Enough for today** ends it, and **My drafts, Questions** brings it back.
**Send my drafts and answers** on Home makes one file of all drafts since the last one. Answers change nothing in the
advice by themselves.

What was suggested is kept for your last 20 drafts, in the folder `shown` of your data, and goes when
you delete the draft. It is not part of a backup. For other drafts the app works it out again with
today's data, and the file says so. After a crash, the next start tells you.

## 13. Troubleshooting

| Problem | What to do |
|---|---|
| "DRAFTIQᴱ⁷ is already open" | Look for its window. If there is none, restart the PC |
| Something of before is not where it was | See [the four pages](#4-four-pages-and-the-match): nothing was taken away but **Helpful**, **Not helpful** and **Redo** as a button (Ctrl+Y still does it) |
| No heroes in the list | Collect hero data, or import a data pack |
| Collecting fails | Check the internet and free space, then press the button again. It goes on where it was |
| "The newest hero data was refused" | The version before is in use. Try **Check for updates** later |
| A new hero is missing | Press **Check for updates**. In a draft, type the whole name and press Ctrl+Enter |
| A picture is an empty frame | It could not be read. The app tries again at a later check |
| No suggestions | See [why there may be none](#why-there-may-be-no-suggestions-yet) |
| A hero of yours is not suggested | Check that it is Ready, and not unavailable, banned or picked |
| "Your change was not saved" | Close programs that may use the data folder, such as a cleaner or sync tool |
| The app cannot start | Press **Save** in the message to make a report. Your data is not deleted |
| "Has to be upgraded … no safety copy" | Free some disk space and start again. Nothing was changed |
| A backup is refused | The message says why. A damaged file cannot be repaired: use another backup |
| "A restore was cut off" | The app has completed or undone it. Look at your profiles |
| The app says a version was not installed | The reason follows. Try **Update now** again, or run the installer yourself |
| Something looks wrong after a restore | Restore the newest safety copy with **Replace everything here** |

## 14. Known gaps

- Heroes banned for a season are not known, so the app does not block them.
- The opponent's speeds are never known. Your own speed does not count in the advice.
- Counters and synergies count only after your review. Many heroes have none.
- Statistics show what others play, not what beats what. League figures have no number of
  matches.
- Artifacts, sets and Support Heroes are not part of the advice.
- Draft rules are confirmed for ranked World Arena only.
- The app treats a hero and its Specialty Change version as two heroes.
- The Fribbels import has not been tried with a real, current file.
- Improved skill texts after the third awakening are not collected.
- The installer has been tried on Windows 11 only, not yet on Windows 10.
- Smilegate says that programs it has not approved may be considered unauthorized. The app never
  touches the game, but using any companion program is your own decision.
