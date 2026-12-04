"""Unit tests for lib/bh_gen_constants.py."""

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# IMPORTS

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from pathlib import Path

import bh_gen_constants as gen
import pytest

ROOT = Path("/proj/root")


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# SHELL NAMES


def test_shell_name_upper_cases_class_and_attribute() -> None:
    """Class and attribute are joined with _ and upper-cased."""
    assert gen.shell_name("ColumnNames", "id_col") == "COLUMNNAMES_ID_COL"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.mark.parametrize("attr", ["1abc", "a-b", "a b", ""])
def test_shell_name_rejects_invalid_identifiers(attr: str) -> None:
    """Names that are no valid bash identifier raise ExportError."""
    with pytest.raises(gen.ExportError):
        gen.shell_name("Paths", attr)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# SCALAR VALUES


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("plain", "plain"),
        ("a b", "'a b'"),
        ("it's", "'it'\"'\"'s'"),
        ("$HOME", "'$HOME'"),
        (4, "4"),
        (-2, "-2"),
        (0.5, "0.5"),
        (True, "0"),
        (False, "1"),
    ],
)
def test_format_scalar(value: object, expected: str) -> None:
    """Scalars are shell-quoted; booleans follow shflags (0 true, 1 false)."""
    assert gen.format_scalar(value, ROOT) == expected


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_format_scalar_path_under_root_is_relative_to_project_root() -> None:
    """A path below the root is written relative to ${PROJECT_ROOT}."""
    value = ROOT / "data" / "raw"
    assert gen.format_scalar(value, ROOT) == '"${PROJECT_ROOT}"/data/raw'


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_format_scalar_path_with_space_under_root_is_quoted() -> None:
    """The relative part of a path below the root is shell-quoted."""
    value = ROOT / "my data"
    assert gen.format_scalar(value, ROOT) == "\"${PROJECT_ROOT}\"/'my data'"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_format_scalar_root_itself() -> None:
    """The root path itself becomes ${PROJECT_ROOT}."""
    assert gen.format_scalar(ROOT, ROOT) == '"${PROJECT_ROOT}"'


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_format_scalar_path_outside_root_is_kept_absolute() -> None:
    """An absolute path outside the root is written as it is."""
    value = Path("/projects/0/ukb data")
    assert gen.format_scalar(value, ROOT) == "'/projects/0/ukb data'"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_format_scalar_sibling_with_root_prefix_is_not_under_root() -> None:
    """/proj/root2 is not below /proj/root, despite the string prefix."""
    value = Path("/proj/root2/data")
    assert gen.format_scalar(value, ROOT) == "/proj/root2/data"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_format_scalar_relative_path_is_a_plain_string() -> None:
    """A relative path is exported as its string."""
    assert gen.format_scalar(Path("sensitivity"), ROOT) == "sensitivity"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.mark.parametrize(
    "value", [None, {"a": 1}, re.compile("x"), b"bytes", 1j]
)
def test_format_scalar_rejects_unsupported(value: object) -> None:
    """Values without a bash form raise ExportError."""
    with pytest.raises(gen.ExportError):
        gen.format_scalar(value, ROOT)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# ASSIGNMENTS


def test_format_assignment_scalar() -> None:
    """A scalar becomes a readonly assignment."""
    line = gen.format_assignment("C_X", "a b", ROOT)
    assert line == "readonly C_X='a b'"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_format_assignment_tuple_keeps_order() -> None:
    """A tuple becomes a readonly array in its own order."""
    line = gen.format_assignment("C_X", ("b", "a b"), ROOT)
    assert line == "readonly -a C_X=(b 'a b')"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_format_assignment_frozenset_is_sorted() -> None:
    """A frozenset becomes a sorted array, so the output is stable."""
    line = gen.format_assignment("C_X", frozenset({"z", "x", "y"}), ROOT)
    assert line == "readonly -a C_X=(x y z)"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_format_assignment_array_of_paths() -> None:
    """Paths inside an array are handled like scalar paths."""
    line = gen.format_assignment("C_X", (ROOT / "a", Path("/b")), ROOT)
    assert line == 'readonly -a C_X=("${PROJECT_ROOT}"/a /b)'


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_format_assignment_empty_tuple() -> None:
    """An empty tuple becomes an empty array."""
    assert gen.format_assignment("C_X", (), ROOT) == "readonly -a C_X=()"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_format_assignment_rejects_nested_sequences() -> None:
    """Bash has no nested arrays: a tuple of tuples raises ExportError."""
    with pytest.raises(gen.ExportError, match="C_X"):
        gen.format_assignment("C_X", (("a",),), ROOT)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_format_assignment_error_names_the_variable() -> None:
    """The error for an unsupported value names the shell variable."""
    with pytest.raises(gen.ExportError, match="C_MAP"):
        gen.format_assignment("C_MAP", {"a": 1}, ROOT)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# CLASS ITEMS


