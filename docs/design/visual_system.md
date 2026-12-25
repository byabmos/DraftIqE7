# Visual system

One look for the whole app: near-black and charcoal, gold first, purple second, with the
heroes' own artwork as the main decoration. Begun in M8 with the draft screen; later
screens reuse the same parts. There is no light theme.

## Principles
1. **The heroes carry the look.** Panels stay quiet so that the artwork stands out.
2. **Gold means the player**, the current step or the main action. **Purple means the
   opponent**, hover or keyboard focus. Red appears only on a banned hero.
3. **Colour is never the only sign.** Every state is also written or drawn as an icon.
4. **Facts and gaps look honest.** Unknown values are written as unknown. A missing portrait
   is an empty frame, never other art.
5. **Light on old PCs.** Shadows and light are a few thin lines, never Qt's blur effects. No
   lasting animation, no new library.
6. **Movement explains.** It shows what changed or where to look, and never makes anyone wait.

## Where it lives

| File in `src/draftiqe7/ui/` | Holds |
|---|---|
| `theme.py` | Colours, sizes, fonts, and the style of all standard controls |
| `controls.py` | Button, page tabs, titles, messages, confirmation, cards, empty states, light and shadow, the hexagon of a place in a team, the focus ring |
| `home_page.py` | Home: the gold button, the five figures, the reminder, the last drafts |
| `match.py`, `halves.py` | The match as a mode; a page that holds two of the older pages |
| `settings_page.py` | The lines of Settings, and what opens under Advanced |
| `motion.py` | All movement: timing, reduced motion, dissolving, page changes |
| `live_view.py`, `live_parts.py` | Live mode: the step in large words, its pictures and team rows |
| `fight_view.py` | The plan for the fight: the four places as hexagons, then how to play it |
| `cards.py` | Hero card, hero grid and tile, line-up, spotlight, team faces, turn track |
| `art.py` | Cropping, background loading, element colours |
| `icons.py` | One set of line icons, drawn in code |
| `pictures.py` | Small round faces, shared by all screens |

A screen takes colours from `COLOURS` and never writes its own colour for a common purpose.

## Colours

| Use | Name | Value |
|---|---|---|
| Behind everything | `window` | `#0e0e11`, with a faint purple light from above |
| Panels, raised parts | `surface`, `raised` | `#17171c`, `#1f1f26` |
| Lines | `border`, `border_strong` | `#302e38`, `#484452` |
| Text, quieter text | `text`, `muted` | `#f0ece3`, `#a9a3b0` |
| Gold | `accent` | `#d8b24a` |
| Purple | `secondary` | `#9d82d6` |
| Banned | `danger` | `#c4606a` |
| Elements | `element_…` | A small dot beside the written name |

## Type and spacing
- Titles and hero names: Palatino Linotype, which Windows 10 and 11 include. All else: the
  system font, Segoe UI. No font is shipped.
- Since 0.12 (section 5 of the [redesign](redesign.md)) no text on a page is below 11 points
  (`theme.LEAST_POINTS`), and that is also the size of ordinary text (`theme.TYPE`). Page titles
  are 26 to 40, sections 18. Whoever has made text larger in Windows gets as much more. On tall
  windows (from 860 by 1,300) and very large ones a page puts `theme.LARGE_TEXT` on itself: 14.
- 12 between panels, 8 or less inside them, 16 to 40 at the sides of Home and Settings
  (`theme.page_margin`). Corners: 16 for panels, 14 for cards, 12 for buttons and fields.
- One gold button on a page. A hexagon is a place in a team and nothing else, except the steps of
  the startup guide.

## Parts

