# Smooth in every size (T22, for 0.9.1)
Worktree wt/d1, branch work/d1 (bring it to the development head first). The owner (2026-12-24): smooth and well
made on every screen, vertical and horizontal, small and big, also while resizing, animations included. They
use a 1080p monitor turned upright now (1080x1920) and a 4K monitor.

Measured with `smooth.py` and `prof.py` in the session's scratch folder (each step paints twice there, so a real
drag costs roughly half): Draft 48 ms, Roster 64 ms, Library 41 ms, Statistics 35 ms, Settings 29 ms in the
median; Draft at 4K about 300 ms. Causes found:
1. `ui/cards.py` HeroTile.paint and HeroCard.paintEvent draw everything anew. Keep finished pictures of tiles
   and cards (key: hero, size, scale, state, remark, density; bounded memory, at most about 30 MB) and only
   draw what moves (hover, marked) on top.
2. Roster: `sizeHintForColumn` asks all 394 rows on every step, and Python's `_ThemeStyle.sizeFromContents`
   is called 3,000 times a step. Measure columns only when content, font or density change; avoid the Python
   override where Qt's own answer is right.
3. `controls.colour` and `motion.mix` make new colours every time: remember them.
4. Layout changes between shapes: only when the shape really changes, without flicker or jumps, keeping the
   place in the list, the marked hero and the focus.
Targets on this machine, measured the same way and with one paint a step: median under 16 ms and 95% under 33
ms on every page from 1000x640 to 1920x1080 and 1080x1880; under 50 ms at 4K; tab change under 30 ms;
scrolling under 10 ms; hover, chosen hero and page animations without a frame over 33 ms. Report before and
after for each page. If a target cannot be met, say why.
Also check by eye, at 1080x1880 and 1080x1920 above all, then 1920x1080, 3840x2160, 2160x3840, 2560x1440, 864x1500 and the
smallest size, at 100, 150 and 200% scaling: all seven pages, My drafts, hero details, review, dialogs. The
window's least width (861) must fit an upright 1080p monitor at 125% (864).
No change in look or function; pictures before and after must agree but for pixels of rounding. All tests stay
green; add a test that counts repaints or measurements instead of time where possible.
