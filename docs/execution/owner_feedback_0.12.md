# What the owner found while using 0.12.0 (from 2026-12-25)

First words: "It looks very good", and the way the startup guide takes one along is liked. **The owner collects everything first
and then says so; until then no new version is handed over.** Repairs may be prepared meanwhile.

| # | Wish or finding, in the owner's sense | Cause and solution | State |
|---|---|---|---|
| H1 | In "Show as a list" some heroes at the top have no name until the mouse goes over them, also while scrolling (bug report of 18:22, with picture) | Qt leaves out the first rows of a table whose rows are both moved (sorted by speed) and hidden (filtered) if they alternate in colour. There since 0.11. The list has lines instead of alternating colours now | **Repaired**, with a test that fails without it; for the next version |
