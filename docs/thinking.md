# How the app thinks a draft through (H17, H19)

> **Not good enough (2026-12-26).** The owner lost the first two real matches with it, taking its first suggestion ten times out of ten. It
> rated those teams +28 and +43 points better, which no draft is: the highest of many uncertain figures is mostly one that is wrong upwards.
> A test that had been missing shows it: of 330 real picks of strong players the hero taken is among its first five in 25%, among the five
> most popular open heroes in 31%. It is being rebuilt: strong players' picks and the player's own heroes first, and away from them only for
> something sure. The figure of 0.738 below holds for teams that people drafted, not for teams the app chooses.

Begun on 2026-12-25, after the owner lost matches with the app's own first suggestions: "I don't know if you are
thinking deep enough or there's a system to let the thinking happen." There is one now, in four steps. No step may
conclude past the one before it. What each reason counts in the first list is in [coach.md](coach.md).

| Step | It answers | Where |
|---|---|---|
| 1. The state of the fight | What holds for everybody here? Who may not be fast, counterattack, be buffed, be revived, gain Combat Readiness? Who carries whose damage, whom does a hit not reach? | `coach/field.py` |
| 2. The order of turns | You first, they first, or open? With which skill do they begin? | `coach/turns.py` |
| 3. Looking ahead | If I take this hero: what comes back, whom do they ban, and is what is left better than theirs? | `coach/ahead.py` |
| 4. The check | Does any line contradict another one, a skill, the matches or step 1? | `coach/check.py` |

## 1. The state of the fight
A rule holds only while its hero lives, and in one of three strengths: from the start on, only on that hero's turn, or for
some turns after a skill. Only the first silences another line; the last is said as an order: "First A, then skill 3 of B".
**Rules that reach heroes of both sides** (all texts looked through, 2026-12-25): Harsetti (Speed, and Combat Readiness on
her turn), Mort (counterattacks), Psyche (Combat Readiness), Briar Witch Iseria (revival), Hecate (revival, Immortality),
Notos (buffs and debuffs, while his Sanctuary lasts), Nil (poison only). Astromancer Elena, Sinful Angelica, Belian, Elvira,
Solitaria of the Snow, Sea Phantom Politis, Hurado, Politis and Abyssal Yufine take something from the other side only.
What a named buff does comes from the hero data; two names it does not explain are explained in the module, with their source.

## 2. The order of turns
My Speeds are known. For theirs there is only how the league builds the same hero, as a spread. A head start (Zio) and a
Speed limit (Harsetti) are counted in. "Probably" means at least three of four; everything between is **open**. Nothing says
that this opponent is faster: his gear is not known.

## 3. Looking ahead
The best candidates are entered in thought and the draft is played on for each, with the same chances for all of them and
every deal of chances also turned round (opposite draws). Then both sides ban, and the two teams of four are compared, in
points of win rate:
- what each hero wins beyond the average, less what it wins only because it is brought where it fits;
- what each pair, against and beside each other, does beyond that. A gap is drawn towards zero where few matches stand
  behind it, or towards what the two skill texts say. So matches come before skills, and skills before habit;
- small costs for a job nobody does, a plan that rests on a lost first turn, and a front nobody can be spared for;
- Speed (`coach/pace.py`): up to 2 points for my own hero, faster or slower than my league builds the same one, up to 1 against
  each fast enemy, and 3 lost by whoever wants to act first while somebody holds everybody back. These are chosen, not
  measured. Without an entered Speed or without the figures of the league nothing counts.

**In rounds**, so that chance does not decide: 32 plays for each of the twelve, then up to 256 for the best four, until they
are clearly apart or a second is over. For two picks in one turn all pairs of the best 14 are tried (8 plays each, 32 for the
best 18, then the best four), so the two shown are the best pair and not the nearest partners.
**Close:** below about 2 points the one comes first who is not clearly beaten by somebody present or open, and the screen says "close".
**The opponent** takes what is open about as often as top players do. Who practically never opens a draft is not my first pick.

