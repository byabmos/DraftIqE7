# B. Battle Rules of a Mock Battle (G17; worktree wt/m12, branch work/m12)

[What the modes are](../../mock_battle.md). D works on the live view and the draft page, E on `coach/`: leave their files alone.
1. **Engine** in `draft/`: a series with its settings (`mode`, rounds, first pre-bans, pre-bans added each round, Warfare Rules, protected third pick,
   name of the friend), its rounds and score. From series and round follow the rules of the next draft: how many pre-bans, who is already gone and why
   ("pre-banned in round 1", "used in the last round"), one hero for each class, who picks first (asked after round 1, the loser chooses). All in one place with the
   ranked rules, no second state machine; every mode tested from both pick sides, with the sums of the help (16, 38) as tests.
   What is inferred or unknown is a setting with the found value as default, marked "check in the room".
2. **Stored** with the drafts, so that a series can go on after a restart; ranked drafts unchanged; no loss with an older app. Avoid a new database
   format if the stored record can carry it.
3. **Page** `ui/mock_page.py`: "Battle Rules" with the options of the room as large choices, a line on each, saved sets under a name, "Start round 1"; between the
   rounds the score, who won, who is gone now, "Next round". Looks like the first start (`ui/welcome.py`). Draft Mode: three heroes to compare with what
   the hero data and statistics say, no own roster.
4. Say exactly how Live, the draft page and the coach join it. Mock drafts stay out of ranked figures wherever drafts are counted.
