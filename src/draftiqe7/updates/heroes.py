"""The hero channel: heroes, versions, skills, artifacts and all pictures.

Uses the same steps as the importer on the command line, and stricter rules: a source
that is down never costs anything that is known.
"""

import hashlib
import json
import logging
import shutil
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from draftiqe7.data_pack import remove_unused_pictures, unpack
from draftiqe7.ingest import images
from draftiqe7.ingest.collect import collect, plain, refuse_losses
from draftiqe7.ingest.fetch import Fetcher, FetchError
from draftiqe7.ingest.patches import texts_current_to
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.models.hero import (
    APPROVED_SOURCES,
    INSTALLED_FILE,
    NEXT_FILE,
    PREVIOUS_FILE,
    SAMPLE,
    CatalogError,
    HeroCatalog,
    activate_hero_data,
    drop_staged,
    load_catalog,
    load_hero_database,
    parse_content,
    stage_hero_data,
)
from draftiqe7.portraits import FOLDER as PICTURES
from draftiqe7.updates.changes import compare, digest, keep_forms, keep_history, same_but_texts
from draftiqe7.updates.channel import (
    REFUSED,
    UNREACHABLE,
    Found,
    Release,
    Task,
    UpdateError,
)

FIRST_SIZE = "about 140 MB"  # of the first collection, nearly all of it pictures
SPACE = 400 * 1024 * 1024  # free disk space the first collection needs on the way
# Stored pictures are asked for again once in this many days, some each day. A prime
# number, so that somebody who plays every other day or weekly still reaches them all.
ROUND = 13

Collect = Callable[..., tuple[dict, object]]

log = logging.getLogger(LOGGER_NAME)


