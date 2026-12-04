#!/usr/bin/env python3
"""
Generate a project's src/project_constants.sh from src/project_constants.py.

The Python module stays the single source of truth. Its `SHELL_EXPORT`
tuple lists the classes to export; every public, non-callable class
attribute becomes a readonly bash variable named `<CLASS>_<ATTR>` (upper
case). Paths below the project root are written relative to
`${PROJECT_ROOT}`, so the generated file works on every machine. The
header holds the sha256 of the Python module, which `bh_source_constants`
(lib/bh_constants.sh) checks before sourcing.

Supported values: str, int, float, bool (0 = true, 1 = false, as in
shflags), pathlib paths, and tuples/lists/sets/frozensets of those (bash
arrays; sets are sorted). Anything else is an error.

Usage
-----
    bh_gen_constants.py --project <root>           # (re)write the file
    bh_gen_constants.py --project <root> --check   # exit 1 if out of date
"""


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# IMPORTS

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import inspect
import os
import re
import shlex
import sys
import tempfile
from pathlib import Path, PurePath
from types import ModuleType

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# CONSTANTS

PROG_NAME: str = "bh_gen_constants.py"
CONSTANTS_PY: PurePath = PurePath("src", "project_constants.py")
CONSTANTS_SH: PurePath = PurePath("src", "project_constants.sh")
EXPORT_ATTR: str = "SHELL_EXPORT"
ROOT_VAR: str = "PROJECT_ROOT"
GUARD_VAR: str = "BH_PROJECT_CONSTANTS_LOADED"
SHA256_PREFIX: str = "# sha256: "
RESERVED_NAMES: frozenset[str] = frozenset({ROOT_VAR, GUARD_VAR})
SEQUENCE_TYPES: tuple[type, ...] = (tuple, list)
SET_TYPES: tuple[type, ...] = (frozenset, set)
IDENTIFIER: re.Pattern[str] = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# ERRORS


class ExportError(Exception):
    """A constant or the export list cannot be written as bash."""


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# HELPERS


