"""Measures what the app costs on this PC, with 394 invented heroes and pictures.

    python tools/measure.py [--heroes 394] [--keep folder] [--profile]

It makes the heroes and pictures in a temporary folder, then starts a fresh Python that
builds the app on them and reports the time and memory of: the start, opening every screen,
and a whole draft. The player's own data is never touched and nothing uses the network.
For a weak PC, limit it to two cores (Linux: taskset -c 0,1 nice -n 10 python tools/measure.py;
Windows: start /wait /b /low /affinity 3 python tools/measure.py).

Limits: no statistics, so the coach has less to weigh than with them; the picture sizes are
assumed (about 350 KB a hero, as the roughly 140 MB of real data suggest); offscreen, so the
graphics driver's share is not in it.
"""

import argparse
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

ELEMENTS = [f"Sample {name}" for name in ("Fire", "Ice", "Earth", "Light", "Dark")]
CLASSES = [f"Sample {name}" for name in ("Knight", "Warrior", "Thief", "Mage", "Ranger", "Weaver")]
WORDS = ("Attacks all enemies and stuns them for one turn. Grants allies a barrier and "
         "increases Speed. Dispels one buff and decreases Combat Readiness. ").split()
ICON_SIZE, PORTRAIT_SIZE = (128, 128), (720, 1000)


