# The mathematics of a battle (research of 2026-12-25, H4)

Code: `src/draftiqe7/calc/formulas.py`, **connected to nothing yet**. The publisher does not publish these rules. What stands here is what
open calculators of players use and what guides say. **None of it was held against the game by us.** No complete worked example with a result from the
game was found. So a result is "about", and never a chance to win.

| Rule | As calculated | Sure |
|---|---|---|
| Damage | (Attack x rate + Health x share + Defense x share) x 1.871 x power x enhancements x element x hit / (Defense of the target / 300 + 1) | Two calculators and two guides agree in the form. One guide has 1.8667 instead of 1.871 |
| Hit | Critical by the stat, at most 350%; crushing 1.3; normal 1; miss 0.75 | Calculator and guide |
| Stronger element | 1.1 in damage, 15% more critical chance, 50% more crushing; the weaker one misses 50% more | One guide; 1.1 also in a calculator. **Aether:** the publisher says what it is strong and weak against, but no numbers |
| Penetration | Each passes a share of the Defense the others left | Calculator |
| Debuffs | The skill's own chance, then at most 85%: 100% + Effectiveness - Effect Resistance | Guides; the 85% also in the game's help |
| Turn order | 0 to 5% at the start, then by Speed: certainly first with 5.3% more | Several, the game's guide among them |
| Buffs | Attack +50%, Defense +60%, Defense down 70%, Speed +30%, target 15% more damage | One calculator |
| Healing, barriers, Dual Attack | No general formula was found; a share of a stat for each skill | Open |

## The numbers of each skill
| Source | What | State |
|---|---|---|
| Fribbels `herodata.json`, **already read by the app for the stats** | Rate, power, shares of Health, Defense and Speed, penetration and number of targets for skills 1 to 3. Checked here: 393 of our 394 heroes (not Jack-O'), 839 skills with damage | 2026-12-11; no licence stated |
| `epic7-damage-calc` by tyopoyt | The same with enhancements, conditions and artifacts, as program code | 2026-12-15; `package.json` says ISC, no licence file seen. Not used. For a comparison: the two differ for Psyche's skill 1 (power 0.9 and 1) |

**Next:** 1. take the numbers over with the hero data, each with its source. 2. Hold the formulas against the game: a few hits against a target of known Defense, entered by the
owner. Only what fits within 2% is used. 3. Then "about how much does it hurt" for the own heroes, what a hero gains from each stat (gear optimizer), and which own hero acts first.

The researcher once opened a page of a site that is closed to us (hideoutgacha.com), against the instruction; nothing from it was used or kept.
