"""A data pack comes from outside the app, so it is not trusted."""

import json
import zipfile

import pytest

from draftiqe7 import data_pack
from draftiqe7.data_pack import install_pack, make_pack
from draftiqe7.models.hero import CatalogError, load_hero_database
from hero_datasets import add_image, dataset, verified
from test_hero_ui import png

APPROVED = frozenset({"test-source"})


def write(path, data, **files):
    with zipfile.ZipFile(path, "w") as pack:
        pack.writestr("heroes.json", json.dumps(data))
        for name, content in files.items():
            pack.writestr(name, content)
    return path


def with_picture(tmp_path):
    data = verified()
    data["heroes"][0]["portrait"] = add_image(tmp_path / "elsewhere", "a.png", png("red"))
    return data


def test_only_named_pictures_are_taken(tmp_path):
    pack = write(tmp_path / "p.zip", with_picture(tmp_path), **{
        "portraits/a.png": png("red"), "portraits/extra.exe": b"x", "../evil.txt": b"x",
        "user.db": b"x"})
    home = tmp_path / "home"
    install_pack(home, pack, APPROVED)
    found = {p.relative_to(home).as_posix() for p in home.rglob("*") if p.is_file()}
    assert found == {"hero_data/heroes.json", "hero_data/portraits/a.png"}
    assert not (tmp_path / "evil.txt").exists()


def test_a_pack_without_its_pictures_still_installs(tmp_path):
    install_pack(tmp_path / "home", write(tmp_path / "p.zip", with_picture(tmp_path)), APPROVED)
    assert load_hero_database(tmp_path / "home", APPROVED)[0].data_ready


@pytest.mark.parametrize("problem", ["picture", "sample", "source", "not a zip", "empty", "big"])
def test_a_bad_pack_changes_nothing(tmp_path, monkeypatch, problem):
    home, pack = tmp_path / "home", tmp_path / "p.zip"
    install_pack(home, write(pack, verified()), APPROVED)
    before = (home / "hero_data" / "heroes.json").read_bytes()
    approved = APPROVED
    if problem == "picture":
        write(pack, with_picture(tmp_path), **{"portraits/a.png": png("blue")})
    elif problem == "sample":
        write(pack, dataset())
    elif problem == "source":
        write(pack, verified(name="Changed"))
        approved = frozenset()
    elif problem == "not a zip":
        pack.write_bytes(b"nothing")
    elif problem == "empty":
        zipfile.ZipFile(pack, "w").close()
    else:
        monkeypatch.setattr(data_pack, "MAX_DATA", 10)
    with pytest.raises(CatalogError):
        install_pack(home, pack, approved)
    assert (home / "hero_data" / "heroes.json").read_bytes() == before


def test_nothing_installed_means_nothing_to_pack(tmp_path):
    with pytest.raises(CatalogError):
        make_pack(tmp_path, tmp_path / "p.zip")
    assert not (tmp_path / "p.zip").exists()
