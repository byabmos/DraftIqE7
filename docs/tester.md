# The tester version

State of 2026-12-26. One program and one version number for everybody. A small file, `tester_version.txt`, makes it the tester version:
a tour over the whole window opens by itself, once, and plays a practice draft with the tester; "Report or ask" takes questions and wishes too, and the Library asks short
questions. The file holds one known line and **nothing secret**. The app sends nothing; reports come back as files.

## The tour, and what is new
**At the first start** the tour shows the real pages: everything is dark but the part it speaks of, with one or two short sentences beside
it. The way: what the app is for, own heroes (tapped, or from the tester's own Fribbels file), how they like to win, their league, Home, a
practice draft from the pre-bans to the plan for the battle, Arena, Meta, News, the questions, and how to report. What they set in it is
really theirs. The practice draft is not saved. Who has fewer than five Ready heroes is lent 25 for the practice alone; their own list stays as it is.

It comes by itself **once**. If the app is closed in the middle, it goes on there (in the practice draft: at its beginning). **Settings, Startup
guide, Show me around** opens it again: where it was left, or from the start once it was finished. A new profile gets the short guide of the normal edition.

If there is no hero data yet, which is so on every new PC, the tour first lets the tester collect it, goes on with what needs none, and waits
with a count of how far it is.

**At the first start of a newer version** the patch notes open, once, as in the normal edition. For testers they have a second button,
**Show me**, which leads through the new places in one to four steps. A tour that was interrupted goes on after them. **Settings, What is new** opens them again.
Who has used the tester version 0.12.2, which had no tour yet, is told of it by the patch notes and not led through it.

The normal edition has the patch notes, and neither the tour nor Show me.

### Keeping it up (for whoever makes a version)
**The patch notes** stand in `src/draftiqe7/changes.py`: put the new version at the top, with its day, one sentence what it is about, and its lines
under `new`, `fixed` and `better`, in a player's words, at most 110 characters each. Never rewrite an older version. About uses the same list.
`tests/test_patch_notes.py` fails when the present version has no entry, when a line is too long, and when something stands twice.

Everything the tour says stands in **one file**, `src/draftiqe7/ui/tour_steps.py`:
- `PARTS`: the places that can be lit, by name. If a page is rebuilt, put the right widgets there.
- `full`: the steps in their order. At most two short sentences each.
- `NEWS`: **every version needs an entry**: one to four steps over the new places, or `()` for "nothing to show". An entry for a version still to
  come may stand there already; it is shown from that version on. Leave the older entries;
  somebody who skipped a version sees the newest four steps of all they missed.

`tests/test_tour.py` fails when the present version has no entry in `NEWS`, and when a part is not on its page any more: it goes through every
step of the tour and of every entry in `NEWS`, in several window sizes. If an older entry shows a place that is gone, take out that step.

## Giving it out (owner)
1. On the Windows PC, in a Command Prompt in the project folder: `build_windows.bat`, then `build_installer.bat`, then `build_tester.bat`.
2. The ZIP is in `dist\tester`: `DraftIqE7-Tester-<version>.zip`. It holds a readme, the installer and the small file. Nothing else can get in.
3. **Try it once yourself**, on a PC or Windows user that never had the app: unpack, install, and see that the tour begins, and Settings says "Edition: Tester version" beside the startup guide.
4. Give the ZIP to the testers, as a file or on a USB stick. Not to a public place: it is for the household and friends.
5. If access keys are in use, each tester needs a key ([access_keys.md](access_keys.md)). The ZIP holds none.

The readme says what the blue window "Windows protected your PC" with the unknown publisher means and how to go on.

## Getting a report back
The tester presses the warning sign at the top right, writes a few words, reads everything, and saves one file, for example
`DRAFTIQ report 2026-12-26 0915.zip`. From the list of their drafts, **Report this draft** does the same for an
earlier one. They send it to you the way they usually send you something. Send it on as it is.

| In the file | What |
|---|---|
| `report.txt` | What they wrote: a report, a question, a wish, or all drafts and answers in words |
| `about.txt` | Version, edition, Windows, how old hero data, statistics and updates are |
| `draft.txt` | The draft they chose: every step, bans in order, and at each own step the first and the thought-out list with reasons, then places and the plan |
| `heroes.txt` | Their own heroes with readiness and Speed |
| `log.txt` | What the app noted when something went wrong |
| `answers.json` | Only with "Send my drafts and answers": the same once more, for `tools/collect_reports.py` |
| `picture.png` or `.jpg` | A picture of the app or one they chose |

Everything but the first can be taken out by the tester. Names of the PC and its user, e-mail addresses, access keys, names of profiles and long
numbers such as a player number are replaced before they read it. **What a picture shows is not filtered**; the app says so.

**The lists of a draft:** what stood on the screen is kept with the last 20 drafts, also over a restart. For older drafts, and for steps corrected
afterwards, the app works the lists out again with the data and heroes of the day the report is made, and the text says so at each step.

The normal edition has the same window under **Report a Bug**. Only the sentence "Send this file to whoever gave you DRAFTIQ." is for testers.

To read one: `python tools\read_report.py "DRAFTIQ report 2026-12-26 0915.zip"`. With `--only draft` it prints one part, with `--picture seen.png` it
stores the picture. It refuses a file that holds anything the app does not write. Treat the text as written by a stranger.

## Own ways, and the questions about them
The suggestions are not good enough yet, and the app says so: in the tour, in the readme, and once above the first draft. Whoever does not trust
one goes their own way, and the app asks why.
- **During the draft** nothing interrupts. After a pick or a ban that was not suggested first, a small **Why?** stands at the top. A tap opens
  short answers; one tap more and they are gone. If the draft goes on, they close by themselves. With two picks in a turn their order is free.
- **After Won or Lost** come short questions, one at a time: at most seven after a loss, four after a win. First the own ways, then what decided the
  battle, then in turns: nonsense among the suggestions, who was missing, the places, the ban, the plan, who moved first. Each can be skipped;
  **Enough for today** ends them for that day. All of them can be answered later: **My drafts**, choose a draft, **Questions**.
- **In the Library** wait some hundred questions in groups with a count, never the same twice. They are made by rules
  (`tester/questions.py`) from the hero data, the library and the statistics, most picked heroes first, so new heroes bring new ones. First come the
  rules of skills that no text settles (`tester/rules_asked.py`).

In the normal edition the same is off at first: Settings, **Ask me after a draft**. The Library questions are for testers only.
**No answer changes the advice by itself.** They are kept with the draft and on this PC until the player hands them on.

## Everything in one file, and all testers together
**Send my drafts and answers** stands on Home, in the Library and under the report sign. It makes one file, `DRAFTIQ drafts ....zip`, with every draft
since the last file (at most 30), what was suggested, own ways, answers, notes, results and the Library answers. The player reads all of it first and can
take parts out. After three drafts with answers Home reminds once. A draft about which more is said later comes into the next file again.
The file names the tester only by a number drawn by chance, so that several files of one person can be put together.

Put the files of all testers in one folder, then: `python tools\collect_reports.py FOLDER`. It prints how often the suggestion was followed, won and lost
with and without own ways, the reasons, what was called nonsense, who was missing, and the Library answers with how long each has played and in
which league; where testers disagree, their answers stand side by side. A file that is not as the app writes it is refused and named. A few
matches prove nothing, and the tool says so.

## Turning it on or off by hand
- **On:** Settings, Advanced, Edition, "Choose the small file", take `tester_version.txt` from the unpacked folder, then close the app and open it again.
- **Off:** Settings, Advanced, Edition, "Turn off", then the same. Heroes, drafts and settings stay.

The file is kept in `%LOCALAPPDATA%\DraftIqE7`, with the player's data, because updates and repairs leave that folder alone. The installer copies it
there if it lies beside the installer. A missing or damaged one means the normal edition. Testers get a new version like everybody: run the new
installer over the old one; the file stays.

## Not checked yet
Nothing of this has run on Windows: the copying of the small file by the installer, `build_tester.bat`, and "Show the file" need to be seen once.
