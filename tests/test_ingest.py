"""The importer, run on small invented files laid out like each real source."""

import io
import json
import urllib.error
from datetime import date

import pytest

from draftiqe7.data_pack import install_pack, remove_unused_pictures
from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.ingest import __main__ as cli
from draftiqe7.ingest import images
from draftiqe7.ingest.adapters import Names, awakenings, clean, day, fill, key, label
from draftiqe7.ingest.fetch import Fetcher, FetchError, Missing
from draftiqe7.ingest.merge import originals, specialty_bonuses
from draftiqe7.ingest.rta import E7META_URL, e7meta_stats
from draftiqe7.ingest.texts import EffectFinder, fill_holes, refresh, says_the_same, words
from draftiqe7.models.hero import CatalogError, load_hero_database
from draftiqe7.models.rta_stats import HeroRecord, StatsSnapshot, check
from draftiqe7.portraits import FOLDER
from draftiqe7.roster import Readiness
from test_hero_ui import png

TODAY = date(2026, 6, 1)


def official(code, name, element="fire", job="warrior", grade="5"):
    return {"code": code, "name": name, "attribute_cd": element, "job_cd": job, "grade": grade}


def stats_entry(code, name, **changes):
    return {
        "code": code, "name": name, "attribute": "fire", "role": "warrior", "rarity": 5,
        "zodiac": "ram", "ex_equip": [],
        "calculatedStatus": {"lv60SixStarFullyAwakened": {
            "atk": 1000, "hp": 6000, "def": 600, "spd": 110, "chc": 0.15, "chd": 1.5,
            "dac": 0.03, "eff": 0, "efr": 0}}, **changes}


def skill(name, **changes):
    return {"name": name, "description": "Attacks the **enemy**.", "effects": [],
            "upgrades": [{"level": 1, "text": "+5% damage"}], **changes}


@pytest.fixture
def web():
    """Every file the importer asks for, by the end of its address."""
    return {
        "epic7_hero.json": {"en": [
            official("c1901", "Testa"), official("c2901", "Dark Testa", "dark"),
            official("c3902", "Novi", "aether", "manauser", "3"),
            official("c4902", "Better Thing", "aether", "manauser", "3"),
            official("c0001", "Merced"), official("c0002", "Merced"),
            official("c1005", "Merced")]},
        "epic7_artifact.json": {"en": [
            {"code": "efw99", "name": "Test Ring"}, {"code": "est1f", "name": "Charm"},
            {"code": "ef999", "name": None}]},
        "herodata.json": {"a": stats_entry("c1901", "Testa", ex_equip=[
            {"stat": {"type": "acc", "value": 0.08}}]),
            "b": stats_entry("c2901", "Dark Testa", attribute="dark"),
            "c": stats_entry("c3902", "Novi", attribute="aether", role="manauser", rarity=3),
            "d": stats_entry("c0002", "Merced"), "m": stats_entry("m0001", "Monster")},
        "artifactdata.json": {"x": {"code": "efw99", "rarity": 5, "role": "warrior"}},
        "public/data/skills.json": {"fetchedAt": "2026-05-01", "heroes": {
            "c1901": [
                skill("Hit", soulburn="More. (-10 souls)"),
                skill("Wait", cooldown="Passive", effects=[{"name": "Stun", "text": "Stops."}]),
                skill("Big", cooldown="4 Turns")]},
            "exclusive": {}},
        "feed.json": {"balance": {"date": "2026-05-20", "changes": [
            {"code": "c1901", "details": [{"skill": "Big", "after": "(Edited) Hits all."}]}]}},
        "public/data/index.json": {"periods": ["2026-05-28"]},
        "gear.json": {"artifacts": {"efw99": {
            "grade": 5, "description": "Adds @, then @@.",
            "values": [{"level1": "5%", "max": "10%"}, {"level1": "1%", "max": "2%"}]}}},
        "stove_imprints.json": {"heroes": {"c1901": {"positions": [0, 1, 0, 1], "imprints": {
            "liberacao": {"tipo": "res", "graus": [["B", 0.06], ["SSS", 0.18]]},
            "concentracao": {"tipo": "att", "graus": [["B", 30]]}}}}},
        "hero_fixes_2026_10_27.json": {"_meta": {"generated_at": "2026-05-02"}, "heroes": [
            {"hero_code": "c2901", "skills": {"S1": {"name": "Alt", "description": "Hits."}}}]},
        "hero-adjustments.json": [{"patchDate": "2026-03-01", "entries": [
            {"type": "Hero", "name": "TESTA"}, {"type": "Hero", "name": "Nobody"}]}],
        "main/heroes.json": [{
            "skill1": "", "skill2": "", "skill3": "",
            "name": "Testa", "stars": "5", "zodiac": "Taurus", "releasedOn": "2025-02-01",
            "statEE": "Effectiveness,16%", "skill1EE": ["Hits harder."], "skill2EE": [],
            "skill3EE": []}],
        "main/artifacts.json": [],
        "buffs.json": [{"name": "stun", "type": "debuff", "description": "Stops the target."}],
        "HeroDatabase.json": {"testa": {
            "id": "c1901", "name": "Testa", "rarity": 5, "attribute": "fire", "role": "warrior",
            "zodiac": "ram"}, "later": {
            "id": "c9999", "name": "Unreleased", "rarity": 5, "attribute": "", "role": "",
            "zodiac": ""}},
        "covenant.json": [], "mystic.json": [],
        "stats.json": {
            "season": "Test", "players": 10, "since": "2026-05-01", "until": "2026-05-20",
            "battles": 500, "heroes": {
                "c1901": {"pick": 300, "played": 250, "win": 150, "ban": 50, "preban": 20,
                          "first": 10},
                "m0001": {"pick": 1, "played": 1, "win": 0, "ban": 0, "preban": 0, "first": 0}}},
    }


