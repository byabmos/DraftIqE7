"""Lists every file of a built program and fails if one must not be passed on.

    python tools/check_package.py dist/DraftIqE7

Release criteria 15 and 19: the program and the installer hold no hero data, pictures or
statistics from others, no database or log, nothing of the key maker, no private key, no
sample heroes, tests or secrets, and nothing of anybody's game account. The only data and pictures allowed are the ones in
src/draftiqe7, unchanged. It also looks at the Python modules packed inside the program
file, which needs PyInstaller: run it with the Python that built the program.
build_windows.bat and build_installer.bat stop if it fails.
"""

import hashlib
import marshal
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "src" / "draftiqe7"
PROGRAMS = ("DraftIqE7.exe", "DraftIqE7")  # Windows, then the Linux trial build

PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".ico", ".svg", ".tif", ".tiff",
            ".avif"}
DATA = {".json", ".csv", ".tsv", ".xlsx", ".yaml", ".yml", ".xml", ".sql", ".txt"}
KEY_FILES = {".key", ".pem", ".p12", ".pfx", ".der"}
DATABASES = {".db", ".db3", ".sqlite", ".sqlite3", ".db-wal", ".db-shm", ".db-journal"}
BINARIES = re.compile(r"\.(dll|pyd|so[.\d]*|dylib)$")
FOLDERS = {"hero_data", "portraits", "statistics", "import_cache", "logs", "tests", "test",
           "keymaker", ".git"}

MAKER = re.compile(rb"key_?maker", re.IGNORECASE)
PRIVATE_KEY = re.compile(
    rb"BEGIN [A-Z ]*PRIVATE KEY-----\r?\n[A-Za-z0-9+/=]{16}|\"draftiqe7-private-key\"")
SECRETS = re.compile(
    rb"ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{60}|AKIA[0-9A-Z]{16}"
    rb"|sk-ant-[A-Za-z0-9_-]{20}|xox[abp]-\d{8,}-")
# Fields that only the save file of the Fribbels Optimizer has: somebody's own gear.
ACCOUNT = re.compile(rb"\\?\"(equippedById|equippedByName|ingameEquippedId|ingameId|reforgedStats"
                     rb"|augmentedStats)\\?\"\s*:")
SAMPLES = re.compile(rb"\"sample:[\w]+\"|Sample Hero \d")
TEST_FILE = re.compile(r"^(test_\w*|conftest|hero_datasets|stats_samples|coach_world)\.pyc?$")
TEST_MODULES = re.compile(r"^(tests?|test_\w+|conftest|hero_datasets|stats_samples|coach_world"
                          r"|pytest|_pytest|keymaker|draftiqe7_keymaker)$")


def picture_content(content: bytes) -> bool:
    """A picture under another name."""
    return (content.startswith((b"\x89PNG\r\n", b"\xff\xd8\xff", b"GIF8"))
            or content[:4] == b"RIFF" and content[8:12] == b"WEBP")


def own_files(sources: Path = SOURCES) -> dict[str, str]:
    """Our data files and pictures by their place in the program, with their checksums."""
    return {f"draftiqe7/{path.relative_to(sources).as_posix()}":
            hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sources.rglob("*")
            if path.is_file() and path.suffix not in {".py", ".pyc"}}


def inside(relative: str) -> str:
    """The place below PyInstaller's _internal folder."""
    return relative.removeprefix("_internal/")


def judge(relative: str, content: bytes, own: dict[str, str]) -> list[str]:
    """What is wrong with one file of the program."""
    place = inside(relative)
    path = Path(place)
    name, suffix = path.name.lower(), path.suffix.lower()
    found = []
    ours = own.get(place) == hashlib.sha256(content).hexdigest()
    in_metadata = any(part.endswith(".dist-info") for part in path.parts)
    if FOLDERS & {part.lower() for part in path.parts[:-1]}:
        found.append("a folder for hero data, pictures, statistics, logs or tests")
    if place.startswith("draftiqe7/") and not ours:
        found.append("not one of the app's own files, or changed")
    if not ours and (suffix in PICTURES or picture_content(content)):
        found.append("a picture that is not the app's own")
    if re.match(r"(heroes|rta|statistics|stats)[\w.-]*\.json", name) and not ours:
        found.append("hero data or statistics")
    elif suffix in DATA and not ours and not in_metadata:
        found.append("a data file that the app does not ship")
    if suffix == ".zip" and name != "base_library.zip":
        found.append("an archive, perhaps a data pack")
    if suffix in DATABASES or content.startswith(b"SQLite format 3\x00"):
        found.append("a database")
    if suffix == ".log" or name.startswith("crash"):
        found.append("a log or crash record")
    if suffix in KEY_FILES or PRIVATE_KEY.search(content):
        found.append("a private key or key file")
    if name.startswith((".env", "credentials")) or SECRETS.search(content):
        found.append("a secret")
    binary = bool(BINARIES.search(name))
    if ACCOUNT.search(content):
        found.append("somebody's own heroes and gear")
    if MAKER.search(place.encode()) or not binary and MAKER.search(content):
        found.append("the key maker")
    if TEST_FILE.match(path.name):
        found.append("a test file")
    if not binary and ("sample" in name or SAMPLES.search(content)):
        found.append("sample heroes")
    return [f"{relative}: {what}" for what in found]