def memory() -> tuple[float, float]:
    """(memory in use now, the most so far) of this process, in MB."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in (
                    "peak", "now", "a", "b", "c", "d", "page", "peak_page")]

        counters = Counters(cb=ctypes.sizeof(Counters))
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.K32GetProcessMemoryInfo.argtypes = [
            wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        kernel.K32GetProcessMemoryInfo(
            kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
        return counters.now / 2**20, counters.peak / 2**20
    fields = dict(line.split(":", 1) for line in
                  Path("/proc/self/status").read_text(encoding="ascii").splitlines())
    return int(fields["VmRSS"].split()[0]) / 1024, int(fields["VmHWM"].split()[0]) / 1024


def picture(size: tuple[int, int], rng: random.Random) -> bytes:
    """An invented picture: blocks of colour, with enough grain to weigh like artwork."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QColor, QImage, QPainter

    width, height = size
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    side = min(width * 2 // 3, 340)
    grain = QImage(rng.randbytes(side * side * 3), side, side, side * 3,
                   QImage.Format.Format_RGB888)
    painter = QPainter(image)
    painter.drawImage((width - side) // 2, (height - side) // 2, grain)
    for _ in range(12):
        painter.fillRect(rng.randrange(width // 2), rng.randrange(height // 2), width // 3,
                         height // 4,
                         QColor(*(rng.randrange(256) for _ in range(3)), 90))
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def make_data(folder: Path, count: int) -> None:
    """Heroes, pictures and a profile whose heroes are all ready: the heaviest roster."""
    from draftiqe7.db.database import open_database
    from draftiqe7.db.repositories import ProfileRepository
    from draftiqe7.roster import Readiness

    rng = random.Random(7)
    pictures = folder / "hero_data" / "portraits"
    pictures.mkdir(parents=True)
    heroes = []
    for number in range(1, count + 1):
        entry = {"id": f"sample:{number}", "name": f"Sample Hero {number:03}",
                 "element": ELEMENTS[number % 5], "hero_class": CLASSES[number % 6],
                 "rarity": 3 + number % 3, "source": "sample",
                 "skills": [{"slot": slot, "name": f"Sample Skill {slot}",
                             "description": "Sample " + " ".join(rng.choices(WORDS, k=60))}
                            for slot in (1, 2, 3)],
                 "stats": {"Sample Attack": 900 + number % 400, "Sample Health": 5000 + number % 900,
                           "Sample Defense": 500 + number % 200, "Sample Speed": 95 + number % 30}}
        for field, size in (("icon", ICON_SIZE), ("portrait", PORTRAIT_SIZE)):
            content = picture(size, rng)
            name = f"sample{number}_{field}.png"
            (pictures / name).write_bytes(content)
            entry[field] = {"file": name, "sha256": hashlib.sha256(content).hexdigest()}
        heroes.append(entry)
    (folder / "heroes.json").write_text(json.dumps({
        "schema_version": 4, "dataset_kind": "sample", "data_version": "measure",
        "updated": "2026-01-01", "elements": ELEMENTS, "classes": CLASSES,
        "sources": [{"id": "sample", "name": "Invented", "attribution": "Invented."}],
        "heroes": heroes}), encoding="utf-8")
    connection = open_database(folder / "user.db")
    repository = ProfileRepository(connection)
    profile = repository.create("Sample profile")
    for hero in heroes:
        repository.set_readiness(profile.id, hero["id"], Readiness.READY)
    connection.close()


def run_app(folder: Path, started: float, profiled: bool) -> dict:
    """The measured part, in its own process."""
    results: dict = {"steps": []}
    mark = [started]

    def note(name: str) -> None:
        now = time.time()
        used, peak = memory()
        results["steps"].append(
            {"step": name, "seconds": now - mark[0], "mb": used, "peak": peak})
        mark[0] = time.time()

    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication

    from draftiqe7.db.database import open_database
    from draftiqe7.draft.state import Side
    from draftiqe7.models.hero import parse_content
    from draftiqe7.ui.main_window import MainWindow
    from draftiqe7.ui.theme import apply_theme

    note("Python and Qt loaded")
    app = QApplication([])
    apply_theme(app)
    catalog = parse_content((folder / "heroes.json").read_bytes(), frozenset())
    note("Hero data read")
    # A copy, so that every run begins with no draft, also in a folder that is kept.
    shutil.copyfile(folder / "user.db", folder / "run.db")
    connection = open_database(folder / "run.db")
    profiler = None
    if profiled:
        import cProfile

        profiler = cProfile.Profile()
        profiler.enable()
    window = MainWindow(connection, catalog, folder)
    window.resize(1366, 768)
    note("Main window built")
    window.show()
    app.processEvents()
    note("First screen drawn")

    def settle() -> None:
        """Until the pictures being loaded in the background have arrived and are drawn."""
        for _ in range(3):
            app.processEvents()
            window.art._pool.waitForDone()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    for index in range(window.tabs.count()):
        window.tabs.setCurrentIndex(index)
        settle()
        window.grab()
        note(f"Screen: {window.tabs.tabText(index)}")

    page = window.draft_page
    window.tabs.setCurrentWidget(page)
    page.set_first(Side.MINE)
    settle()
    note("Draft screen ready")
    times, waiting = [], [hero.id for hero in catalog.heroes]
    random.Random(3).shuffle(waiting)
    while page.target is not None and len(times) < 30 and waiting:
        before = time.perf_counter()
        steps = len(page.draft.actions)
        hero = waiting.pop()
        page.enter(hero)
        if len(page.draft.actions) == steps:
            continue
        page.advice  # work it out now, as the screen does a moment later
        app.processEvents()
        times.append(time.perf_counter() - before)
        settle()
    note(f"Whole draft of {len(times)} entries")
    results["entry_ms"] = sorted(round(t * 1000) for t in times)
    if profiler is not None:
        import pstats

        profiler.disable()
        pstats.Stats(profiler, stream=sys.stderr).sort_stats("tottime").print_stats(15)
        stats = pstats.Stats(profiler, stream=sys.stderr).sort_stats("cumulative")
        stats.print_stats(r"draftiqe7", 25)
    window.close()
    connection.close()
    return results


def report(results: dict) -> str:
    lines = [f"{'Step':32}{'seconds':>9}{'MB now':>9}{'MB peak':>9}"]
    lines += [f"{s['step']:32}{s['seconds']:9.2f}{s['mb']:9.0f}{s['peak']:9.0f}"
              for s in results["steps"]]
    start = sum(s["seconds"] for s in results["steps"][:4])
    lines.append(f"\nStart to first screen: {start:.2f} s")
    if times := results.get("entry_ms"):
        lines.append(f"Entering a hero until the advice shows: median {times[len(times) // 2]} ms, "
                     f"slowest {times[-1]} ms")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--heroes", type=int, default=394)
    parser.add_argument("--keep", type=Path, help="use this folder for the data, and keep it")
    parser.add_argument("--profile", action="store_true", help="also list the costliest calls")
    parser.add_argument("--child", nargs=2, help=argparse.SUPPRESS)
    options = parser.parse_args()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if sys.platform == "win32":  # without a screen Qt finds no fonts by itself
        os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(
            os.environ.get("SystemRoot", r"C:\Windows"), "Fonts"))
    if options.child:
        folder, started = Path(options.child[0]), float(options.child[1])
        print("RESULTS " + json.dumps(run_app(folder, started, options.profile)))
        return 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        folder = options.keep or Path(temporary)
        if not (folder / "heroes.json").exists():
            folder.mkdir(parents=True, exist_ok=True)
            print(f"Making {options.heroes} invented heroes and pictures...", flush=True)
            make_data(folder, options.heroes)
        size = sum(p.stat().st_size for p in (folder / "hero_data").rglob("*.png"))
        print(f"Pictures: {size / 2**20:.0f} MB")
        command = [sys.executable, str(Path(__file__).resolve()), "--child", str(folder),
                   str(time.time())] + (["--profile"] if options.profile else [])
        child = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
        found = [line for line in child.stdout.splitlines() if line.startswith("RESULTS ")]
        if options.profile:
            print(child.stderr)
        if child.returncode or not found:
            print(child.stderr, file=sys.stderr)
            return 1
        print(report(json.loads(found[0][8:])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
