"""Module boundaries from CAPABILITY-MAP.md that the code must keep."""

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"


def _imports(folder: Path) -> list[tuple[Path, str]]:
    found: list[tuple[Path, str]] = []
    for path in sorted(folder.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found.extend((path, alias.name) for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                found.extend((path, f"{node.module}.{alias.name}") for alias in node.names)
    return found


def test_gmail_accounts_never_imports_profiles() -> None:
    """profiles holds the Gmail link and hooks into gmail-accounts (D34), never the reverse."""
    wrong = [
        (path.relative_to(APP).as_posix(), name)
        for path, name in _imports(APP / "modules" / "gmail_accounts")
        if name == "app.modules.profiles" or name.startswith("app.modules.profiles.")
    ]
    assert wrong == []