def _dataset(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


class HeroChannel:
    id, name = "heroes", "Heroes and pictures"
    automatic = daily = True

    def __init__(self, directory: Path, catalog: HeroCatalog,
                 approved: frozenset[str] = APPROVED_SOURCES,
                 now: Callable[[], datetime] = datetime.now, collect: Collect = collect) -> None:
        self._directory, self._approved, self._now = directory, approved, now
        self._collect = collect
        self.catalog = catalog  # what is in use; changed only on the screen's own thread
        self._staged: HeroCatalog | None = None

    # For the screen

    def release(self) -> Release | None:
        if not self.catalog.heroes:
            return None
        coverage, total = self.catalog.coverage(), len(self.catalog.heroes)
        day = texts_current_to(self.catalog)
        texts = (f"skill texts follow balance notices to {day}" if day
                 else "skill texts may be several balance changes old")
        return Release(
            self.catalog.data_version, self.catalog.updated,
            ", ".join(source.name for source in self.catalog.sources),
            f"{total} heroes, {coverage['portraits'][0]} portraits, {coverage['icons'][0]} "
            f"icons; {texts}")

    def needs_consent(self) -> bool:
        return not self.catalog.heroes

    def activate(self) -> None:
        if self._staged is None:
            raise UpdateError("Nothing is laid ready")
        activate_hero_data(self._directory)
        self.catalog, self._staged = self._staged, None

    def drop(self) -> None:
        self._staged = None
        drop_staged(self._directory)

    def earlier(self) -> str | None:
        """Read once per release, because the screen asks often."""
        try:
            stamp = (self._directory / PREVIOUS_FILE).stat().st_mtime_ns
        except OSError:
            return None
        if getattr(self, "_earlier", (None,))[0] != stamp:
            try:
                version = load_catalog(
                    self._directory / PREVIOUS_FILE, self._approved).data_version
            except CatalogError:
                version = None  # damaged: there is no way back to it
            self._earlier = stamp, version
        return self._earlier[1]

    def stamp(self) -> str:
        """Changes whenever the installed file does, whoever changed it."""
        try:
            return hashlib.sha256(
                (self._directory / INSTALLED_FILE).read_bytes()).hexdigest()
        except OSError:
            return ""

    # In the background

    def _current(self) -> HeroCatalog:
        return load_hero_database(self._directory, self._approved)[0]

    def find(self, task: Task, held: str | None) -> Found:
        current = self._current()
        self._need_space(current)
        fetch = task.fetcher(self._directory / "import_cache")
        steps = iter(range(1, 100))
        try:
            dataset, report = self._collect(
                fetch, self._now().date(),
                lambda text: task.say("Reading the sources", next(steps), 9), use_earlier=True)
        except FetchError as error:
            raise UpdateError(f"The official hero list: {plain(error)}", UNREACHABLE) from error
        except (KeyError, ValueError, TypeError, AttributeError, IndexError) as error:
            raise UpdateError(
                "The official hero list has changed its format, so it was not used") from error
        installed = _dataset(self._directory / INSTALLED_FILE) if current.heroes else {}
        keep_history(dataset, installed)
        keep_forms(dataset, installed)
        self._pictures(task, dataset, current)
        return self._lay_ready(task, dataset, installed, current, held,
                               report.failed_sources, fetch.ahead)

    def find_texts(self, task: Task) -> Found:
        """The data in use with the skill texts of the hero pages read since. From the files
        that are here: nobody is asked. If anything but skill texts would change with that, for
        example because the data came from a pack, it waits for the next check."""
        current = self._current()
        installed = _dataset(self._directory / INSTALLED_FILE) if current.heroes else {}
        fetch = Fetcher(self._directory / "import_cache", offline=True, stop=task.check)
        task.say("Taking in the skill texts")
        try:
            dataset, _ = self._collect(fetch, current.updated, lambda text: task.check(),
                                       use_earlier=True)
        except (FetchError, KeyError, ValueError, TypeError, AttributeError, IndexError):
            log.info("The files of the last check are not here, so skill texts wait for the next")
            return Found(False, current.data_version)
        keep_history(dataset, installed)
        keep_forms(dataset, installed)
        pictures = {hero["id"]: hero for hero in installed.get("heroes", [])}
        for hero in dataset["heroes"]:
            hero |= {name: pictures[hero["id"]][name] for name in ("portrait", "icon")
                     if name in pictures.get(hero["id"], {})}
        if not installed or not same_but_texts(installed, dataset):
            return Found(False, current.data_version)
        return self._lay_ready(task, dataset, installed, current, None, {}, None)

    def _lay_ready(self, task: Task, dataset: dict, installed: dict, current: HeroCatalog,
                   held: str | None, problems: dict[str, str], ahead) -> Found:
        """Check what was joined, and stage it if it says anything new."""
        facts = digest(dataset)
        if installed and facts == digest(installed):
            return Found(False, current.data_version, facts, problems=problems, ahead=ahead)
        if facts == held:
            return Found(False, current.data_version, facts, problems=problems, ahead=ahead,
                         note="The sources offer the version you went back from. It is not used "
                              "again unless you ask for it")
        self._name(dataset, current)
        task.say("Checking the new data")
        content = json.dumps(dataset, ensure_ascii=False, indent=1).encode("utf-8")
        try:
            catalog = self.check(content, current)
            changes = compare(current, catalog)
            if problems and changes.lost:
                raise UpdateError(f"{len(changes.lost)} heroes or items would lose something")
        except UpdateError as error:
            if not problems:
                raise
            # Not the sources' news, but the gap that one of them leaves.
            raise UpdateError("; ".join(f"{who}: {why}" for who, why in problems.items())
                              + f". {error}", UNREACHABLE) from error
        task.check()
        self._stage(content)
        return Found(True, catalog.data_version, facts, changes, problems, catalog, ahead=ahead)

    def check(self, content: bytes, current: HeroCatalog) -> HeroCatalog:
        """Every release passes this before it can be used, whoever started the update."""
        try:
            catalog = parse_content(content, self._approved)
            if catalog.dataset_kind == SAMPLE:
                raise CatalogError("This is invented test data, not Epic Seven data")
            refuse_losses(catalog, current)
            for hero in catalog.heroes:
                for picture in (hero.icon, hero.portrait):
                    if picture and not (self._directory / PICTURES / picture.file).exists():
                        raise CatalogError(f"A picture of {hero.name} is missing")
        except CatalogError as error:
            raise UpdateError(f"The new data was refused: {error}", REFUSED) from error
        return catalog

    def _stage(self, content: bytes) -> None:
        try:
            self._staged = stage_hero_data(self._directory, content, self._approved)
        except CatalogError as error:
            raise UpdateError(str(error)) from error

    def resume(self, task: Task) -> Found:
        """A release laid ready before the app was closed. It is checked again."""
        current = self._current()
        try:
            content = (self._directory / NEXT_FILE).read_bytes()
        except OSError as error:
            raise UpdateError("The update that was laid ready is gone") from error
        catalog = self.check(content, current)
        self._stage(content)
        return Found(True, catalog.data_version, digest(json.loads(content)),
                     compare(current, catalog), payload=catalog)

    def find_earlier(self, task: Task) -> Found:
        current = self._current()
        try:
            content = (self._directory / PREVIOUS_FILE).read_bytes()
            catalog = parse_content(content, self._approved)
        except (OSError, CatalogError) as error:
            raise UpdateError("The earlier version cannot be read any more") from error
        self._stage(content)
        return Found(True, catalog.data_version, digest(json.loads(content)),
                     compare(current, catalog), payload=catalog,
                     leaving=digest(_dataset(self._directory / INSTALLED_FILE)))

    def find_in_pack(self, task: Task, pack: Path) -> Found:
        """A data pack from another PC of the household, chosen by the player."""
        task.say("Reading the data pack")
        current = self._current()
        try:
            content = unpack(self._directory, pack, self._approved)
            catalog = parse_content(content, self._approved)
        except CatalogError as error:
            raise UpdateError(str(error)) from error
        facts = digest(json.loads(content))
        if current.heroes and facts == digest(_dataset(self._directory / INSTALLED_FILE)):
            return Found(False, current.data_version, facts,
                         note="The pack holds the same data that is in use")
        task.check()
        self._stage(content)
        return Found(True, catalog.data_version, facts, compare(current, catalog),
                     payload=catalog)

    def tidy(self, task: Task) -> None:
        remove_unused_pictures(self._directory)
        fetch = Fetcher(self._directory / "import_cache", offline=True)
        for hero in self._current().heroes:
            task.check()
            for kind, picture in (("icon", hero.icon), ("portrait", hero.portrait)):
                if picture:  # the copy in the download cache is not needed any more
                    for url in images.addresses(hero.id, kind):
                        fetch.forget(url)

    def _need_space(self, current: HeroCatalog) -> None:
        if not current.heroes:
            free = shutil.disk_usage(self._directory).free
            if free < SPACE:
                raise UpdateError(
                    f"Only {free // 2**20} MB are free on the disk. The first collection needs "
                    f"{SPACE // 2**20} MB on the way")

    def _pictures(self, task: Task, dataset: dict, current: HeroCatalog) -> None:
        """Only new, missing and changed pictures are downloaded."""
        folder = self._directory / PICTURES
        here = images.stored(current, folder)
        today = self._now().toordinal()
        # Not held back, so that a first collection that is stopped goes on where it was.
        fetch = task.fetcher(self._directory / "import_cache", hold=False)

        def look_again(hero_id: str) -> bool:
            return sum(hero_id.encode()) % ROUND == today % ROUND

        task.say("Checking the pictures")
        try:
            chosen = images.download(
                fetch, dataset["heroes"], refresh=False, here=here, look_again=look_again,
                done=lambda count, total: task.say("Checking the pictures", count, total))
        except FetchError as error:
            raise UpdateError(f"The picture server: {plain(error)}", UNREACHABLE) from error
        report = images.ImageReport()
        images.store(chosen, dataset["heroes"], folder, report, task.check)

    def _name(self, dataset: dict, current: HeroCatalog) -> None:
        """Two releases of one day must not have the same version."""
        taken = {current.data_version, self.earlier()}
        base, number = dataset["data_version"], 2
        while dataset["data_version"] in taken:
            dataset["data_version"] = f"{base}.{number}"
            number += 1