@pytest.fixture
def fetcher(web, tmp_path):
    def download(url):
        for ending, content in web.items():
            if url.endswith(ending):
                return content if isinstance(content, bytes) else json.dumps(content).encode()
        raise Missing(url)

    return Fetcher(tmp_path / "cache", download=download, sleep=lambda seconds: None)


def collect(fetcher):
    said = []
    dataset, report = cli.collect(fetcher, TODAY, said.append)
    return {hero["name"]: hero for hero in dataset["heroes"]}, dataset, report, said


# Joining the sources


def test_only_officially_listed_heroes_are_playable_and_each_appears_once(fetcher):
    heroes, _, report, _ = collect(fetcher)
    assert sorted(heroes) == ["Better Thing", "Dark Testa", "Merced", "Novi", "Testa"]
    assert heroes["Merced"]["id"] == "e7:c1005"
    assert heroes["Merced"]["stats"]["Attack"] == 1000  # listed there under another code
    assert report.not_playable == {
        "fribbels": ["Monster (m0001)"], "ceciliabot": ["Unreleased (c9999)"]}
    assert report.unmatched == {"sidekick": ["Nobody"]}


def test_every_fact_names_its_source(fetcher):
    heroes, *_ = collect(fetcher)
    testa = heroes["Testa"]
    came = testa["provenance"]
    assert (came["name"], came["stats"], came["skills"], came["imprints"], came["released"]) == (
        "smilegate", "fribbels", "e7meta", "epicsevenbuilds", "sidekick")
    assert heroes["Dark Testa"]["provenance"]["skills"] == "excoff"


def test_disagreements_are_reported_not_hidden(fetcher):
    heroes, _, report, _ = collect(fetcher)
    assert heroes["Testa"]["zodiac"] == "Aries"
    assert any("Sidekick" in note and "Taurus" in note for note in heroes["Testa"]["notes"])
    assert len(report.disagreements) == 1


