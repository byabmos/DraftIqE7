# The app updates itself (T24, requirement Q11)
Worktree wt/m13a, branch work/m13a (first bring it to the development head).
The owner wants to open the app, be told of a new version and have it installed over the old one without losing
data. The app is private: nothing is published, and no password or token for a service goes into the app.
1. The owner names an update folder in Settings, Updates (for example a cloud folder synchronised in the
   household, a network folder or a USB stick). The app only reads there. Nothing named: no check, no nagging.
2. In it lie the installer and a small signed notice: version, date, file name, size, SHA-256, what changed. It is
   signed by the key maker with the owner's private key; reuse `access/signed.py` and `public_keys.json`, with a
   purpose of its own so that no other signed file can pass for it. The app holds only the public key.
   Without a public key the feature says that it is not set up and does nothing.
3. At start, in the background and never during a draft: newer than this version, signature, size and hash right?
   Then a quiet strip: **Update now** / **Later**. Older or equal versions are never offered.
4. Update now: copy the installer to the app's own folder, check the hash of that copy, make a checked backup of
   the data, start the installer, close; the installer updates in place and opens the app again. If a step fails,
   the old version goes on working and the reason is shown in plain words.
5. Guard against: a file swapped between check and start, names with paths in them, links, half synchronised
   files, huge files, a folder that is slow or gone (never block the window), a repeated old notice.
6. The key maker gets **Prepare an update…**: choose the installer, write what changed, save both files.
Tests use keys made during the test only. No real key, no real folder, no network. Change `installer/` only for
opening the app again, and keep the repair and uninstall choices. Say what can only be tried on Windows.
Update docs/installation.md, docs/access_keys.md and docs/user_guide.md.
