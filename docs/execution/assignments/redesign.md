# A calm, modern face for the whole app (F9, F19, F49, F50, F51)

Concept only: no change to the app's code. Branch work/d3, worktree wt/d3.

The owner, after ten drafts: "I like the vibe, but it's too technical. Make it modern. Make it in a way where it's easy for
anyone to use." And: "there's a lot of things on the screen which confuses someone." Friends who have never seen it may test it later.

## Deliver
1. **One picture for each page** at 1080x1920 (the owner's screen) and 1920x1080, drawn as HTML and saved as PNG at double
   sharpness: first start, Home, Live draft (part C of 0.10 is being built: show how it fits, do not redo it), after the
   draft (result, game plan, formation), My heroes (roster and import in one), Meta (statistics and library in one),
   Settings. Invented heroes and drawn figures only; no artwork of the game.
2. **The structure:** seven tabs are too many. Propose at most four, and where everything now in the app goes. Nothing the
   player needs may get lost; what only experts need goes behind one "Advanced".
3. **Words:** a table of every technical word on the present screens and the plain one instead ("readiness", "basis",
   "observed", "reviewed", "eligible", ...).
4. **The guide:** a first tour of at most five steps on the real screens (import, heroes, playstyle, one practice draft,
   done), help for every page that opens on demand, moving pictures instead of long texts, and how to see it again.
5. **Visual rules** that build on docs/design/visual_system.md: the dark look with gold and violet stays. Sizes, spaces,
   type, movement; readable at 100 to 200% scaling, by keyboard, and without telling things by colour alone. It has to be
   possible with PySide6 widgets and stay smooth on a weak PC.
6. **Ideas** (F51): look at the whole product as a player in Master and as a newcomer. At most eight ideas, ranked by what
   they bring for winning or for ease against what they cost; for each what data it needs and whether we have it. Say also
   what to remove. Among them judge: placing the heroes, whom to attack first, a plan by the opponent's usual builds.
7. The order of building it in parts that can each be shown to the owner.

Write it in docs/design/redesign.md, short; pictures go to scratchpad/shots/redesign/, not into the repository.