def _log(level: str, message: str) -> None:
    """Write a `[level] message` line to stderr.

    Parameters
    ----------
    level : `str`
        Message level, e.g. ``info`` or ``error``.
    message : `str`
        The message text.
    """
    print(f"[{level}] {message}", file=sys.stderr)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def shell_name(class_name: str, attr: str) -> str:
    """Return the bash variable name for a class attribute.

    Parameters
    ----------
    class_name : `str`
        Name of the exported class.
    attr : `str`
        Name of the class attribute.

    Returns
    -------
    name : `str`
        ``<CLASS>_<ATTR>`` in upper case.

    Raises
    ------
    ExportError
        If either part is not a valid bash identifier.
    """
    for part in (class_name, attr):
        if not IDENTIFIER.match(part):
            raise ExportError(
                f"{class_name}.{attr}: {part!r} is not a valid bash name"
            )
    return f"{class_name}_{attr}".upper()


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def _format_path(value: PurePath, root: Path) -> str:
    """Return the bash form of a path, relative to the root if below it.

    Parameters
    ----------
    value : `PurePath`
        The path constant.
    root : `Path`
        Absolute, resolved project root.

    Returns
    -------
    text : `str`
        ``"${PROJECT_ROOT}"/<rel>`` for paths below the root, otherwise the
        shell-quoted path itself.

    Notes
    -----
    The value is normalised but not resolved, so a symlinked child such as
    ``data -> /scratch/...`` still maps to ``${PROJECT_ROOT}/data``.
    """
    if not value.is_absolute():
        return shlex.quote(value.as_posix())
    normal = PurePath(os.path.normpath(value))
    try:
        rel = normal.relative_to(root)
    except ValueError:
        return shlex.quote(normal.as_posix())
    root_ref = f'"${{{ROOT_VAR}}}"'
    if rel == PurePath("."):
        return root_ref
    return f"{root_ref}/{shlex.quote(rel.as_posix())}"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def format_scalar(value: object, root: Path) -> str:
    """Return the bash form of a single (non-array) value.

    Parameters
    ----------
    value : `object`
        A str, int, float, bool or path.
    root : `Path`
        Absolute, resolved project root.

    Returns
    -------
    text : `str`
        Shell-safe text for the right-hand side of an assignment.

    Raises
    ------
    ExportError
        If the value has no bash form.
    """
    # bool before int: bool is an int subclass
    if isinstance(value, bool):
        return "0" if value else "1"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return shlex.quote(value)
    if isinstance(value, PurePath):
        return _format_path(value, root)
    raise ExportError(f"unsupported type {type(value).__name__}: {value!r}")


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def format_assignment(name: str, value: object, root: Path) -> str:
    """Return a readonly bash assignment for one constant.

    Parameters
    ----------
    name : `str`
        The bash variable name.
    value : `object`
        A supported scalar, or a tuple/list/set/frozenset of scalars.
    root : `Path`
        Absolute, resolved project root.

    Returns
    -------
    line : `str`
        ``readonly NAME=value`` or ``readonly -a NAME=(v1 v2 ...)``.

    Raises
    ------
    ExportError
        If the value (or an element) has no bash form; names the variable.
    """
    try:
        if isinstance(value, SEQUENCE_TYPES + SET_TYPES):
            items = list(value)
            if isinstance(value, SET_TYPES):
                items = sorted(items, key=str)
            for item in items:
                if isinstance(item, SEQUENCE_TYPES + SET_TYPES):
                    raise ExportError("nested sequences are not supported")
            body = " ".join(format_scalar(item, root) for item in items)
            return f"readonly -a {name}=({body})"
        return f"readonly {name}={format_scalar(value, root)}"
    except ExportError as err:
        raise ExportError(f"{name}: {err}") from err


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def class_items(cls: type) -> list[tuple[str, object]]:
    """Return a class's own public constants in definition order.

    Parameters
    ----------
    cls : `type`
        An exported class.

    Returns
    -------
    items : `list` [`tuple` [`str`, `object`]]
        (attribute name, value) pairs; names starting with ``_``, methods,
        static/class methods and properties are left out.
    """
    items = []
    for attr, value in vars(cls).items():
        if attr.startswith("_"):
            continue
        if isinstance(value, (staticmethod, classmethod, property)):
            continue
        if inspect.isroutine(value):
            continue
        items.append((attr, value))
    return items


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def load_module(path: Path) -> ModuleType:
    """Import a constants module from its file.

    Parameters
    ----------
    path : `Path`
        Path to project_constants.py.

    Returns
    -------
    module : `ModuleType`
        The imported module.

    Raises
    ------
    FileNotFoundError
        If `path` does not exist.

    Notes
    -----
    The module's directory is put first on ``sys.path`` while importing, so
    it can import sibling modules from ``src/`` as it does in the project.
    """
    if not path.is_file():
        raise FileNotFoundError(f"constants module not found: {path}")
    digest = hashlib.sha256(str(path).encode()).hexdigest()[:12]
    name = f"_bh_project_constants_{digest}"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(path.parent))
    return module


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def export_classes(module: ModuleType) -> tuple[type, ...]:
    """Return the classes listed in the module's SHELL_EXPORT tuple.

    Parameters
    ----------
    module : `ModuleType`
        The imported constants module.

    Returns
    -------
    classes : `tuple` [`type`, ...]
        The classes, in SHELL_EXPORT order.

    Raises
    ------
    ExportError
        If SHELL_EXPORT is missing, not a tuple, empty, or holds a non-class.
    """
    if not hasattr(module, EXPORT_ATTR):
        raise ExportError(f"{EXPORT_ATTR} tuple not found in constants module")
    classes = getattr(module, EXPORT_ATTR)
    if not isinstance(classes, tuple):
        raise ExportError(f"{EXPORT_ATTR} must be a tuple of classes")
    if not classes:
        raise ExportError(f"{EXPORT_ATTR} is empty")
    for cls in classes:
        if not inspect.isclass(cls):
            raise ExportError(f"{EXPORT_ATTR} holds a non-class: {cls!r}")
    return classes


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def build_shell(project: Path) -> str:
    """Return the text of src/project_constants.sh for a project.

    Parameters
    ----------
    project : `Path`
        Project root holding src/project_constants.py.

    Returns
    -------
    text : `str`
        The complete bash file. It holds no absolute path of the project
        itself, so copies of a project give identical text.

    Raises
    ------
    FileNotFoundError
        If src/project_constants.py does not exist.
    ExportError
        If the export list or a constant cannot be written as bash, or two
        constants map to the same bash name.
    """
    root = project.resolve()
    py_path = root / CONSTANTS_PY
    if not py_path.is_file():
        raise FileNotFoundError(f"{CONSTANTS_PY} not found in {root}")
    digest = hashlib.sha256(py_path.read_bytes()).hexdigest()
    module = load_module(py_path)
    lines = [
        "# shellcheck shell=bash",
        # SC2034: used by the sourcing scripts; SC2016: literal $ intended
        "# shellcheck disable=SC2034,SC2016",
        (
            f"# GENERATED by {PROG_NAME} from {CONSTANTS_PY.as_posix()}: "
            "do not edit."
        ),
        f"# Regenerate, from the project root: {PROG_NAME} --project .",
        "# Booleans follow the shflags convention: 0 = true, 1 = false.",
        f"{SHA256_PREFIX}{digest}",
        (
            f': "${{{ROOT_VAR}:?set {ROOT_VAR} (bh_project_root) before '
            f'sourcing {CONSTANTS_SH.as_posix()}}}"'
        ),
        f'if [[ -n "${{{GUARD_VAR}:-}}" ]]; then',
        "    return 0",
        "fi",
        f"readonly {GUARD_VAR}=1",
    ]
    seen: dict[str, str] = {}
    for cls in export_classes(module):
        lines.append(f"# {cls.__name__}")
        for attr, value in class_items(cls):
            name = shell_name(cls.__name__, attr)
            origin = f"{cls.__name__}.{attr}"
            if name in RESERVED_NAMES:
                raise ExportError(f"{origin}: {name} is a reserved name")
            if name in seen:
                raise ExportError(
                    f"{name}: both {seen[name]} and {origin} map to it"
                )
            seen[name] = origin
            lines.append(format_assignment(name, value, root))
    return "\n".join(lines) + "\n"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def write_atomic(text: str, path: Path) -> None:
    """Write text to a file via a temporary file in the same directory.

    Parameters
    ----------
    text : `str`
        The file content.
    path : `Path`
        The target file; replaced as a whole, never left half-written.
    """
    fd, tmp_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}_", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(text)
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# CLI


