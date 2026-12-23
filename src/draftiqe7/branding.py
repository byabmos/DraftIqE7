"""The product's names, in one place."""

from pathlib import Path

PRODUCT = "DRAFTIQᴱ⁷"  # shown to people
SLUG = "DraftIqE7"  # folders and the executable
TECHNICAL = "draftiqe7"  # package, logger and report files

# The name before the rebrand. Still needed to find data saved by those builds.
LEGACY_SLUG = "AbmosRTACoach"

ASSETS = Path(__file__).resolve().parent / "assets"
ICON = ASSETS / "icon.png"