def test_class_items_skips_private_and_callables() -> None:
    """Only public, non-callable attributes are returned, in order."""

    class Example:
        B: str = "b"
        A: int = 1
        _HIDDEN: str = "x"

        def method(self) -> None:
            """Not a constant."""

        @staticmethod
        def static() -> None:
            """Not a constant."""

        @classmethod
        def klass(cls) -> None:
            """Not a constant."""

        @property
        def prop(self) -> int:
            """Not a constant."""
            return 1

    assert gen.class_items(Example) == [("B", "b"), ("A", 1)]


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# LOADING AND EXPORT LIST


def test_export_classes_reads_shell_export(
    make_project: Callable[..., Path],
) -> None:
    """SHELL_EXPORT is returned in its own order."""
    root = make_project()
    module = gen.load_module(root / "src" / "project_constants.py")
    names = [cls.__name__ for cls in gen.export_classes(module)]
    assert names == ["Paths", "Constants", "lower_case"]


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.mark.parametrize(
    "export_line",
    [
        "",  # missing
        "SHELL_EXPORT = [A]",  # not a tuple
        "SHELL_EXPORT = (A, 'B')",  # not a class
        "SHELL_EXPORT = ()",  # empty
    ],
)
def test_export_classes_rejects_bad_export_list(
    make_project: Callable[..., Path], export_line: str
) -> None:
    """A missing, empty or malformed SHELL_EXPORT raises ExportError."""
    root = make_project(f"class A:\n    X = 1\n{export_line}\n")
    module = gen.load_module(root / "src" / "project_constants.py")
    with pytest.raises(gen.ExportError, match="SHELL_EXPORT"):
        gen.export_classes(module)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_load_module_finds_sibling_modules(
    make_project: Callable[..., Path],
) -> None:
    """The constants module may import a sibling module from src/."""
    root = make_project(
        "from helper_mod import VALUE\n"
        "class A:\n    X = VALUE\n"
        "SHELL_EXPORT = (A,)\n"
    )
    (root / "src" / "helper_mod.py").write_text("VALUE = 'sib'\n")
    module = gen.load_module(root / "src" / "project_constants.py")
    assert module.A.X == "sib"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# RENDERING


