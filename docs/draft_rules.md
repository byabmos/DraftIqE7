# Draft rules (R1)

What is known about an RTA draft, where it comes from and how sure it is. The app reads the
same facts from `src/draftiqe7/draft/draft_rules.json`. **Nothing here is confirmed by the
owner in the game yet**, so the app may warn about a broken rule but does not forbid it.

Collected 2026-12-23.

| Rule | Value | Trust | Evidence |
|---|---|---|---|
| Pre-bans per player, Champion and above | 2 | Community | Help text (H), simulator (S). Battles (E): 3.48 different heroes pre-banned per battle, so more than one each |
| Pre-bans per player, below Champion | 2 | **Uncertain** | H says 2 for everyone; **S says 1** |
| Both may pre-ban the same hero | Yes | **Uncertain** | Only S |
| A pre-banned hero is gone for both sides | Yes | Community | H, S |
| Order of picks | 1-2-2-2-2-1, five each | Community | Patch note of 2019 (O), S, a tool that reads the game screen (A). E: 10 picks per battle |
| The same hero on both sides | No | Community | H, A; O less clearly |
| Final bans | 1 each, after all picks | Community | H, S, O. E: exactly 2 per battle |
| Protected pick | Each side's own third; it cannot be banned | Community | S, A. **H does not mention it** |
| Heroes banned for a whole season | Unknown whether any now | Unknown | O mentions "global banned" heroes in 2019 |

| | Source | Weight |
|---|---|---|
| H | [Hideout Gacha, game help](https://www.hideoutgacha.com/games/epic-seven/game-help) | Says it copies the in-game help. Undated |
| S | [Hideout Gacha, draft simulator](https://www.hideoutgacha.com/games/epic-seven/rta-live) | Same site as H, so not independent of it |
| A | [Arkysuite Draft Helper](https://github.com/maiduchung2004/arkysuite) | Reads real drafts; its code uses this order and leaves out the third pick when banning |
| E | [e7meta](https://github.com/Joordy18/e7meta), our own count | 165,540 real battles of top players, so silent about lower leagues |
| O | [Epic7x, patch note of December 2019](https://epic7x.com/12-26-patch-real-time-arena-rta-ml-romann-and-hero-buffs/) | Official, but older than pre-bans and the protected pick |

## Not modelled
- **Time limits.** Only 2019 figures exist (30 seconds per pick and per ban).
- **Who picks first.** Chosen at random by the game; the player enters it.
- **Warfare Rules** change damage and similar values each season, not the draft. They
  matter for advice (M10).
- **Other modes** and placement matches: no source describes different draft rules.

## To confirm in the game
Screenshots of **one draft as first pick and one as second pick**, league visible:

| Picture | Settles |
|---|---|
| Pre-ban window, before and after both sides chose | Number of pre-bans, whether both may name the same hero |
| Each pick turn, or a recording | Order and number of picks |
| A hero the opponent picked, in the selection list | Whether it can still be chosen |
| Final ban window | Number of bans, whether the third pick is locked |
| World Arena's own rules or help page | Everything at once, and season bans |

One of the two in a league below Champion would settle the only contradiction. When the
owner confirms a rule, its entry gets `"trust": "verified"` and the date in `"confirmed"`.
The app refuses a file where only one of the two is set.

## How the engine uses this
- A rule set has a version. A draft keeps the one it started with; a saved draft names it.
- A step that breaks an unconfirmed rule can be entered, with a warning, so a real draft
  is never blocked by our mistake. Advice treats every rule as binding.
- Without a league, the less certain pre-ban rule is shown.
- Steps can be undone, redone or corrected. A final ban follows a corrected pick.
