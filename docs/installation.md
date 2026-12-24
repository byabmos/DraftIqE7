# Installing DRAFTIQᴱ⁷ (M13)

State of 2026-12-24. The installer script and the build scripts are written and their parts are
tested on Linux. **Nothing on this page has been run on Windows yet**: building, compiling the
installer, installing, updating and uninstalling still need the checks at the end.

## For the player

**Needs:** Windows 11, or Windows 10 version 1809 or newer, 64-bit. About 500 MB free for the
program, and 400 MB for the hero data and your own data. No administrator rights, no Python,
no Java, nothing else to install.

1. Start `DraftIqE7-Setup-<version>.exe`. Windows may warn that the publisher is unknown,
   because the program is not signed: choose **More info**, then **Run anyway**, but only for
   a file you got from the owner.
2. Follow the steps. A desktop icon is offered and is off unless you tick it.
3. Start the app from the Start menu. On the first start it offers to collect the hero data.

**Updating:** run the newer installer over the old one. Close the app first. Your profiles,
rosters, drafts, settings and access key stay.

**Uninstalling:** Windows Settings, Apps, DRAFTIQᴱ⁷, Uninstall. You are asked whether to delete
your saved data too. The answer is **No** unless you choose Yes.

| What | Where |
|---|---|
| Program | `%LOCALAPPDATA%\Programs\DraftIqE7` |
| Your data | `%LOCALAPPDATA%\DraftIqE7` |

| Message | What to do |
|---|---|
| DRAFTIQᴱ⁷ is still open | Close its window, then choose Retry |
| Not enough free space | Free the space named, then start the installer again |
| Needs Windows 11, or Windows 10 version 1809 | Run Windows Update |
| A newer version is installed | Keep it, unless the owner asked you to go back |
| Anything else | Run the installer again with `/LOG=install.log` and give the owner that file |

The installer contains no hero data, pictures, statistics or keys and downloads nothing.

## For the owner: making the installer

On a Windows 10 or 11 x64 PC with Python 3.11 or newer and
[Inno Setup](https://jrsoftware.org/isdl.php) 6.3 or newer (it can be installed for one user).
Our scripts never download Inno Setup. In a Command Prompt, in the repository folder:

```bat
build_windows.bat
build_installer.bat
```

If Inno Setup is somewhere unusual: `build_installer.bat "D:\Tools\Inno Setup 6"`.

`build_windows.bat` runs the tests, builds `dist\DraftIqE7`, removes the parts of Qt the app
does not use (`installer/prune.py`), starts the built program with `--self-check` to draw every
screen on an empty temporary folder (the outcome is in `build\release\self_check.txt`), and
lists every file with `tools/check_package.py`. It stops if any step fails. If Windows shows an
error box during the self-check, a part of Qt is missing: close the box and report its text.

`build_installer.bat` checks the program again and writes
`dist\installer\DraftIqE7-Setup-<version>.exe`.

**Version:** `__version__` and `__date__` in `src/draftiqe7/__init__.py`. The program file's
Windows details and the installer take them from there. Raise both for every installer you
hand out. `pyproject.toml` must say the same; a test checks it.

## Checks on Windows (release criteria 10 and 13)

Silent commands, from the repository folder (use the real version number):

```bat
start /wait "" dist\installer\DraftIqE7-Setup-0.9.1.exe /VERYSILENT /SUPPRESSMSGBOXES /LOG=build\release\install.log
echo %errorlevel%
start /wait "" "%LOCALAPPDATA%\Programs\DraftIqE7\DraftIqE7.exe" --self-check "%TEMP%\draftiq-check.txt"
type "%TEMP%\draftiq-check.txt"
start /wait "" "%LOCALAPPDATA%\Programs\DraftIqE7\unins000.exe" /VERYSILENT /SUPPRESSMSGBOXES
```

A silent run answers every question with its safe answer: it does not install over a running
app, does not go back to an older version and keeps the saved data.

| # | By hand | Expected |
|---|---|---|
| 1 | Install as a user without administrator rights, on Windows 11 and on Windows 10 | No prompt for a password; Start menu entry; entry with version under Settings, Apps |
| 2 | Make a profile with heroes. Run a newer installer (raise the version) | Profile unchanged; new version shown under Apps |
| 3 | Run the installer, then the uninstaller, while the app is open | Both say it is open and change nothing. **This relies on Qt's lock file and must be seen once** |
| 4 | Uninstall, answer No; install again | Profile is back |
| 5 | Uninstall, answer Yes | Both folders above are gone |
| 6 | Run an older installer over a newer version | Asks first; No is preselected |
| 7 | A PC that never had development tools, network off | Installs and starts |
| 8 | Start the installed app; look at the file's Properties, Details | Product name and version are right |

## What it costs on a small PC

`tools/measure.py` makes 394 invented heroes with 147 MB of pictures, then times the start,
every screen and a whole draft. Run on 2026-12-24 on a Linux build machine limited to 2 cores
and low priority, from source, offscreen, without statistics:

| Measure | Result (three runs) |
|---|---|
| Start to first screen, files already cached | 1.1 to 1.3 s |
| Memory after start | 143 MB |
| Memory after opening every screen | about 170 MB |
| Most memory during a whole draft | about 203 MB |
| Entering a hero until the advice shows | median 42 to 45 ms, slowest 58 ms |

The cores were not slow ones, so an old dual-core PC will take longer: these are not figures
for such a PC. Measure there, and on Windows:

```bat
start /wait /b /low /affinity 3 .venv\Scripts\python.exe tools\measure.py
```

The three biggest costs:

1. **Building the main window**, about 0.6 s of the start. Half of it is the roster screen,
   which decodes and checks all 394 small pictures before the window appears.
2. **Large portraits during a draft**: about 25 ms each, off the screen's thread, and about
   30 MB of memory for the ones kept.
3. **Loading Python and Qt**: about 0.4 s and 70 MB. This is the price of the tools used.

## Known limits

- The program is not signed, so Windows may warn.
- If an update is interrupted while copying, the program may not start; run the installer
  again. Saved data is not involved.
- Uninstalling looks at the default data folder only, not one set with `DRAFTIQE7_DATA_DIR`,
  and not the folder of the app's former name.
- Deleting the saved data deletes the access key; the owner then has to make a new one.
- The content check knows the kinds of file that must not be there. It cannot recognise
  third-party text typed into one of the app's own files: the other tests and the review do.

## Opening the installer again (owner, 2026-12-24)

| What is installed | What the installer does |
|---|---|
| Nothing | Installs |
| An older version | Recognises it and shows one page with **Update**. Same folder, no second installation, everything saved stays |
| The same version | Asks: **Repair**, **Uninstall** or Cancel |
| A newer version | Warns and changes nothing unless told to |

Uninstalling asks whether the saved data goes too; the answer given beforehand is No. Nothing else has to be
installed first: Python, Qt and everything the app needs are inside, and nothing is searched or downloaded
online. Only the game data comes from the internet, inside the app.

Tried on Windows 11 with separate test installers: 0.9.1 over 0.9.0 went into the same folder, left one entry
in the Windows settings, removed files of the old version, and passed the self-check.