def test_build_shell_header_and_guard(
    make_project: Callable[..., Path],
) -> None:
    """The header holds the source sha256; PROJECT_ROOT is required."""
    root = make_project()
    py = root / "src" / "project_constants.py"
    text = gen.build_shell(root)
    digest = hashlib.sha256(py.read_bytes()).hexdigest()
    lines = text.splitlines()
    assert lines[0] == "# shellcheck shell=bash"
    assert f"# sha256: {digest}" in lines
    assert ': "${PROJECT_ROOT:?' in text
    assert text.endswith("\n")


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_has_no_machine_specific_paths(
    make_project: Callable[..., Path],
) -> None:
    """The project's absolute location never appears in the output."""
    root = make_project()
    assert str(root) not in gen.build_shell(root)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_is_identical_for_copies(
    make_project: Callable[..., Path],
) -> None:
    """Two copies of a project at different places give the same output."""
    first = make_project(name="one")
    second = make_project(name="two")
    assert gen.build_shell(first) == gen.build_shell(second)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_assignments(make_project: Callable[..., Path]) -> None:
    """Every exported attribute appears once, in class then attr order."""
    root = make_project()
    text = gen.build_shell(root)
    names = re.findall(r"^readonly (?:-a )?([A-Z_0-9]+)=", text, re.MULTILINE)
    assert names == [
        "BH_PROJECT_CONSTANTS_LOADED",
        "PATHS_HERE",
        "PATHS_DATA",
        "PATHS_RAW",
        "PATHS_EXTERNAL",
        "PATHS_SUBDIR",
        "CONSTANTS_NAME",
        "CONSTANTS_COUNT",
        "CONSTANTS_RATIO",
        "CONSTANTS_ENABLED",
        "CONSTANTS_DISABLED",
        "CONSTANTS_ORDER",
        "CONSTANTS_CODES",
        "CONSTANTS_FILES",
        "LOWER_CASE_ID_COL",
    ]
    assert 'readonly PATHS_RAW="${PROJECT_ROOT}"/data/raw' in text


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_rejects_duplicate_names(
    make_project: Callable[..., Path],
) -> None:
    """A_B.C and A.B_C both map to A_B_C: an ExportError, not an override."""
    root = make_project(
        "class A_B:\n    C = 1\n"
        "class A:\n    B_C = 2\n"
        "SHELL_EXPORT = (A_B, A)\n"
    )
    with pytest.raises(gen.ExportError, match="A_B_C"):
        gen.build_shell(root)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_rejects_unsupported_value(
    make_project: Callable[..., Path],
) -> None:
    """A dict in an exported class raises ExportError naming it."""
    root = make_project("class A:\n    MAP = {'a': 1}\nSHELL_EXPORT = (A,)\n")
    with pytest.raises(gen.ExportError, match="A_MAP"):
        gen.build_shell(root)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_keeps_symlinked_child_under_root(
    make_project: Callable[..., Path], tmp_path: Path
) -> None:
    """data/ as a symlink elsewhere still maps to ${PROJECT_ROOT}/data."""
    root = make_project(
        "from pathlib import Path\n"
        "class P:\n"
        "    HERE = Path(__file__).resolve().parent.parent\n"
        "    DATA = HERE / 'data'\n"
        "SHELL_EXPORT = (P,)\n"
    )
    target = tmp_path / "elsewhere"
    target.mkdir()
    (root / "data").symlink_to(target)
    text = gen.build_shell(root)
    assert 'readonly P_DATA="${PROJECT_ROOT}"/data' in text


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_missing_constants_file(tmp_path: Path) -> None:
    """A root without src/project_constants.py raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError, match="project_constants.py"):
        gen.build_shell(tmp_path)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# WRITING


def test_write_atomic_writes_and_leaves_no_temp_files(tmp_path: Path) -> None:
    """The target holds the text and no temporary file is left behind."""
    out = tmp_path / "out.sh"
    gen.write_atomic("hello\n", out)
    assert out.read_text() == "hello\n"
    assert [p.name for p in tmp_path.iterdir()] == ["out.sh"]


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_write_atomic_replaces_existing(tmp_path: Path) -> None:
    """An existing file is replaced as a whole."""
    out = tmp_path / "out.sh"
    out.write_text("old content that is longer\n")
    gen.write_atomic("new\n", out)
    assert out.read_text() == "new\n"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# MAIN


def test_main_writes_output(make_project: Callable[..., Path]) -> None:
    """main() writes src/project_constants.sh and returns 0."""
    root = make_project()
    assert gen.main(["--project", str(root)]) == 0
    out = root / "src" / "project_constants.sh"
    assert out.read_text() == gen.build_shell(root)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_main_check_up_to_date(make_project: Callable[..., Path]) -> None:
    """--check returns 0 when the file matches."""
    root = make_project()
    gen.main(["--project", str(root)])
    assert gen.main(["--project", str(root), "--check"]) == 0


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_main_check_stale_does_not_write(
    make_project: Callable[..., Path], capsys: pytest.CaptureFixture[str]
) -> None:
    """--check returns 1 for a stale file and leaves it untouched."""
    root = make_project()
    out = root / "src" / "project_constants.sh"
    out.write_text("stale\n")
    assert gen.main(["--project", str(root), "--check"]) == 1
    assert out.read_text() == "stale\n"
    assert "out of date" in capsys.readouterr().err


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_main_check_missing_file(make_project: Callable[..., Path]) -> None:
    """--check returns 1 when the generated file does not exist."""
    root = make_project()
    assert gen.main(["--project", str(root), "--check"]) == 1


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_main_export_error_returns_1_and_writes_nothing(
    make_project: Callable[..., Path], capsys: pytest.CaptureFixture[str]
) -> None:
    """An unsupported value gives exit code 1, an error, and no file."""
    root = make_project("class A:\n    MAP = {}\nSHELL_EXPORT = (A,)\n")
    assert gen.main(["--project", str(root)]) == 1
    assert not (root / "src" / "project_constants.sh").exists()
    assert "[error]" in capsys.readouterr().err


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_main_missing_project(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A root without project_constants.py gives exit code 1."""
    assert gen.main(["--project", str(tmp_path)]) == 1
    assert "project_constants.py" in capsys.readouterr().err
