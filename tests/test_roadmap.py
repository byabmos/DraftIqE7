"""The owner wants the roadmap to be true at all times (2026-12-24)."""

from pathlib import Path

from draftiqe7 import __version__

ROADMAP = Path(__file__).parents[1] / "ROADMAP.md"


def test_the_roadmap_names_the_current_version():
    text = ROADMAP.read_text(encoding="utf-8")
    now = text[text.index("## Now ("):text.index("## Status (")]
    versions = [line.split("|")[1].strip() for line in now.splitlines() if line.startswith("| ")]
    # 0.10.0 may stand there as 0.10
    names = {__version__, __version__.removesuffix(".0")}
    assert names & set(versions), f"{__version__} is missing from the table of ROADMAP.md"
