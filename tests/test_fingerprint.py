"""What counts as the player's data while an update is taken in."""

import pytest

from draftiqe7.db.database import open_database
from draftiqe7.ui import care, news_page, welcome
from draftiqe7.updates.fingerprint import OWN_NOTES, differences, fingerprint


@pytest.fixture
def connection(tmp_path):
    opened = open_database(tmp_path / "user.db")
    yield opened
    opened.close()


def put(connection, key, value):
    with connection:
        connection.execute("INSERT OR REPLACE INTO app_settings VALUES (?, ?)", (key, value))


def test_a_guide_that_goes_on_is_no_change_of_the_players_data(connection):
    before = fingerprint(connection)
    for key in OWN_NOTES:
        put(connection, key, "somewhere else")
    assert differences(before, fingerprint(connection)) == []


@pytest.mark.parametrize("key", ["advice_statistics:1", "rank:1", "tour_step_2", "theme", "gear:1"])
def test_every_choice_of_the_player_still_counts(connection, key):
    before = fingerprint(connection)
    put(connection, key, "changed")
    assert differences(before, fingerprint(connection)) == ["settings"]


def test_the_names_are_the_ones_the_app_writes():
    assert OWN_NOTES == {care.TOUR, care.TOUR_STEP, care.TOUR_LATE, care.NEWS_SEEN, care.GREETED,
                         welcome.SETTING, welcome.MENTIONED, news_page.APP, news_page.APP_SEEN}
