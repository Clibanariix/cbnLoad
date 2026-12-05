"""Build a single-file, dependency-free-source version of cbnLoad.

Every module of the package is embedded verbatim as a readable string and
re-registered under its real dotted name at start-up, so relative imports keep
working. The result is one .py a human (or another AI) can read top to bottom
and still run with ``python cbnload_single.py``.
"""
from __future__ import annotations

import ast
import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "cbnload"
OUT = ROOT / "dist" / "cbnload_single.py"

HEADER = '''"""cbnLoad — single-file build.

Everything the app needs (UI, engines, manager, scheduler, themes) lives in this
one file. Each module's original source is embedded below and registered under
its package name at runtime, so ``from .models import Task`` keeps working.

Run it:
    pip install PySide6-Essentials yt-dlp requests PySocks
    python cbnload_single.py

Self-check without a display:
    python cbnload_single.py --selftest
"""
from __future__ import annotations

import os
import sys
import tempfile
import types

'''

BOOTSTRAP = '''

def _install_modules() -> None:
    """Create the ``cbnload`` package tree from the embedded sources."""
    if "cbnload" in sys.modules:
        return
    package = types.ModuleType("cbnload")
    package.__path__ = []
    package.__file__ = __file__
    package.__package__ = "cbnload"
    sys.modules["cbnload"] = package
    for name in _ORDER:
        source = _SOURCES[name]
        if name == "cbnload":
            module = package
        else:
            module = types.ModuleType(name)
            sys.modules[name] = module
        module.__file__ = __file__
        module.__package__ = name if name in _PACKAGES else name.rpartition(".")[0]
        exec(compile(source, f"<{name}>", "exec"), module.__dict__)
        if name != "cbnload":
            parent_name, _, leaf = name.rpartition(".")
            parent = sys.modules.get(parent_name)
            if parent is not None:
                setattr(parent, leaf, module)

'''

FOOTER = '''

def _selftest() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("CBNLOAD_DATA_DIR", tempfile.mkdtemp(prefix="cbnload-self-"))
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from cbnload.settings import SettingsStore
    from cbnload.store import StateStore
    from cbnload.themes import apply_theme, THEME_ORDER
    from cbnload.ui.main_window import MainWindow

    app = QApplication([])
    for key in THEME_ORDER:
        apply_theme(app, key)
    window = MainWindow(StateStore(), SettingsStore())
    window.show()
    QTimer.singleShot(600, app.quit)
    app.exec()
    print(f"SELFTEST OK · {len(_ORDER)} modules · {len(THEME_ORDER)} themes")
    return 0


if __name__ == "__main__":
    os.environ.setdefault(
        "CBNLOAD_DATA_DIR", os.environ.get("CBNLOAD_DATA_DIR") or "")
    _install_modules()
    if "--selftest" in sys.argv:
        raise SystemExit(_selftest())
    from cbnload.app import main
    raise SystemExit(main())
'''


def module_name(path: pathlib.Path) -> str:
    parts = path.relative_to(ROOT).with_suffix("").parts
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def internal_imports(name: str, source: str, packages: set[str]) -> set[str]:
    """Package modules imported at import time (function-level imports are free)."""
    deps: set[str] = set()
    package = name if name in packages else name.rpartition(".")[0]
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:  # pragma: no cover - surfaces in the build
        raise SystemExit(f"cannot parse {name}: {exc}") from exc
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                try:
                    target = importlib.util.resolve_name("." * node.level + base, package)
                except (ImportError, ValueError):
                    continue
            elif base.startswith("cbnload"):
                target = base
            else:
                continue
            if target.startswith("cbnload"):
                deps.add(target)
    return deps


def order_modules(sources: dict[str, str], packages: set[str]) -> list[str]:
    deps = {name: {d for d in internal_imports(name, src, packages) if d in sources}
            for name, src in sources.items()}
    ordered: list[str] = []
    seen: set[str] = set()

    def visit(name: str, trail: tuple[str, ...]) -> None:
        if name in seen:
            return
        if name in trail:
            raise SystemExit(f"import cycle: {' -> '.join(trail + (name,))}")
        for dep in sorted(deps[name]):
            visit(dep, trail + (name,))
        seen.add(name)
        ordered.append(name)

    for name in ["cbnload"] + sorted(n for n in sources if n != "cbnload"):
        visit(name, ())
    return ordered


def main() -> int:
    files = sorted(PACKAGE.rglob("*.py"))
    if not files:
        raise SystemExit("no package modules found")
    sources: dict[str, str] = {}
    packages: set[str] = set()
    for path in files:
        name = module_name(path)
        text = path.read_text(encoding="utf-8")
        if "'''" in text:
            raise SystemExit(f"{name} contains a triple single quote; pick another delimiter")
        sources[name] = text
        if path.name == "__init__.py":
            packages.add(name)
    order = order_modules(sources, packages)

    chunks = [HEADER, "_SOURCES = {}\n"]
    for name in order:
        chunks.append(f"\n_SOURCES[{name!r}] = r'''")
        chunks.append(sources[name])
        chunks.append("'''\n")
    chunks.append(f"\n_ORDER = {order!r}\n")
    chunks.append(f"_PACKAGES = {sorted(packages)!r}\n")
    chunks.append(BOOTSTRAP)
    chunks.append(FOOTER)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("".join(chunks), encoding="utf-8", newline="\n")
    size = OUT.stat().st_size / 1024
    print(f"wrote {OUT.relative_to(ROOT)} · {len(order)} modules · {size:.0f} KB")
    for name in order:
        print("  ", name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
