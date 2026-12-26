# Hero data format (version 5)

One UTF-8 JSON file holding **hero facts only**. Statistics, draft rules and
strategy are separate layers and do not belong in it.

The [sample file](../tests/data/sample_heroes.json) used by the tests is a complete
example. Everything in it is invented, and the app refuses to show it.

## Where the app looks
1. `hero_data/heroes.json` in the user data folder.
2. `hero_data/heroes.previous.json`, the last good release.

If neither is valid the app opens without heroes and says so.

The first valid one is used. If a newer one was refused, the app says why.
`install_hero_data` checks a release before putting it in place, keeps the last
good one and never touches the user's database. The [importer](hero_import.md)
or a data pack brings the data; automatic updates are M6.

## Fields
Fields marked * are required. Unknown fields are refused.

| Field | Meaning |
|---|---|
| `schema_version`* | `5`; files of versions 3 and 4 still open. Version 5 only added `form`, `maxed` and `basic` of a skill |
| `dataset_kind`* | `sample` or `verified` |
| `data_version`* | Release label, shown in the app and in problem reports |
| `updated`* | Date of the data, `YYYY-MM-DD` |
| `notice` | Free text for whoever opens the file |
| `elements`*, `classes`* | The only values heroes may use |
| `sources`* | `id`*, `name`*, `attribution`* (shown in the app), `url`, `permission` (terms and limits), `version` (its own date), `retrieved` |
| `heroes`* | See below |
| `effects` | Buffs, debuffs and mechanics: `id`*, `name`*, `kind`* (`buff`, `debuff`, `mechanic`), `source`*, `description` |
| `artifacts` | `id`*, `name`*, `hero_class`* (or `null`), `any_class`, `source`*, `effect`, `rarity` |
| `exclusive_equipment` | `id`*, `name`*, `hero`* (hero ID), `source`*, `options` |

A missing collection means the data does not cover it. New elements, classes and
heroes need no change to the app.

| Hero field | Meaning |
|---|---|
| `id`* | `namespace:key`, lower case. Never changed or reused: rosters refer to it. Each version of a hero has its own ID |
| `name`* | Display name |
| `element`*, `hero_class`* | A listed value, or `null` for unknown |
| `source`* | ID of the source of this entry |
| `version_of` | ID of the original hero, for an alternate version |
| `skills` | List of `slot`*, `name`* (or `null`), `description`, `cooldown` (turns, `0` for none), `soulburn`, `source` (if not that of the other skills), `passive`, `enhancements` (text per level), `effects` (IDs), `form`, `maxed`, `basic` (see below). Missing or `null` means unknown; `[]` means none |
| `stats` | Object of stat name and number |
| `imprints` | List of texts |
| `awakenings` | List of `rank`*, `effect`. Same rule |
| `rarity`, `zodiac`, `released` | Stars, sign, date |
| `skill_tree` | Specialty change bonuses |
| `changes` | Dates of known balance changes |
| `provenance` | Object of field name and source ID |
| `notes` | Disagreements between sources and other limits |
| `portrait`, `icon` | `file`* and `sha256`* |

**Forms of a skill.** `form` says what `description`, `cooldown` and `soulburn` are: `awakened`, with all
enhancements and improved by the third awakening, or `maxed`, with all enhancements, for a skill that awakening does
not improve. Without `form` the text is of an unknown mix and the cooldown the one before enhancements. `maxed` is the text
of an awakened skill before that awakening, `basic` the one before all enhancements; each only where it differs. So with `form`
nothing from `enhancements` may be added to a number.

## Validation
One error refuses the whole file. Besides types and required fields: no repeated
JSON fields, IDs, skill slots, awakening ranks or portrait files; every reference must
point at a listed entry; limits of 20 MB, 5000 heroes, 200 characters on
one line per name and 4000 characters per description; no control characters.

- **Sample** data: every ID starts with `sample:` and every game text with
  `Sample `.
- **Verified** data: no sample IDs, and every source has a `url`, a `permission`
  record and an ID listed in `APPROVED_SOURCES` in
  `src/draftiqe7/models/hero.py`. See [data sources](data_sources.md).

The approval list guards against mistakes. It does not prove where a file came
from; signing (M6) does that.

## Portraits
Images sit in `hero_data/portraits/` in the user data folder. A file name is
lower-case letters, digits, `-` and `_`, ending in `.png`, `.jpg` or `.webp`, and
not a name Windows reserves, such as `con.png`.
An image is shown only if it is at most 5 MB, matches its SHA-256 and can be
read. Otherwise the roster shows an empty dashed frame, counts the hero under
"Without portrait" and logs the total. No artwork is bundled.