def judge_module(name: str, code: bytes) -> list[str]:
    """What is wrong with one Python module packed into the program file."""
    parts = name.split(".")
    ours = parts[0] in {"draftiqe7", "__main__"}
    found = []
    if TEST_MODULES.match(parts[0]) or ours and any(TEST_MODULES.match(p) for p in parts):
        found.append("tests or the key maker")
    if ours:
        if MAKER.search(code):
            found.append("names the key maker")
        if PRIVATE_KEY.search(code) or re.search(rb"Ed25519PrivateKey|private_bytes", code):
            found.append("signing or a private key")
        if SAMPLES.search(code):
            found.append("sample heroes")
        if ACCOUNT.search(code):
            found.append("somebody's own heroes and gear")
    return [f"module {name}: {what}" for what in found]


def modules(program: Path):
    """(name, code) of every Python module inside the program file."""
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(program))
    for name, entry in archive.toc.items():
        kind = entry[4]
        if kind in ("s", "s1", "s2"):  # the entry script and PyInstaller's start-up scripts
            yield name, archive.extract(name)
        elif kind == "z":
            packed = archive.open_embedded_archive(name)
            for module in packed.toc:
                code = packed.extract(module)
                yield module, b"" if code is None else marshal.dumps(code)


def check(dist: Path, sources: Path = SOURCES) -> tuple[list[str], list[tuple[str, int]]]:
    """(faults, files with sizes) of a built folder."""
    own = own_files(sources)
    faults, files = [], []
    for path in sorted(dist.rglob("*")):
        relative = path.relative_to(dist).as_posix()
        if path.is_symlink():  # PyInstaller makes them on Linux; they must stay inside
            if not path.resolve().is_relative_to(dist.resolve()):
                faults.append(f"{relative}: a link that leads out of the program")
        elif path.is_file():
            content = path.read_bytes()
            files.append((relative, len(content)))
            if relative in PROGRAMS:  # its modules are read below
                content = b""
            faults += judge(relative, content, own)
            if path.name == "base_library.zip":
                with zipfile.ZipFile(path) as library:
                    faults += [f"{relative}: holds {name}" for name in library.namelist()
                               if not name.endswith((".pyc", "/"))]
    present = {inside(name) for name, _ in files}
    faults += [f"{name}: missing from the program" for name in sorted(set(own) - present)]
    program = next((dist / name for name in PROGRAMS if (dist / name).is_file()), None)
    if program is None:
        faults.append("No program file: this is not a built folder")
    else:
        try:
            seen = set()
            for name, code in modules(program):
                seen.add(name)
                faults += judge_module(name, code)
            if not any(name.startswith("draftiqe7.") for name in seen):
                faults.append(f"{program.name}: the app's modules were not found in it")
        except Exception as error:  # what cannot be read cannot be passed
            faults.append(f"{program.name}: its modules could not be read ({error})")
    return faults, files


def megabytes(size: int) -> str:
    return f"{size / 1024 / 1024:8.2f} MB"


def report(files: list[tuple[str, int]]) -> str:
    parts: dict[str, int] = {}
    for name, size in files:
        part = "/".join(inside(name).split("/")[:2])
        parts[part] = parts.get(part, 0) + size
    lines = ["Every file:"] + [f"{megabytes(size)}  {name}" for name, size in files]
    lines.append("\nLargest parts:")
    lines += [f"{megabytes(size)}  {name}" for name, size in
              sorted(parts.items(), key=lambda item: -item[1])[:10]]
    total = sum(size for _, size in files)
    lines.append(f"\n{len(files)} files, {total / 1024 / 1024:.1f} MB in total")
    return "\n".join(lines)


def notes(sources: Path = SOURCES) -> list[str]:
    """Things that are allowed but that the owner should know before passing a build on."""
    keys = sources / "access" / "public_keys.json"
    if keys.is_file() and re.search(rb'"keys"\s*:\s*\[\s*\]', keys.read_bytes()):
        return ["Note: no public key is in the app, so it opens without an access key "
                "(release criterion 19 is not met by this build)."]
    return []


def main(arguments: list[str]) -> int:
    if len(arguments) != 1 or not Path(arguments[0]).is_dir():
        print("Use: python tools/check_package.py <built folder>")
        return 2
    faults, files = check(Path(arguments[0]))
    if hasattr(sys.stdout, "reconfigure"):  # a redirected Windows console cannot print all
        sys.stdout.reconfigure(errors="replace")
    print(report(files))
    print("\n".join(notes()))
    if faults:
        print("\nFAILED. These must not be in the program:")
        print("\n".join(f"  {fault}" for fault in faults))
        return 1
    print("PASSED: nothing that must not be passed on was found.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