Reviewed entries, the playstyle and the Warfare Rule count on top. The number itself is never shown: it only orders.
**Measured, not chosen:** how much a gap is drawn (its spread among often picked heroes) and how people decide (890 picks and
192 bans of 96 real matches: they pick mostly what they know, and ban a little by harm and a little by habit).
**In the app:** the first list stands there at once. The thought-out one replaces it when it is ready, but not while the
player taps, moves over the cards or reads the reasons; a tap in the first 0.35 seconds after the change on a hero who has
just moved there counts nothing. When the draft goes on, the thinking stops.

## 4. The check
Changed or left out: a hero who does not fight, praise at half of the matches or less, a counterattack nobody can make, a
first target who is to be left alone or whom hits do not reach, a place against the hero's own skill. An opening that also
hits whoever is to be left alone gets its price said. A first suggestion without a reason gives way to one close behind that has
one. The log gets the rule that was broken and no name.

**Words:** a warning is never dropped for lack of room, the praise is shortened instead (`evidence.warned`), and still names a hero or a job.
**At my fourth and fifth pick** nobody comes first whom somebody already there clearly beats, if another is close (2 points).
In the plan the order of my own skills comes before "Keep ... alive".
**The front against a skill that takes the foremost:** there stands whoever the other three miss least, by the counted matches with
and without him, his jobs, the opening, the chain and what the plan names for later. The only healer and whoever gives a buff
to the front stay out. The check refuses a front hero whom the same plan needs later.

## What was found (2026-12-26, top players' figures until 2026-12-22, before the third awakening of most heroes)
| Check | Before | Now |
|---|---|---|
| 96 real matches: whose team is better, by the first list (0.5 is guessing) | 0.600 ± 0.058 | 0.618 ± 0.057 |
| The same by step 3, after the real bans | – | **0.738 ± 0.050**. Mine better: won 43 of 61. Theirs better: won 10 of 35 |
| Front against a skill that takes the foremost, 260 fights with Notos: he stands there | 171 | 4 |
| The same for any teams, twice 260 fights: whom the matches would miss most stands there | – | 4 and 1 |
| Seven drafts, ten other deals of chance: the same first hero | about 70% | 94%; with "close" both times 98% |
| 30 random steps, ten other deals | – | 87%; with "close" both times 97% |
| Shown pair against the best of all pairs, 14 steps | up to 3.9 points behind | 1.3 at most, 13 of 14 within 0.4 |
| 200 random drafts, 1,000 picks | – | No contradiction, no empty list, no card without a word |
| Time here for a pick: first list / thinking | 16 ms | 35 ms / 100 ms in the middle, 750 ms at most (the very first one) |
| On a PC four times slower (reckoned) | – | 0.4 s in the middle, 1.4 s at most |

The front and the deals can be asked again with `tools/check_thinking.py`, with a folder of collected data.

**Checked a second time by the Director** with a script of its own (2026-12-26): 0.738 after the bans, 0.683 five against five; own win rates alone 0.608, with
the counted pairs 0.673. Better than win rates alone by 0.125 (95%: 0.018 to 0.234). The older half of the matches gives 0.736, the newer 0.732; with won and
lost dealt at random none of 4,000 tries came that far.

**What that does not show.** The 96 matches are one player's, played before these rules; nobody has yet played after the
thought-out list. That taking off the "fitting" helps was seen on the same matches (0.734 without it), within chance. For the
jobs of a team (damage, front line, help) the matches show no effect at all, so they count little here.

## Second exam (2026-12-26)
The critic would play four of six new drafts, one by half and one not. Eight points were repaired after it, the figures are above.
**Not reached:** in single steps another deal still changes the first hero without "close" (one of the 35 steps, three of the 30). The
96 matches do not test the entered Speeds. A third exam on the same day
said yes and named four smaller points, repaired since.

## What it does not know, and does not decide by
- Whether detain works on a hero "immune to debuffs which prevent movement"; whether Top or Bottom is hit after the front; whether
  a hero can give the foremost ally's buff to itself. Where it matters, the choice is one that is right in both cases.
- Artifacts, sets and the Speed of this opponent, and whether he owns the heroes he is taken to pick.
- How long somebody stays detained: no text says it, so whoever holds one of mine is not named as the target for that.