| Part | Use | States |
|---|---|---|
| Hero card | One place in a team | Empty with its number, waiting (gold), filled, hover or focus (purple), protected, banned (grey). A pick that is both shows both marks; low cards show the shield alone |
| Hero tile | Choosing from many heroes | Normal, hover, marked (gold), dimmed with the reason written below |
| Large hero tile | Choosing from up to five, at the final ban | The same, with full artwork |
| Team panel | A whole side | Lit from behind while it is that side's turn |
| Button | Every action | Normal, hover, pressed, focus (purple ring), chosen (gold), disabled; gold for the main action, frameless for tools |
| Message | Inside a page | Info (purple), warning (gold), error (red), each with its icon. Nothing is left out: a long one scrolls, newest first |
| Confirmation | Something was kept | Appears below for under 3 seconds, takes no clicks |
| Empty state | A list with nothing to show | Says why, and what to do. For a hero who cannot be chosen, the actual reason |
| Wrapping row | Filters above a list | One line, or two where the width or the text size asks for it |
| Line-up | Two teams face to face | – |
| Spotlight | One hero in full | Shown when the middle is at least 820 wide |
| Turn track | Order of the picks | Done, now, still to come |
| Team faces | A team in a table row | Banned heroes crossed out |

## Artwork
- Only pictures already on the PC are shown. None is in the repository, the program or
  this document ([data policy](../data_sources.md)).
- Never stretched and never enlarged beyond the file: more of the figure is shown instead.
- The head is found from the picture's outline. For 17 heroes whose wings or weapons mislead
  this, the place is noted in `art.py` (all 394 were looked at on 2026-12-23).
- Loaded one at a time in the background; the round face stands in until then. At most 16
  artworks stay in memory.

## Movement

| What | How | Milliseconds |
|---|---|---|
| Hover, press, choosing a tile | Colours and light glide | 70 to 160 |
| A hero is entered | Artwork slides in from its side; the edge lights up in the side's colour | 240 |
| A hero is taken back | Its artwork fades | 240 |
| Final ban | Colour drains while a red line is drawn | 420 |
| Turn | The mark travels to the next pick, the title rises, light moves to the other team | 200 to 420 |
| Finished draft | The heroes step in one after another | 420 |
| Preview and hero banner | One picture dissolves into the next | 260 |
| Pages, tabs, hero details | The new content brightens and settles; the gold line travels | 200 |
| Dropdown lists, tooltips | Qt's own effects | set by Qt |

Rules for new movement:
- The state changes at once; only the drawing glides (`Blend`). Typing never waits.
- Nothing lasts longer than 420 ms, repeats or flashes. A test checks that everything ends.
- Only what moves is redrawn: two tiles, one card, the edge of a panel.
- `motion.enabled()` decides. In Settings, Display, the player chooses: follow Windows (the
  start; Settings, Accessibility, Visual effects, Animation effects), on, or off. The variable
  `DRAFTIQE7_REDUCED_MOTION=1` switches movement off whatever is chosen.
- Without movement every sign stays. A test compares the draft screen's states with and
  without it.
- Dialog windows open with Windows' own effect.

## Later screens
Recorded here, not built in M8. Each comes with the milestone that brings its content, so no
screen is designed around data that does not exist.

