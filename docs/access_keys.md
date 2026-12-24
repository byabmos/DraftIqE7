# Access keys (M13A)

Only the owner decides who can use the app. This is a small, offline solution for a few
household PCs, not a licensing service.

**State:** the check in the app and the key maker are built and tested automatically.
**Access keys are not set up yet:** no real key pair exists, and only the owner can make
one. Until the owner puts a public key into the app, it starts normally and asks for
nothing. Neither program has been tried on Windows yet.

## Two separate programs

| | Key maker | DRAFTIQᴱ⁷ |
|---|---|---|
| Who has it | Only the owner, on one PC | Every authorised PC |
| Holds | The private key, encrypted with a passphrase | Only the public key |
| Can | Make and revoke keys, list those made | Check a key |
| Built by | `keymaker\build_keymaker.bat` | `build_windows.bat`, which never includes it |

An automated test (`tests/test_access_build.py`) fails if the app's source or build script
contains the key maker, a private key or code that signs. The private key is never in the
repository, the installer or a report.

## For the owner, step by step

### 1. Create the key pair, once
1. Run `keymaker\build_keymaker.bat`. The program is then in
   `keymaker\dist\DraftIqE7KeyMaker`. Keep that folder on your own PC.
2. Start it and choose a passphrase of at least 12 characters, for example five random
   words. Write it down. Nobody can recover it.
3. Open **App and backup**, then **Save a backup…**, and choose a USB stick. Keep it apart
   from the passphrase. The key maker reminds you whenever something new is not in a backup.

### 2. Put the public key into the app
1. In **App and backup** choose **Put into the project folder…** and pick the project folder.
   This fills in two files in `src\draftiqe7\access`: `public_keys.json` and
   `revoked_keys.json`. Neither is secret, and both may be committed.
2. Run `build_windows.bat`. This version and all later ones ask for a key.

### 3. Give someone access
1. On the new PC the app shows an **installation code**. Have it sent to you.
2. In **Make a key** enter the code and a name, and an end date if you want one. **An end date
   depends on the clock of that PC:** if its clock is once set past the end date by mistake,
   the key has ended for good. Set the clock right and make a new key for the same code.
3. Send the key back as text or as a file. It is entered once.

### 4. Take access away
1. In **Keys made** choose the key, then **Revoke…**. This revokes every key made so far for
   that installation. You can make a new one for it later.
2. Bring the list of revoked keys to that PC, in one of two ways:
   - **Save the list of revoked keys…**, and open the file there with **Access key**,
     **Open a file…**
   - **Put into the project folder…**, build, and install the new version there.
3. The key stops working at the next start of the app. Save a new backup.

**Limit:** a PC that never receives the list goes on working. Where you want to be certain,
give keys an end date.

### 5. If something is lost or copied

| What happened | What to do |
|---|---|
| New PC, or the old one broke | Start the key maker on the new one, **Use a backup…** |
| The key maker's files are damaged | Close it and copy both files of the backup into `%LOCALAPPDATA%\DraftIqE7KeyMaker` |
| The app says that a PC's list of revoked keys is damaged | Save the newest list and open it there. Until then that PC does not know which keys are revoked |
| The app says that its installation code was lost or damaged | Make a new key for the new code it shows |
| The app says that its checking part cannot be loaded | Install the app again there. The key stays valid |
| Passphrase forgotten | **Replace the key pair…** on the first page. Keys given out can go on working: leave the tick in **App and backup**. Then do step 2 again |
| Private key copied, or passphrase known to someone | **Replace…**, step 2 with the tick, install everywhere, give everyone a new key, then step 2 again **without** the tick. Until then, whoever has the old private key can still make keys |
| PC and every backup lost | Create a new key pair, do step 2, install everywhere and give everyone a new key. Installed versions go on working with their old keys until then |

Keys made with a new pair need a version of the app that has its public key. After an old
backup was used, look through **Keys made**: what was made or revoked after the backup is not
in it. Revoke those keys again if you still can, or replace the pair.

## How it works
- **Installation code:** 80 random bits, made on the PC. It says nothing about the PC or its
  user. Mistyped codes are recognised. A new Windows installation needs a new key. If the
  file with the code is lost or damaged, the code is taken from the kept key, if the owner's
  signature on that is good. Otherwise there is a new code, the app says why, and the damaged
  file stays as `installation.damaged.txt`.
- **Key:** the name, the code, the day it was made, the end date and a number, signed with
  Ed25519 from the `cryptography` library. Anyone who has the key can read the name in it.
- **Private key:** encrypted with the passphrase (Scrypt, then Fernet, from the same library).
- **The app** checks signature, code, revocation list and end date, without the internet. It
  keeps its files in the folder `access` of the user data folder and logs only the result,
  never the code, the key or the name.
- **A refused key** is explained: made for another installation, changed, ended, revoked or
  incomplete. Saving a copy of all profiles, a problem report and entering another key still
  work. Profiles are never encrypted, locked, changed or deleted.
- **Two public keys** at most, so that a new pair can be introduced while old keys still work.
- **The list of revoked keys** holds key numbers only. Its own number always rises, and an
  older list never replaces a newer one. A damaged list is not used and does not stop the
  app, but the app says so until it gets a good one. The damaged file is then kept as
  `revoked.damaged.json`.
- **The clock:** the app remembers the latest day on which it was used with a key that has an
  end date. Setting the clock back does not bring an ended key back. A clock wrongly set
  *forward* past the end date also ends the key. The app then says to set the clock right first
  and to ask for a new key. Keys without an
  end date never look at the clock.

## Signed files for rules and knowledge
`draftiqe7.access.signed.read_signed(data, channel, newer_than=number)` returns the content of
a file the owner has signed, or refuses it with a reason. The signature covers a channel, such
as `rules`, and a rising number, so that signed rules never pass as knowledge and an older file
never replaces a newer one. The owner makes such a file with **Sign a file…**. Without a public
key in the app every signed file is refused. The app opens signed knowledge (channel `knowledge`) under Settings, Signed files; rules are not opened
this way.

## Signed notices of new versions
**App and backup**, **Prepare an update…** puts an installer and a signed notice into the update
folder ([installation](installation.md#the-app-updates-itself-t24)). The notice has a channel of its
own, `app-update`, which **Sign a file…** refuses, so nothing else can pass for it. It is checked
with the same public key as the access keys: there is no way to have one without the other. After
the pair was replaced, a PC accepts notices of the new pair only from the first version that holds
the new public key. **Whoever has the private key and can write to the update folder can install a
program on every PC that looks there**, so after a copied private key also install by hand once.

## What it does not do
- It cannot stop a skilled person from altering the program or the files on their own PC. For
  example, copying the folder `access` of the user data, or the key file in it, to another PC
  takes the access along, and deleting the list of revoked keys forgets it until the next one. That is
  true of every program checked on the user's own PC without spying on its hardware.
- It does not protect files. That is why other people's data and artwork are never inside
  the program or the installer ([data policy](data_sources.md)).

## Build notes
- `cryptography` is the only new dependency of the app. PyInstaller finds it by itself, with
  the hooks it already installs. No extra option is needed.
- The library is loaded only when `public_keys.json` holds a key. If it cannot be loaded, an app
  without keys starts as usual. With keys it says so, and saving the profiles and a problem
  report still work.
- The two files in `src\draftiqe7\access` must be passed with `--add-data`, like the other data
  files; `tests/test_packaging.py` checks it.
- Size on Windows, from the published packages of 51.0.1: about 11 MB on the disk and 4 MB
  in a compressed installer.
- The library itself could sign as well. What the app must not contain is the private key and
  code that uses one, and that is what the test checks.
