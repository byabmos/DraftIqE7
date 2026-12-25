# W. Warfare Rules, the core (G1, version 0.11; worktree wt/m12, branch work/m12)

Read [what is known](../../warfare_rules.md), then the notes and the trial reader in the scratch folder `warfare/` (notes.md, rules.json, build.py,
saved posts). E changes `coach/`, D the live view, F the roster and first start at the same time: leave their files alone.

1. **Reading:** `ingest/warfare.py` reads the lists from the notices the app fetches from Steam already, with no request more. Forms and traps
   as described there. Kept on the PC with season, day and address of the notice; the last good list survives a failed look. A new season without a
   list is "unknown". A list in an unknown form is not used and says so. It belongs to an update channel with journal, age and the
   usual checks; run `updates.revision` afterwards. Nothing of the texts goes into the program: before the first look the list is unknown.
2. **Model:** `draft/warfare.py`: a rule (id, name, wording, season, since, source) and `may_apply(league)`: true from Champion on. Known effects are
   recognised by their **wording**, not by the name, since "Defense" meant something else last season; an unknown wording is shown but has
   no effect on advice.
3. **Draft:** the rule of the match belongs to the stored draft: `Draft.warfare` (id, name and wording, so that an old draft still says it next
   season), "none shown" being an answer too. Old drafts load unchanged. Below Champion nothing is asked.
4. **Effects:** a new file `coach/warfare.py`, not wired in yet: for a rule and a hero, what changes for that hero, as short points with the
   reason ("Lives on Evasion, and this match lowers it by 30%") and a weight, from skill texts and stats alone. List every hero each rule finds
   and nearly finds, compare them with the texts, and say how many you checked. Also which playstyles a rule helps or hinders.
   Say in the words that this is derived.
5. docs/warfare_rules.md, docs/draft_rules.md, docs/updates.md and the known gaps brought up to date; tests with invented rules and heroes.