def test_missing_facts_are_reported_and_not_invented(fetcher):
    heroes, _, report, _ = collect(fetcher)
    assert "skills" not in heroes["Novi"]
    assert "Novi" in report.missing["skills"]
    assert "Better Thing" in report.missing["stats"]


def test_skills_are_read_in_full(fetcher):
    heroes, dataset, *_ = collect(fetcher)
    hit, wait, big = heroes["Testa"]["skills"]
    assert hit["description"] == "Attacks the enemy."
    assert hit["soulburn"].startswith("More")
    assert (hit["passive"], wait["passive"], big["cooldown"]) == (False, True, 4)
    assert hit["cooldown"] == 0 and "cooldown" not in wait
    stun = next(e for e in dataset["effects"] if e["id"] == wait["effects"][0])
    assert (stun["name"], stun["kind"]) == ("Stun", "debuff")  # kind from another source


def test_a_patch_newer_than_the_texts_is_pointed_out(fetcher):
    heroes, *_ = collect(fetcher)
    assert any("2026-05-20" in n and "Big is now: Hits all." in n
               for n in heroes["Testa"]["notes"])
    assert heroes["Testa"]["changes"] == ["2026-03-01", "2026-05-20"]


def test_artifacts_get_the_right_numbers_and_materials_are_left_out(fetcher):
    _, dataset, *_ = collect(fetcher)
    assert [a["name"] for a in dataset["artifacts"]] == ["Test Ring"]
    assert dataset["artifacts"][0]["effect"] == "Adds 5% (max 10%), then 1% (max 2%)."
    assert dataset["artifacts"][0]["hero_class"] == "Warrior"


def test_versions_are_linked_to_their_original(fetcher):
    heroes, *_ = collect(fetcher)
    assert heroes["Dark Testa"]["version_of"] == "e7:c1901"
    assert heroes["Better Thing"]["version_of"] == "e7:c3902"  # specialty change, by number
    assert "version_of" not in heroes["Testa"]
    chain = {"c1": {"name": "Ana"}, "c2": {"name": "Big Ana"}, "c5": {"name": "Very Big Ana"},
             "c6": {"name": "Banana"}}
    assert originals(chain) == {"c2": "c1", "c5": "c1"}


def test_a_new_element_passes_through(fetcher):
    heroes, dataset, *_ = collect(fetcher)
    assert heroes["Novi"]["element"] == "Aether"
    assert dataset["elements"][-1] != "Fire"


@pytest.mark.parametrize("broken", ["HeroDatabase.json", "public/data/skills.json"])
def test_one_broken_source_does_not_stop_the_rest(fetcher, web, broken):
    web[broken] = {"changed": "layout"}
    heroes, _, _, said = collect(fetcher)
    assert len(heroes) == 5
    assert any("SKIPPED" in line for line in said)


def test_without_the_official_list_nothing_is_built(fetcher, web):
    del web["epic7_hero.json"]
    with pytest.raises(FetchError):
        collect(fetcher)


# Skill texts: which are current, and what they mention


OLD = ("Attacks the enemy with a silver lance, with a 35% chance to decrease Defense for 1 turn, "
       "before increasing Speed of the caster. A critical hit stuns whoever stands behind it "
       "until morning, and briefly blinds its nearest neighbour.")
NEW = ("Attacks the enemy with a silver lance, with a {{variable}} chance to decrease Defense for "
       "2 turns, before increasing Speed of all allies. A critical hit stuns whoever stands "
       "behind it until morning, and briefly blinds its nearest neighbour.")
OTHER = "After dispelling all buffs from every foe, recovers Health of the ally with the least."


def test_an_outdated_text_is_replaced_and_its_changing_number_kept():
    changes, report = refresh({("A", 1): OLD, ("B", 1): OTHER}, [NEW, OTHER], {})
    assert changes == {("A", 1): NEW.replace("{{variable}}", "35%")}
    assert (report.confirmed, report.updated) == (1, ["A, skill 1"])


