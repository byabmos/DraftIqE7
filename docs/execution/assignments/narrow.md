# Narrow windows (T23, for 0.9.2)
Worktree wt/d1, branch work/d1 (first bring it to the development head).
The least width of the window is 861. An upright 1080p monitor at 150% scaling is 720 wide, half of 1920x1080 at
150% is 640, so the window runs off the screen. The owner uses such a monitor and wants every screen to work.
1. Bring the least width to 640 or less on all seven pages, the draft page first (`ui/draft_page.py` is yours
   for this). Nothing may be cut off, overlap or scroll sideways; what no longer fits moves to a second line or
   shows its icon with a tooltip. Entering a pick, the suggestions and both teams stay visible in a draft.
2. Text at 150% inside the app in a small window (1000x640) cuts names on the draft page: repair it.
3. On first start, and after a monitor is unplugged or turned, the window must fit the screen it is on.
4. The layout from 861 upwards stays as it is; compare pictures before and after.
5. Look at the review, report and access dialogs, which nobody has looked at yet, at 640, 720 and 1080 wide.
Check by eye: 640x1040, 720x1240, 864x1500, 1000x640, 1080x1880, 1366x768, 1920x1040.
Do not make resizing slower: `smooth.py` before and after. Tests for the least width of every page.
