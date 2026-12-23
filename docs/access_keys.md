# Access keys (M13A)

**Planned, not built.** Only the owner decides who can use the app. The aim is a small,
offline solution for a few household PCs, not a licensing service.

## Two separate programs

| | Key maker | DRAFTIQᴱ⁷ |
|---|---|---|
| Who has it | Only the owner, on one PC | Every authorised PC |
| Holds | The private key, encrypted with a passphrase | Only the public key |
| Can | Make and revoke keys, list those made | Check a key |
| Built by | Its own build script and folder | `build_windows.bat`, which never includes it |

An automated test fails if the app's build contains the key maker, a private key or code
that signs. The private key is never in the repository, the installer or a report.

## How a key is made
1. On first start the app shows an **installation code**: random, made on that PC.
2. The owner types it into the key maker, with a name and, if wanted, an end date.
3. The key maker signs these facts and gives a key to copy.
4. The app checks the signature, the code and the date. No internet is needed.

Each key therefore fits one installation. A copied key fails on another PC.

- Signature: Ed25519, from an established library. Nothing home-made.
- The code is random and says nothing about the PC or its user. A new Windows
  installation needs a new key.
- The app asks once and keeps the key in the user data folder. Profiles are never
  encrypted or deleted because of a key: with an invalid one the app explains why, and
  backup and problem reports still work.

## Revoking
The key maker signs a list of revoked keys. A PC gets it with an app or data update, or as
a file. An older list never replaces a newer one. **Limit:** a PC that never receives the
list goes on working. Whoever wants certainty gives keys an end date.

## If the private key is lost or copied
The app can hold two public keys, so a new one can be introduced with an update while old
keys keep working for a while. The owner keeps an offline copy and the passphrase apart.

## What it does not do
- It cannot stop a skilled person from altering the program. That is true of every
  program checked on the user's own PC.
- It does not protect files. That is why other people's data and artwork are never inside
  the program or the installer ([data policy](data_sources.md)).