def test_a_less_similar_text_needs_a_third_source():
    old, new = "Strikes the weakest foe with a heavy lance for 1 turn.", (
        "Strikes the weakest foe with a heavy lance and heals.")
    assert refresh({("A", 1): old}, [new], {})[0] == {}
    assert refresh({("A", 1): old}, [new], {("A", 1): [new]})[0] == {("A", 1): new}


def test_texts_that_only_differ_in_small_words_are_left_alone():
    assert says_the_same(words("Attacks an enemy by 35%."), words("Attack the enemy by {{x}}."))
    assert not says_the_same(words("Attacks by 35%."), words("Attacks by 40%."))
    assert not says_the_same(words("Attacks."), words("Attacks twice."))


def test_a_match_that_is_not_certain_changes_nothing():
    rival = NEW.replace("all allies", "a random ally")  # two candidates, equally close
    changes, report = refresh({("A", 1): OLD}, [NEW, rival], {})
    assert changes == {} and report.unsettled == ["A, skill 1"]
    # A third source says the newer text belongs to someone else.
    witnesses = {("A", 1): [OLD], ("Z", 1): [NEW.replace("{{variable}}", "35%")]}
    changes, report = refresh({("A", 1): OLD, ("Z", 1): OTHER}, [NEW], witnesses)
    assert changes == {} and "A, skill 1" in report.unsettled
    changes, report = refresh({("A", 1): OTHER}, [NEW], {})
    assert changes == {} and report.single == ["A, skill 1"]


def test_a_number_is_never_guessed():
    assert fill_holes("Hits by {{variable}}.", "Hits by 5%.") == "Hits by 5%."
    assert fill_holes("Hits by {{variable}} and {{variable}}.", "Hits by 5%.") is None
    assert fill_holes("Hits. Heals by {{variable}}.", "Hits.") is None


def test_effects_are_recognised_in_the_games_own_phrases():
    finder = EffectFinder(["Increase Attack", "Increase Attack (Greater)", "Dispel", "Cleanse",
                           "Stun", "Immortal", "Healing", "Speed", "Target"])
    assert finder.find("Grants increased Attack (Greater) to the caster.") == [
        "Increase Attack (Greater)"]
    assert finder.find("Dispels all debuffs from the caster and stuns the target.") == [
        "Cleanse", "Stun"]
    assert finder.find("Dispels one buff, grants immortality and recovers Health.") == [
        "Dispel", "Healing", "Immortal"]
    assert finder.find("Damage increases with the caster's Speed.") == []


def test_newer_texts_reach_every_hero_the_same_way(fetcher, web):
    web["skills.json"] = web.pop("public/data/skills.json")
    web["skills.json"]["heroes"]["c1901"][0]["description"] = OLD
    web["skills.json"]["heroes"]["c4902"] = [skill("One"), skill("Two"), skill("Three")]
    web["skills.json"]["heroes"]["c4902"][1]["description"] = OLD  # shared by both heroes
    web["batch_skills_02.json"] = {NEW: "x"}
    heroes, *_ = collect(fetcher)
    for name, slot in (("Testa", 0), ("Better Thing", 1)):
        changed = heroes[name]["skills"][slot]
        assert "all allies" in changed["description"] and "35%" in changed["description"]
        assert changed["source"] == "epicsevenbuilds"
        assert any("out of date" in note for note in heroes[name]["notes"])


def test_missing_skill_names_come_from_the_guide(fetcher, web):
    web["public/data/skills.json"]["heroes"]["c1901"][0]["name"] = ""
    web["2026-05-28/hero/c1901.json"] = {"skills": ["First", "Second", "Third"]}
    heroes, *_ = collect(fetcher)
    assert [s["name"] for s in heroes["Testa"]["skills"]] == ["First", "Wait", "Big"]


def test_specialty_bonuses_are_separated_from_the_skill():
    skills = [{"name": "Light Step", "description": "Attacks the enemy."}]
    text = "Attacks the enemy. When using Light Step, heals by 5%."
    assert specialty_bonuses(skills, {1: text}) == ["Skill 1: When using Light Step, heals by 5%."]
    assert specialty_bonuses(skills, {1: "Attacks the enemy."}) == []