| Screen | With | Notes |
|---|---|---|
| Counter library | M9 | Hero tiles, spotlight |
| Suggestions in the draft | M10, M11 | Large cards with reasons, in place of the present line of text |
| Statistics | M12 | Charts with date and number of matches always visible, as reusable parts |
| Account and gear | M15 | – |
| [Settings](../product_vision.md#j-display-and-experience-settings-m13-and-each-screen-with-filters), first-start guidance | M13 | One settings screen; may begin in M6 |
| Dashboard, match history and [analytics](../product_vision.md#h-performance-analytics-m12-m12a) | M12A | One screen family, after v1.0, since it needs real matches. "My drafts" is its beginning |
| Roster as cards, playstyle with artwork | M13 | Today the roster is a table, and playstyle uses drawn emblems without heroes |

## Screen shapes
All pages share one window, so the page that needs the most width sets the limit for all, even
while it is hidden. Rows of controls therefore wrap, and extras such as the preview ask for no
width of their own. Tests check this with enlarged text too.

The shape is found from the page, not chosen by the player.

| Screen | Small | Standard | Wide | Very wide | Portrait |
|---|---|---|---|---|---|
| Roster and details | Details in place of the list | Side by side | Wider details | Details in two columns, page centred | Details below the list |
| Playstyle | One card to a row | Two | Three, limited width | As wide | One |
| My drafts | A card for each draft | Rows | Rows and the chosen draft | Its teams side by side | A card for each draft |

Where the roster list is too narrow, columns that are only read give way (element and class,
then "Recommend?"), never one with a control. On very large displays the text and cards of
these screens take a step up (`theme.is_large`, `theme.LARGE_TEXT`). The draft screen, the
library, statistics, import and settings have their own arrangements; see
[part I of the vision](../product_vision.md#i-every-screen-shape-m10-m13-and-every-new-screen).

## Live mode
The face of a running draft: one step at a time (`ui/live_view.py`). The words come from the
draft itself (`step_of`), never from a second list of steps.

| Part | What it does | Rule |
|---|---|---|
| Band | The step in large words, with the large Undo | Gold or purple, and the words name the side too |
| Team rows | Both teams, and for each hero one reason why it was taken or banned | From 140 per place and 900 high the reason stands below the hero, else a tap on it says it. The same tap corrects. Height and places follow the window, never the text |
| Their playstyle | One quiet line beside THEM, with how sure it is | A tap says why. Without a guess there is no line |
| Board | The best choice large, four smaller | One reason each. Letters give way before words do. The heading names the chosen playstyles |
| Filters | Element and class, beside the search field | Setting one shows the list at once. The filter stays for the draft, yet the next step begins with the suggestions again |
| Team Formation | After the bans: places, then danger, first target, whom to leave, start, care | "Skill" or "Habit" before each reason. Empty parts are left out. A tap on a line says where it comes from. In small windows the team rows give way |
| List | Below the board where a whole row fits | While typing it stands alone, right below the field |

- The order of the steps is one list (`OPEN` in `live_view.py`); the first open one is shown. A new
  step is one more line there, its words in `step_of`, and its part in `LiveView.fit`.
- It borrows the page's search field, filters, list, messages and note (`borrow`), so there is one of each.
- A tap enters. The rest of a double click is swallowed, also where the next step has buttons.
- Between steps the words and pictures come up within 160 ms (`STEP_MS`).
- Below 520 high only what the step needs is shown.

## Narrow windows
The window can be 640 wide: half a 1920 screen, or an upright monitor, at 150% scaling.
Where the buttons at the top right have no room, they take a line above the pages; the draft keeps its three columns,
with teams from 150 wide, and moves its turn, buttons, filters and result note to lines of
their own; cards show the small face where artwork would cut the name; line-ups stand two
to a row. Large text is treated like a narrow window: parts ask what their words need
(`cards.name_room`). `controls.keep_on_screen` keeps the window on the screen it is on.

## Smoothness
Every step of a resize paints the whole window, so what has not changed is not made again:
- Hero tiles at rest are kept pictures (`cards.Kept`, at most 14 MB a grid); only the tile
  under the mouse or chosen is drawn anew. Kept words need an opaque picture, else their
  edges are smoothed differently from the screen.
- The light around panels, the ground of buttons and the boxes of drop-downs, numbers and
  tick boxes are drawn once per size and state.
- Columns are measured when rows, filters, text or density change, never on a resize.
- A picture that covers a widget sets `WA_OpaquePaintEvent`, so nothing beneath is painted.
- A widget that shows a picture scaled to fit gives a tiny `sizeHint`, or its layout grows
  with every picture it has shown.

## Density
Normal is the app as designed; Less is chosen in Settings, Advanced, Display. It puts less room
between and inside things and never makes text smaller. No text the app draws is below 11 pt.

- Room inside standard controls: `theme._ROOM`. Gaps and margins of layouts are tightened in
  one place (`theme.tighten`); hairlines and anything over 24 stay.
- A size of a part's own: `theme.pick(comfortable, compact)`, applied again in a method
  `fit_density`, which `theme.set_density` calls.
- A part made later calls `theme.retidy(itself)` once it is complete. Do not do this with an
  event filter on the application or a style override: PySide crashed with both.
- A new density waits while a draft is on the screen, so that nothing moves there.

## Known unevenness
- The roster stays a table: it edits many heroes quickly, but shows less artwork than the draft.
- An unselected playstyle card shows only its name; the explanation appears on hover or when
  chosen, as decided in M2.
- Windows draws the frame of dialogs and the file chooser itself.
