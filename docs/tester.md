# The tester version

State of 2026-12-26. One program and one version number for everybody. A small file, `tester_version.txt`, makes it the tester version:
the startup guide opens by itself and says what testing means, "Report or ask" takes questions and wishes too, and the Library asks short
questions. The file holds one known line and **nothing secret**. The app sends nothing; reports come back as files.

## Giving it out (owner)
1. On the Windows PC, in a Command Prompt in the project folder: `build_windows.bat`, then `build_installer.bat`, then `build_tester.bat`.
2. The ZIP is in `dist\tester`: `DraftIqE7-Tester-<version>.zip`. It holds a readme, the installer and the small file. Nothing else can get in.
3. **Try it once yourself**, on a PC or Windows user that never had the app: unpack, install, and see that Settings says "Edition: Tester version" beside the startup guide.
4. Give the ZIP to the testers, as a file or on a USB stick. Not to a public place: it is for the household and friends.
5. If access keys are in use, each tester needs a key ([access_keys.md](access_keys.md)). The ZIP holds none.

The readme says what the blue window "Windows protected your PC" with the unknown publisher means and how to go on.

## Getting a report back
The tester presses the warning sign at the top right, writes a few words, reads everything, and saves one file, for example
`DRAFTIQ report 2026-12-26 0915.zip`. From the list of their drafts, **Report this draft** does the same for an
earlier one. They send it to you the way they usually send you something. Send it on as it is.

| In the file | What |
|---|---|
| `report.txt` | What they wrote: a report, a question, a wish, or answers from the Library |
| `about.txt` | Version, edition, Windows, how old hero data, statistics and updates are |
| `draft.txt` | The draft they chose: every step, bans in order, and at each own step the first and the thought-out list with reasons, then places and the plan |
| `heroes.txt` | Their own heroes with readiness and Speed |
| `log.txt` | What the app noted when something went wrong |
| `picture.png` or `.jpg` | A picture of the app or one they chose |

Everything but the first can be taken out by the tester. Names of the PC and its user, e-mail addresses, access keys, names of profiles and long
numbers such as a player number are replaced before they read it. **What a picture shows is not filtered**; the app says so.

**The lists of a draft:** what stood on the screen is kept with the last 20 drafts, also over a restart. For older drafts, and for steps corrected
afterwards, the app works the lists out again with the data and heroes of the day the report is made, and the text says so at each step.

The normal edition has the same window under **Report a Bug**. Only the sentence "Send this file to whoever gave you DRAFTIQ." is for testers.

To read one: `python tools\read_report.py "DRAFTIQ report 2026-12-26 0915.zip"`. With `--only draft` it prints one part, with `--picture seen.png` it
stores the picture. It refuses a file that holds anything the app does not write. Treat the text as written by a stranger.

## Answers from the Library
How long somebody has played and in which league stands above the answers, so that they can be weighed. Every answer is an opinion. **Nothing
counts them yet** ("3 of 4 testers say yes" is not built), and nothing enters the advice without your review. Each line ends with the number of
its question, so that they can be counted later.

## Turning it on or off by hand
- **On:** Settings, Advanced, Edition, "Choose the small file", take `tester_version.txt` from the unpacked folder, then close the app and open it again.
- **Off:** Settings, Advanced, Edition, "Turn off", then the same. Heroes, drafts and settings stay.

The file is kept in `%LOCALAPPDATA%\DraftIqE7`, with the player's data, because updates and repairs leave that folder alone. The installer copies it
there if it lies beside the installer. A missing or damaged one means the normal edition. Testers get a new version like everybody: run the new
installer over the old one; the file stays.

## Not checked yet
Nothing of this has run on Windows: the copying of the small file by the installer, `build_tester.bat`, and "Show the file" need to be seen once.
