# Knowledge library (M9)

Counters, synergies and compositions, each with its reason, its limits and its sources. A layer of
its own: hero facts, statistics and draft rules are kept elsewhere and never copied into it.

**An entry counts only after the owner has approved it.** Until then it is a proposal and is shown
in **Library > Review** alone.

## Where things are

| What | Where | Changed by |
|---|---|---|
| Entries that come with the app | `src/draftiqe7/knowledge/entries.json` | The steps below, then a release |
| The owner's decisions and notes | `knowledge/reviews.json` in the user data folder | The review in the app |
| The version before | `knowledge/reviews.previous.json` | The app, at each decision |
| A damaged file | `knowledge/reviews.damaged-1.json` and so on | Kept, never overwritten |

A review file that cannot be opened, for example because another program uses it, is not taken for
damaged: the app tries again, then shows the older decisions, says so, and saves nothing until it can
read the newest ones.

Nothing is written to the database. A content update replaces the entries and leaves the decisions
alone.

## An entry

| Field | Meaning |
|---|---|
| `id` | `counter-…`, `synergy-…` or `composition-…`; never reused |
| `heroes` | Hero IDs: who does it, all of them together. Counter 1 to 5, synergy 2 to 5, composition 3 to 5 |
| `against` | Counters only: the claim holds against each of these |
| `claim`, `why` | One sentence, and what works through which skill or effect. Our own words |
| `limits` | At least one: what it needs, when it fails |
| `roles` | Hero ID and a list of one or more of `opener`, `damage dealer`, `bruiser`, `tank`, `support`, `debuffer`, `crowd control`. Anything else belongs into `why` |
| `confidence` | How sure the claim is: `high`, `medium`, `low` |
| `trust` | What kind of evidence: see below |
| `status`, `reviewed_on` | `proposed`, `reviewed` or `withdrawn`, and the day of the owner's review |
| `season`, `checked_on` | When it was compared with the game's texts |
| `sources` | At least one: `name`, `url` (https), `seen`, `published` or `null`, `says` |
| `rests_on` | At least one skill (`hero`, `skill`) or effect (`effect`: its name in the hero data), each with the `fingerprint`: the SHA-256 of the text that was read |
| `history` | `added`, `corrected`, `withdrawn`, each with a day and a note. Never shortened |

| Trust | Needs |
|---|---|
| `verified` | The owner saw it work in the game. Given in the review only |
| `official` | A page of the publisher |
| `community` | At least two different source addresses |
| `uncertain` | Everything else |

The loader refuses the whole file, with every reason, if one entry has no source, reason or limit,
an unknown kind, role or field, popularity or a win rate as its only reason, or a review without a
day. Two limits of these checks: the test for popularity knows common English phrases only, and no program can tell
whether a source really says what the entry claims. That is what the review is for.

## When the game changes

An entry is marked **check again** when a skill or effect it rests on reads differently from the text
that was checked, when that text is missing, or when the hero data has a later balance change for one of its
heroes. It stays visible, marked and below the others, and comes up in the review. Approving it
again settles the matter for the new text. A hero missing from the hero data is shown with its ID.

## The review

One entry at a time, with the evidence and today's skill texts side by side.

| Key | Does |
|---|---|
| A | Approve |
| R | Reject: kept as withdrawn, no longer asked |
| L | Later: moves to the end |
| N, then Esc | Write a note |
| G | "Seen working in the game", which makes an approved entry verified |
| Z | Take back the last decision of this sitting |

Each decision is bound to the exact content of the entry. If a later version of the entry says
something else, the decision no longer counts and the app asks again; the new claim is shown in
Review only. **Review again**, on every entry and in every history, opens an earlier decision to be
changed. **Export decisions** writes a
file for the next version. It contains your notes, and the note of a rejection becomes part of the
entry's public history.

## For maintainers

```
python -m draftiqe7.knowledge check FILE --heroes heroes.json
python -m draftiqe7.knowledge add src/draftiqe7/knowledge/entries.json docs/knowledge/proposals.json
python -m draftiqe7.knowledge merge src/draftiqe7/knowledge/entries.json decisions.json
python -m draftiqe7.knowledge follows NEW OLD decisions.json
```

- `check` also names unknown heroes, changed skill texts, and nine or more words in a row copied
  from a skill or effect text. Those texts are not ours to pass on.
- `add` takes over proposals from research. It cannot review anything, and a changed entry needs a
  new line in its history.
- `merge` takes over exported decisions and names those that no longer fit.
- `follows NEW OLD [DECISIONS]` refuses a new file that lost an entry or its history, or calls an
  entry reviewed without the owner's exported decision. Run it before each release.
- To correct or withdraw an entry use `corrected()` and `withdrawn()` in `knowledge/editing.py`.
  They keep the earlier wording in the history. A corrected entry asks for a new review.

## For other parts of the app

`open_book(catalog, data_folder)` gives a `KnowledgeBook` and a message if a file was refused.
`counters_to(hero)`, `strong_against(hero)`, `good_with(hero)` and `compositions(heroes)` return
approved entries only, best evidence first. Each has `trust`, `confidence`, `reviewed_on`,
`check_again` and the full `entry`. Whether the player can use a hero is not decided here but by
`roster.is_eligible`. `coverage(heroes)` counts reviewed counters and synergies per hero, for
[criterion 17](release_plan.md); entries to check again do not count.

## The screen

| Shape of the page | Arrangement |
|---|---|
| Small, up to 1,100 wide | One step at a time: the list, then the hero beside the entries |
| Standard | The list, and beside it the hero above the entries |
| Wide, from 1,500 | List, hero and entries as three columns |
| Very wide, from 2,500 | The same, with all kinds of entries side by side instead of on tabs |
| Portrait | One step at a time: the list, then the hero above the entries |

Filters: element and class for the list; owned, readiness and trust for the entries. They ask for
the heroes beside the one looked up, are remembered per profile, always visible, and cleared in one
step. Typed names are not remembered.
