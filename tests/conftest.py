"""Shared fixtures: fake projects with a constants module."""

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# IMPORTS

from __future__ import annotations

import os
import textwrap
from collections.abc import Callable
from pathlib import Path

import pytest

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# CONSTANTS

LIB_DIR: Path = Path(__file__).resolve().parent.parent / "lib"
GENERATOR: Path = LIB_DIR / "bh_gen_constants.py"

# a constants module covering every supported value type
BASIC_CONSTANTS: str = """
    from __future__ import annotations
    from pathlib import Path

    class Paths:
        HERE: Path = Path(__file__).resolve().parent.parent
        DATA: Path = HERE / "data"
        RAW: Path = HERE / "data" / "raw"
        EXTERNAL: Path = Path("/opt/ext data")
        SUBDIR: Path = Path("sensitivity")

    class Constants:
        NAME: str = "it's a \\"name\\" with $HOME and `cmd`"
        COUNT: int = 4
        RATIO: float = 0.5
        ENABLED: bool = True
        DISABLED: bool = False
        ORDER: tuple[str, ...] = ("b", "a", "c d")
        CODES: frozenset[str] = frozenset({"z", "x", "y"})
        FILES: tuple[Path, ...] = (Paths.RAW / "a.tsv", Path("/abs/b.tsv"))
        _PRIVATE: str = "hidden"

        def method(self) -> str:
            return "skip me"

    class lower_case:
        id_col = "eid"

    NOT_EXPORTED = {"a": 1}

    SHELL_EXPORT = (Paths, Constants, lower_case)
"""


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# FIXTURES


@pytest.fixture
def make_project(tmp_path: Path) -> Callable[..., Path]:
    """Return a factory writing a fake project with given constants source.

    The factory takes the module source (dedented), the project directory
    name and the module's path relative to the project root, and returns
    the module's path (the project root is ``<tmp>/<name>``).
    """

    def _make(
        source: str = BASIC_CONSTANTS,
        name: str = "proj",
        rel: str = "src/project_constants.py",
    ) -> Path:
        py_file = tmp_path / name / rel
        py_file.parent.mkdir(parents=True, exist_ok=True)
        py_file.write_text(textwrap.dedent(source))
        return py_file

    return _make


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.fixture
def lib_env() -> dict[str, str]:
    """Environment with bash-helpers/lib first on PATH."""
    env = dict(os.environ)
    env["PATH"] = f"{LIB_DIR}{os.pathsep}{env.get('PATH', '')}"
    env.pop("PROJECT_ROOT", None)
    return env