def _init_cmd_args() -> argparse.ArgumentParser:
    """Create and configure the argument parser."""
    parser = argparse.ArgumentParser(
        prog=PROG_NAME,
        description=(
            f"Write <project>/{CONSTANTS_SH} from <project>/{CONSTANTS_PY}."
        ),
    )
    parser.add_argument(
        "--project",
        type=Path,
        required=True,
        help="Project root holding src/project_constants.py.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Write nothing; exit 1 if the file is missing or out of date.",
    )
    return parser


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def _parse_cmd_args(
    parser: argparse.ArgumentParser, argv: list[str] | None
) -> argparse.Namespace:
    """Parse and validate command-line arguments."""
    return parser.parse_args(argv)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# ENTRY POINT


def main(argv: list[str] | None = None) -> int:
    """Entry point for the CLI.

    Parameters
    ----------
    argv : `list` [`str`], optional, default: `None`
        Arguments; `None` reads them from ``sys.argv``.

    Returns
    -------
    exit_code : `int`
        0 on success (or up to date with --check), 1 otherwise.
    """
    parser = _init_cmd_args()
    args = _parse_cmd_args(parser, argv)
    try:
        text = build_shell(args.project)
    except (FileNotFoundError, ExportError) as err:
        _log("error", str(err))
        return 1
    out = args.project.resolve() / CONSTANTS_SH
    if args.check:
        if not out.is_file() or out.read_text() != text:
            _log("error", f"{out} is missing or out of date")
            _log("error", f"regenerate with: {PROG_NAME} --project .")
            return 1
        _log("info", f"{out} is up to date")
        return 0
    write_atomic(text, out)
    _log("info", f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
