"""The app must hold nothing that can make a key (release criterion 19).

The key maker, private keys and signing stay out of src/ and out of the Windows build.
"""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "src"
KEY_MAKER = ROOT / "keymaker"

MAKER = re.compile(rb"key_?maker", re.IGNORECASE)
# Code that signs or handles a private key, and private keys as files hold them. The last is
# the form in which the key maker saves its own.
SIGNING = re.compile(
    rb"PrivateKey\b|private_bytes|from_private|load_\w*private_key|serialization|\.sign\("
    rb"|BEGIN [A-Z ]*PRIVATE KEY-----\s+\w|draftiqe7-private-key")
KEY_FILES = {".key", ".pem", ".p12", ".pfx", ".der"}
ALLOWED_FROM_LIBRARY = {
    "cryptography.exceptions", "cryptography.hazmat.primitives.asymmetric.ed25519"}


def files(folder):
    return [path for path in folder.rglob("*")
            if path.is_file() and not {"__pycache__", ".venv", "build", "dist"}
            & set(path.relative_to(folder).parts)]


def faults(folder):
    """What a build made from this folder must not contain."""
    found = []
    for path in files(folder):
        content = path.read_bytes()
        if MAKER.search(content) or MAKER.search(path.as_posix().encode()[len(str(folder)):]):
            found.append(f"{path.name}: names the key maker")
        if SIGNING.search(content):
            found.append(f"{path.name}: signing or a private key")
        if path.suffix.lower() in KEY_FILES:
            found.append(f"{path.name}: a key file")
    return found


def test_nothing_in_the_app_can_make_a_key():
    assert len(files(SOURCE)) > 30
    assert faults(SOURCE) == []


def test_the_app_uses_only_the_checking_half_of_the_library():
    used = set()
    for path in files(SOURCE):
        if path.suffix != ".py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                used |= {name.name for name in node.names}
            elif isinstance(node, ast.ImportFrom):
                used.add(node.module or "")
    assert {name for name in used if name.startswith("cryptography")} == ALLOWED_FROM_LIBRARY


def test_the_app_build_does_not_reach_the_key_maker():
    script = (ROOT / "build_windows.bat").read_text(encoding="utf-8")
    assert not MAKER.search(script.encode())
    assert "private" not in script.lower()
    # Only src is searched for modules, and only files below it are added.
    assert re.findall(r"--paths\s+(\S+)", script) == ["src"]
    added = re.findall(r'--add-data "([^";]+);', script)
    assert added and all(path.startswith("src\\") for path in added)
    assert not re.search(r"--(collect|hidden-import|add-binary|additional-hooks)", script)
    package = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'where = ["src"]' in package and not MAKER.search(package.encode())


def test_this_test_would_notice(tmp_path):
    """Each kind of leak, planted in a copy of nothing."""
    planted = {
        "a.py": b"from draftiqe7_keymaker import maker",
        "b.py": b"key.sign(b'x')",
        "c.py": b"from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey",
        "d.txt": b"-----BEGIN " + b"PRIVATE KEY-----\nnot a real one",
        "e.json": b'{"kind": "draftiqe7-private-key"}',
        "f.key": b"",
    }
    for name, content in planted.items():
        folder = tmp_path / name[0]
        folder.mkdir()
        (folder / name).write_bytes(content)
        assert faults(folder), name


def test_the_key_maker_is_built_on_its_own():
    raw = (KEY_MAKER / "build_keymaker.bat").read_bytes()
    assert raw.count(b"\r\n") == raw.count(b"\n") > 5
    script = raw.decode("ascii")
    assert "--name DraftIqE7KeyMaker" in script
    for source in re.findall(r'--(?:add-data|icon) "?([^";\s]+)', script):
        assert (KEY_MAKER / source.replace("\\", "/")).exists(), source


def test_no_private_key_is_in_the_repository():
    for path in files(ROOT):
        if ".git" in path.parts:
            continue
        assert path.name != "private.key" and path.suffix.lower() not in KEY_FILES, path
        if path.suffix in {".json", ".txt", ".md"}:
            assert b'"kind": "draftiqe7-private-key"' not in path.read_bytes(), path
    assert "*.key" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
