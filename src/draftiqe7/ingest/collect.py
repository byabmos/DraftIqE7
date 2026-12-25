"""Asking every source and joining the answers. Used by the app and by the command line."""

import logging
from datetime import date

from draftiqe7.ingest.adapters import ADAPTERS, Names, guide_names, smilegate
from draftiqe7.ingest.fetch import Fetcher, FetchError, Missing, NotApproved
from draftiqe7.ingest.forms import join
from draftiqe7.ingest.merge import Report, merge
from draftiqe7.ingest.notices import remember
from draftiqe7.ingest.patches import apply
from draftiqe7.ingest.skillpages import PageStore
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.models.hero import CatalogError, HeroCatalog

MAX_LOSS = 0.02  # refuse a release that loses more heroes than this
# What a source leads to that is down, or that has changed its format.
BROKEN = (FetchError, KeyError, ValueError, TypeError, AttributeError, IndexError)

log = logging.getLogger(LOGGER_NAME)


def plain(error: Exception) -> str:
    """The reason in words for the player. The details go to the log."""
    if isinstance(error, NotApproved):
        return "it sent the app to an address that is not approved"
    if isinstance(error, Missing):
        return "it no longer offers its file"
    if isinstance(error, FetchError):
        return "it could not be reached"
    return "it has changed its format"


def collect(fetch: Fetcher, today: date, say=print, *,
            use_earlier: bool = False) -> tuple[dict, Report]:
    """The joined dataset. The official list is needed; any other source may be missing.

    With use_earlier the last usable files of a missing source stand in for it, so that
    nothing known is lost while it is down.
    """
    say("Reading the official hero list")
    official = smilegate(fetch)
    fetch.accept()
    heroes = Names({code: hero["name"] for code, hero in official.heroes.items()})
    artifacts = Names({code: item["name"] for code, item in official.artifacts.items()})
    others, failed = [], {}
    for adapter in ADAPTERS:
        try:
            others.append(adapter(fetch, heroes, artifacts))
            fetch.accept()
            say(f"Read {others[-1].source['name']}: {len(others[-1].heroes)} heroes")
        except BROKEN as error:
            # One source being down or changing its format must not stop the rest.
            fetch.discard()
            log.warning("Source %s failed: %s: %s", adapter.__name__, type(error).__name__, error)
            say(f"SKIPPED {adapter.__name__}: {type(error).__name__}: {error}")
            failed[adapter.__name__] = plain(error)
            if use_earlier:
                try:
                    others.append(adapter(fetch.earlier(), heroes, artifacts))
                    failed[adapter.__name__] += ", so its last usable files are used"
                except BROKEN:
                    failed[adapter.__name__] += " and nothing from it was kept"

    def names(code: str) -> list[str] | None:
        found = guide_names(fetch, code)
        return guide_names(fetch.earlier(), code) if found is None and use_earlier else found

    dataset, report = merge(official, others, today, names)
    fetch.accept()
    pages = PageStore(fetch.folder).pages(hero["id"] for hero in dataset["heroes"])
    if pages:
        say("Taking the skill texts of the hero pages")
        join(dataset, {hero: page for hero, (page, _) in pages.items()})
    say("Bringing skill texts up to the latest balance notices")
    report.patches = apply(dataset, remember(
        fetch, [notice for data in others for notice in data.notices]),
        {hero: day for hero, (_, day) in pages.items()})
    for data in others:
        report.unread_notices += data.unread
        if data.unread:
            failed.setdefault(data.source["id"], "a balance notice could not be read")
    report.failed_sources = failed
    return dataset, report


def refuse_losses(new: HeroCatalog, old: HeroCatalog) -> None:
    """A sudden drop means a broken source, not heroes leaving the game."""
    if old.heroes and len(new.heroes) < len(old.heroes) * (1 - MAX_LOSS):
        raise CatalogError(
            f"Only {len(new.heroes)} heroes instead of {len(old.heroes)}; nothing was changed")
    kinds = {"artifacts": "artifacts", "exclusive equipment": "exclusive_equipment",
             "effects": "effects"}
    before, after = ({label: known for label, (known, _) in catalog.coverage().items()} | {
        label: len(getattr(catalog, name) or ()) for label, name in kinds.items()}
        for catalog in (old, new))
    for label, known in before.items():
        if after[label] < known * (1 - MAX_LOSS):
            raise CatalogError(
                f"Known {label} fell from {known} to {after[label]}; nothing was changed")
