"""Removes the parts of Qt that PyInstaller brings along and the app does not use.

    python installer/prune.py dist/DraftIqE7

The app uses QtCore, QtGui and QtWidgets, shows PNG, JPEG, WebP and ICO pictures and is in
English only. Run `DraftIqE7.exe --self-check` afterwards: it shows that every screen still
works. build_windows.bat does both. The names cover Windows and the Linux trial build.
"""

import re
import sys
from pathlib import Path

# Qt modules nothing of ours loads. Qml, Quick, Pdf and the virtual keyboard come in through
# optional plugins; Svg through two more; Network through the TLS and touch plugins (downloads
# use Python's own library); OpenGL is not used by ordinary widgets.
UNUSED_MODULES = re.compile(
    r"^(lib)?Qt6?(Qml\w*|Quick\w*|Pdf\w*|VirtualKeyboard\w*|Svg\w*|OpenGL\w*|Network)"
    r"\.(dll|pyd|abi3\.so|so[.\d]*)$")
# The software renderer for OpenGL and the shader compiler: large, and only for the above.
UNUSED_FILES = {"opengl32sw.dll", "d3dcompiler_47.dll"}
# Whole kinds of plugin, then single plugins of kinds that are kept.
UNUSED_PLUGIN_KINDS = {"generic", "iconengines", "networkinformation", "tls", "qmltooling"}
UNUSED_PLUGINS = re.compile(
    r"^(lib)?q(gif|icns|pdf|svg|tga|tiff|wbmp|direct2d|tvirtualkeyboardplugin)\.(dll|so)$")


def unused(relative: Path) -> bool:
    """Whether a file of the built folder, given from its top, can go."""
    parts = relative.parts
    if "PySide6" not in parts:
        return False
    name, inside = parts[-1], parts[parts.index("PySide6") + 1:-1]
    if "translations" in inside:
        return True
    if "plugins" in inside:
        kind = inside[inside.index("plugins") + 1] if inside[-1] != "plugins" else ""
        return kind in UNUSED_PLUGIN_KINDS or bool(UNUSED_PLUGINS.match(name))
    return name in UNUSED_FILES or bool(UNUSED_MODULES.match(name))


def prune(dist: Path) -> list[tuple[str, int]]:
    """Delete the unused files, and links to them. Returns each file with its size."""
    if not any(dist.rglob("PySide6")):
        raise ValueError(f"No built program with PySide6 in {dist}")
    removed = []
    for path in sorted(dist.rglob("*")):
        relative = path.relative_to(dist)
        # A Linux build also has links to the libraries at the top; they would dangle.
        linked = path.is_symlink() and unused(path.resolve().relative_to(dist.resolve()))
        if (path.is_file() or path.is_symlink()) and (linked or unused(relative)):
            removed.append((relative.as_posix(), 0 if path.is_symlink() else path.stat().st_size))
    for name, _ in removed:
        (dist / name).unlink()
    for folder in sorted((p for p in dist.rglob("*") if p.is_dir()), reverse=True):
        if not any(folder.iterdir()):
            folder.rmdir()
    return removed


def main(arguments: list[str]) -> int:
    if len(arguments) != 1:
        print("Use: python installer/prune.py <built folder>")
        return 2
    try:
        removed = prune(Path(arguments[0]))
    except (OSError, ValueError) as error:
        print(f"Could not remove the unused parts: {error}")
        return 1
    saved = sum(size for _, size in removed) / 1024 / 1024
    print(f"Removed {len(removed)} unused files of Qt, {saved:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
