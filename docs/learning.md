# Learning from results

Code: `src/draftiqe7/learning/`. **Status: a tested foundation. Nothing in the app
uses it yet, no real match has been loaded and no model exists.** It has only been
run on simulated matches.

## What it does now

| Part | Behaviour |
|---|---|
| Permission | Licensed matches need an approved source; personal matches need consent; simulated matches are always refused. Checked when learning and again when a model is used, so a model stops being used if permission or consent ends |
| Formats | RTA and Guild War are never mixed |
| Heroes, synergies, counters | A pair or matchup counts only for its difference from what its heroes achieve separately |
| Small samples | Rates are pulled towards the expected value. Under 30 weighted matches nothing is claimed |
| False patterns | The threshold rises with the number of combinations examined, to about a 5% chance of any false claim |
| Old data | A match's weight halves every 60 days; evidence with no match for 90 days is "outdated" and not scored |
| Suggestions | Eligible heroes only, with reasons, match counts, latest date and confidence. No evidence gives no suggestion |
| Past suggestions | Compares win rates when followed and ignored, from 30 matches each. Reported only; never changes scores |
| New versions | Tried after 500 matches, then per 100 new ones. Accepted only if it predicts the newest 20%, kept back, better than guessing and no worse than the version in use |
| One match | Cannot create or change a version: only whole blocks are learned from |
| Rollback | Every version is kept with a checksum and an ID of its data; any can be put back, and one that was undone does not return from the same matches |
| Privacy | No network code (a test enforces it). Nothing is written to the user's database |

The numbers above are chosen settings, not facts about the game. They need
review once real data exists.

## Limits
- Results show association, not cause. Stronger players may favour certain heroes.
- Followed and ignored suggestions are not a fair experiment, so that comparison
  is a hint, not proof.
- Pick rate is never treated as strength or as a counter.

## Later

| Capability | Needs | Step |
|---|---|---|
| Recording own drafts, results and notes, with consent and delete controls | **Built in M8**, except feedback on suggestions, which comes with M10; the drafts are not read by the learning code yet | M8 |
| Suggestions in the app, preferred playstyle, roster weaknesses | Reviewed hero roles | M9, M10 |
| Pick order, likely replies, ban prediction | Verified rules, ordered drafts | M10, M11 |
| Rank and season models, opponent tendencies, artifacts and sets | Statistics ([routes found](rta_research.md)). These are totals; the engine learns from single matches, so it needs an adapter for totals or own matches | M12 |
| Guild War learning | Recorded or licensed results | M14 |
| Advanced machine learning | Enough good data, and proof it beats this method on unseen matches | After M12 |

Learned playstyle is a hint. It never overrides what the player chose.