# Small rules


def test_text_rules():
    assert clean("A **b** ++c++ --d-- e-f\u00a0 \r\n") == "A b c d e-f"
    assert clean("** **") is None
    assert (day("2025-1-2"), day("2022-11-31"), day("soon")) == ("2025-01-02", None, None)
    assert key("Baal & Sézan!") == "baalsezan"
    assert (label("wind", {"wind": "Earth"}), label("new_one", {}), label("", {})) == (
        "Earth", "New One", None)
    assert Names({"c1": "Jack-O'"}).code("jack o") == "c1"
    with pytest.raises(IndexError):
        fill("@@", [{"level1": "1", "max": "2"}])


def test_awakening_bonuses():
    steps = awakenings("warrior", "ram")
    assert steps[0]["effect"] == "Defense +3%, Attack +20, Health +60"
    assert steps[2]["effect"].startswith("Improves a skill")
    assert steps[3]["effect"] == "Speed +4, Attack +30, Health +80"
    assert awakenings("warrior", "twins") is None  # not in the table, so not guessed


# Fetching


def answer(code, retry=None):
    headers = {"Retry-After": retry} if retry else {}
    return urllib.error.HTTPError("https://x", code, "", headers, io.BytesIO())


def test_busy_servers_are_given_time(tmp_path):
    replies, waited = [answer(429, "7"), answer(503), b"ok"], []

    def download(url):
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    fetch = Fetcher(tmp_path, download=download, sleep=waited.append)
    assert fetch.get("https://x/a") == b"ok"
    assert waited == [7, 14]
    assert Fetcher(tmp_path, offline=True).get("https://x/a") == b"ok"  # kept for offline use


def test_failures_are_told_apart(tmp_path):
    def failing(error):
        def download(url):
            raise error
        return Fetcher(tmp_path, download=download, sleep=lambda s: None)

    with pytest.raises(Missing):
        failing(answer(404)).get("https://x")
    with pytest.raises(FetchError, match="401"):
        failing(answer(401)).get("https://x")
    with pytest.raises(FetchError, match="Gave up"):
        failing(urllib.error.URLError("down")).get("https://x")
    with pytest.raises(FetchError, match="HTTPS"):
        failing(answer(404)).get("http://x")
    with pytest.raises(FetchError, match="cache"):
        Fetcher(tmp_path, offline=True).get("https://never")


# The whole command


@pytest.fixture
def run(fetcher, web, tmp_path, monkeypatch):
    web["c1901_s.png"] = png("red")
    web["portrait/c1901.png"] = png("blue")
    web["c2901_s.png"] = png("red")  # the same picture for another hero
    web["c3902_s.png"] = b"not a picture"
    monkeypatch.setattr(cli, "Fetcher", lambda *args, **options: fetcher)
    home = tmp_path / "home"

    def _run(*arguments):
        return cli.main(["--output", str(home), *map(str, arguments)])

    _run.home = home
    return _run


def report_of(home):
    return json.loads((home / "hero_data" / "import_report.json").read_text(encoding="utf-8"))


def test_import_installs_data_and_pictures_and_reports_gaps(run):
    assert run() == 0
    catalog, problem = load_hero_database(run.home)
    assert problem is None and catalog.data_ready
    assert len(catalog.heroes) == 5
    pictures = report_of(run.home)["pictures"]
    assert pictures["found"] == {"icon": 2, "portrait": 1}
    assert pictures["duplicates"] == ["Dark Testa = Testa"]
    assert pictures["unreadable"] == ["Novi"]
    assert "Merced" in pictures["missing"]["portrait"]


