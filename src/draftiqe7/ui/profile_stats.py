"""The statistics screen inside the window: what a profile chose there is kept with it."""

import json

from draftiqe7.db.repositories import AppSettings
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.stats import StatsBook
from draftiqe7.stats.rank import RankChoice, load_rank, save_rank
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.saving import save, save_quietly
from draftiqe7.ui.stats_page import StatsPage


def _key(profile_id: int) -> str:
    return f"stats_filters:{profile_id}"


class ProfileStatsPage(StatsPage):
    def __init__(self, settings: AppSettings, book: StatsBook, catalog: HeroCatalog,
                 pictures: HeroPictures, art: ArtLoader | None = None) -> None:
        self._settings, self._profile_id = settings, None
        super().__init__(book, catalog, pictures, art, remember=self._keep_filters)
        self.rank_changed.connect(self._keep_rank)

    def load(self, profile_id: int) -> tuple[RankChoice, dict]:
        rank = load_rank(self._settings, profile_id)
        try:
            filters = json.loads(self._settings.get(_key(profile_id)) or "{}")
        except ValueError:  # damaged: the page starts unfiltered
            filters = {}
        return rank, filters

    def show_profile(self, profile_id: int, loaded: tuple[RankChoice, dict]) -> None:
        self._profile_id = profile_id
        super().show_profile(*loaded)

    def _keep_filters(self, filters: dict[str, str]) -> None:
        if self._profile_id is not None:
            save_quietly(lambda: self._settings.set(
                _key(self._profile_id), json.dumps(filters)))

    def _keep_rank(self, rank: RankChoice) -> None:
        if self._profile_id is not None:
            save(self, lambda: save_rank(self._settings, self._profile_id, rank))

    # New hero data: the window builds the page again
    def state(self) -> dict:
        return {"search": self.search.text(), "hero": self._hero_id}

    def restore(self, state: dict) -> None:
        self.search.setText(state["search"])
        if state["hero"] in self._heroes:
            self.show_hero(state["hero"])