def test_a_sudden_loss_of_heroes_or_facts_is_refused(run, web):
    assert run() == 0
    before = (run.home / "hero_data" / "heroes.json").read_bytes()
    kept = web["epic7_hero.json"]
    web["epic7_hero.json"] = {"en": kept["en"][:2]}
    assert run() == 1
    web["epic7_hero.json"] = kept
    web["public/data/skills.json"] = {}  # a source that stopped working
    assert run() == 1
    assert (run.home / "hero_data" / "heroes.json").read_bytes() == before
    assert run("--allow-less") == 0


def test_the_users_choices_survive_an_import(run):
    run.home.mkdir()
    connection = open_database(run.home / "user.db")
    repo = ProfileRepository(connection)
    repo.set_readiness(repo.create("Me").id, "e7:c1901", Readiness.READY)
    connection.close()
    before = (run.home / "user.db").read_bytes()
    assert run() == 0
    assert (run.home / "user.db").read_bytes() == before


def test_the_users_own_pictures_take_priority(run, tmp_path):
    folder = tmp_path / "mine" / "deeper"
    folder.mkdir(parents=True)
    (folder / "Dark Testa.png").write_bytes(png("green"))
    (folder / "c0002_s.png").write_bytes(png("yellow"))  # an old code of Merced
    (folder / "Someone.png").write_bytes(png("black"))
    (folder / "notes.txt").write_text("ignored")
    assert run("--pictures-from", tmp_path / "mine") == 0
    heroes = {hero.name: hero for hero in load_hero_database(run.home)[0].heroes}
    assert heroes["Dark Testa"].portrait and heroes["Merced"].icon
    assert report_of(run.home)["pictures"]["unmatched"] == ["Someone.png"]
    assert run("--pictures-from", tmp_path / "missing") == 1


def test_a_changed_picture_is_a_new_file_and_unused_ones_are_removed(run, web):
    folder = run.home / FOLDER
    assert run() == 0
    (folder / "my own file.png").write_bytes(b"keep")
    first = {path.name for path in folder.iterdir()}
    web["portrait/c1901.png"] = png("white")
    assert run("--refresh-pictures") == 0
    assert first <= {path.name for path in folder.iterdir()}  # the previous release needs them
    web["portrait/c1901.png"] = png("black")
    assert run("--refresh-pictures") == 0
    left = {path.name for path in folder.iterdir()}
    assert "my own file.png" in left and not first <= left
    assert remove_unused_pictures(run.home) == 0


def test_a_pack_moves_everything_to_another_pc(run, tmp_path):
    pack = tmp_path / "pack.zip"
    assert run("--pack", pack) == 0
    other = tmp_path / "other"
    catalog = install_pack(other, pack)
    assert catalog == load_hero_database(run.home)[0] == load_hero_database(other)[0]
    names = {path.name for path in (run.home / FOLDER).iterdir()}
    assert {path.name for path in (other / FOLDER).iterdir()} == names


# RTA statistics


def test_match_statistics_are_read_and_monsters_left_out(fetcher):
    snapshot = e7meta_stats(fetcher, frozenset({"e7:c1901"}))
    assert snapshot.battles == 500
    record = snapshot.heroes["e7:c1901"]
    rate, margin = record.win_rate()
    assert rate == 0.6 and 0.05 < margin < 0.07
    assert E7META_URL.startswith("https://")


@pytest.mark.parametrize("record", [
    HeroRecord(10, 10, 11, 0, 0, 0), HeroRecord(10, 5, 1, 1, 0, 0),
    HeroRecord(10, 10, 1, 0, 0, 11), HeroRecord(10, 10, -1, 0, 0, 0),
    HeroRecord(5000, 5000, 1, 0, 0, 0),
])
def test_impossible_statistics_are_refused(record):
    snapshot = StatsSnapshot("s", "season", "players", TODAY, TODAY, 100, {"e7:c1": record})
    with pytest.raises(CatalogError):
        check(snapshot, frozenset({"e7:c1"}))


def test_a_small_sample_has_no_win_rate():
    assert HeroRecord(50, 50, 40, 0, 0, 0).win_rate() is None


def test_picture_addresses_use_the_official_server():
    assert all("onstove.com" in address for address in images.KINDS.values())
