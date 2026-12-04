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
# FILE LAYOUT


def test_output_path_is_sibling_with_sh_extension() -> None:
    """The bash file sits next to the module, same stem, .sh extension."""
    py_file = Path("/p/config/my_consts.py")
    assert gen.output_path(py_file) == Path("/p/config/my_consts.sh")


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.mark.parametrize("name", ["consts.txt", "consts", "consts.sh"])
def test_output_path_rejects_non_python_files(name: str) -> None:
    """Only a .py file can be a constants module."""
    with pytest.raises(ValueError, match=r"\.py"):
        gen.output_path(Path("/p") / name)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.mark.parametrize(
    ("stem", "expected"),
    [
        ("project_constants", "BH_LOADED_PROJECT_CONSTANTS"),
        ("my-consts", "BH_LOADED_MY_CONSTS"),
        ("2024 run", "BH_LOADED_2024_RUN"),
    ],
)
def test_guard_name_from_stem(stem: str, expected: str) -> None:
    """The guard variable is a valid bash name built from the file stem."""
    assert gen.guard_name(stem) == expected


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.mark.parametrize(
    ("sh_dir", "expected"),
    [
        ("/proj/root/src", ".."),
        ("/proj/root", "."),
        ("/proj/root/config/sub", "../.."),
    ],
)
def test_root_hops(sh_dir: str, expected: str) -> None:
    """The relative path from the file's directory up to the root."""
    assert gen.root_hops(Path(sh_dir), ROOT) == expected


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.mark.parametrize("sh_dir", ["/proj/other/src", "/proj"])
def test_root_hops_rejects_root_not_containing_file(sh_dir: str) -> None:
    """The root must be the file's directory or one of its parents."""
    with pytest.raises(ValueError, match="root"):
        gen.root_hops(Path(sh_dir), ROOT)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# LOADING AND EXPORT LIST


def test_export_classes_reads_shell_export(
    make_project: Callable[..., Path],
) -> None:
    """SHELL_EXPORT is returned in its own order."""
    module = gen.load_module(make_project())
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
    module = gen.load_module(
        make_project(f"class A:\n    X = 1\n{export_line}\n")
    )
    with pytest.raises(gen.ExportError, match="SHELL_EXPORT"):
        gen.export_classes(module)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_load_module_finds_sibling_modules(
    make_project: Callable[..., Path],
) -> None:
    """The constants module may import a sibling module from its dir."""
    py_file = make_project(
        "from helper_mod import VALUE\n"
        "class A:\n    X = VALUE\n"
        "SHELL_EXPORT = (A,)\n"
    )
    (py_file.parent / "helper_mod.py").write_text("VALUE = 'sib'\n")
    assert gen.load_module(py_file).A.X == "sib"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# RENDERING


def test_build_shell_header(make_project: Callable[..., Path]) -> None:
    """The header holds the source sha256 and the regenerate command."""
    py_file = make_project()
    text = gen.build_shell(py_file, py_file.parent.parent)
    digest = hashlib.sha256(py_file.read_bytes()).hexdigest()
    lines = text.splitlines()
    assert lines[0] == "# shellcheck shell=bash"
    assert f"# sha256: {digest}" in lines
    assert (
        "# Regenerate, from the project root: "
        "bh_gen_constants.py src/project_constants.py"
    ) in lines
    assert text.endswith("\n")


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_sets_root_from_own_location(
    make_project: Callable[..., Path],
) -> None:
    """The file derives PROJECT_ROOT from its own directory, not a caller."""
    py_file = make_project()
    text = gen.build_shell(py_file, py_file.parent.parent)
    assert '"$(dirname "${BASH_SOURCE[0]}")/.."' in text
    assert ': "${PROJECT_ROOT:?' not in text


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_custom_root(make_project: Callable[..., Path]) -> None:
    """A root that is not the grandparent: more hops, --root in the header."""
    py_file = make_project(rel="config/sub/my_consts.py")
    root = py_file.parent.parent.parent
    text = gen.build_shell(py_file, root)
    assert '"$(dirname "${BASH_SOURCE[0]}")/../.."' in text
    assert (
        "# Regenerate, from the project root: "
        "bh_gen_constants.py config/sub/my_consts.py --root ."
    ) in text.splitlines()
    assert "BH_LOADED_MY_CONSTS" in text


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_root_must_contain_file(
    make_project: Callable[..., Path], tmp_path: Path
) -> None:
    """A root that does not contain the module raises ValueError."""
    py_file = make_project()
    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(ValueError, match="root"):
        gen.build_shell(py_file, other)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_has_no_machine_specific_paths(
    make_project: Callable[..., Path],
) -> None:
    """The project's absolute location never appears in the output."""
    py_file = make_project()
    root = py_file.parent.parent
    assert str(root) not in gen.build_shell(py_file, root)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_is_identical_for_copies(
    make_project: Callable[..., Path],
) -> None:
    """Two copies of a project at different places give the same output."""
    first = make_project(name="one")
    second = make_project(name="two")
    assert gen.build_shell(first, first.parent.parent) == gen.build_shell(
        second, second.parent.parent
    )


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_assignments(make_project: Callable[..., Path]) -> None:
    """Every exported attribute appears once, in class then attr order."""
    py_file = make_project()
    text = gen.build_shell(py_file, py_file.parent.parent)
    names = re.findall(r"^readonly (?:-a )?([A-Z_0-9]+)=", text, re.MULTILINE)
    assert names == [
        "BH_LOADED_PROJECT_CONSTANTS",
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
@pytest.mark.parametrize(
    "source",
    [
        # PROJECT_ROOT is set by the file itself
        "class Project:\n    ROOT = 1\nSHELL_EXPORT = (Project,)\n",
        # the guard of this very file
        "class Bh:\n    LOADED_PROJECT_CONSTANTS = 1\nSHELL_EXPORT = (Bh,)\n",
    ],
)
def test_build_shell_rejects_reserved_names(
    make_project: Callable[..., Path], source: str
) -> None:
    """Constants may not overwrite PROJECT_ROOT or the file's guard."""
    py_file = make_project(source)
    with pytest.raises(gen.ExportError, match="reserved"):
        gen.build_shell(py_file, py_file.parent.parent)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_rejects_duplicate_names(
    make_project: Callable[..., Path],
) -> None:
    """A_B.C and A.B_C both map to A_B_C: an ExportError, not an override."""
    py_file = make_project(
        "class A_B:\n    C = 1\n"
        "class A:\n    B_C = 2\n"
        "SHELL_EXPORT = (A_B, A)\n"
    )
    with pytest.raises(gen.ExportError, match="A_B_C"):
        gen.build_shell(py_file, py_file.parent.parent)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_rejects_unsupported_value(
    make_project: Callable[..., Path],
) -> None:
    """A dict in an exported class raises ExportError naming it."""
    py_file = make_project(
        "class A:\n    MAP = {'a': 1}\nSHELL_EXPORT = (A,)\n"
    )
    with pytest.raises(gen.ExportError, match="A_MAP"):
        gen.build_shell(py_file, py_file.parent.parent)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_keeps_symlinked_child_under_root(
    make_project: Callable[..., Path], tmp_path: Path
) -> None:
    """data/ as a symlink elsewhere still maps to ${PROJECT_ROOT}/data."""
    py_file = make_project(
        "from pathlib import Path\n"
        "class P:\n"
        "    HERE = Path(__file__).resolve().parent.parent\n"
        "    DATA = HERE / 'data'\n"
        "SHELL_EXPORT = (P,)\n"
    )
    root = py_file.parent.parent
    target = tmp_path / "elsewhere"
    target.mkdir()
    (root / "data").symlink_to(target)
    text = gen.build_shell(py_file, root)
    assert 'readonly P_DATA="${PROJECT_ROOT}"/data' in text


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_build_shell_missing_constants_file(tmp_path: Path) -> None:
    """A module path that does not exist raises FileNotFoundError."""
    missing = tmp_path / "src" / "nope.py"
    with pytest.raises(FileNotFoundError, match="nope.py"):
        gen.build_shell(missing, tmp_path)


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


def test_main_writes_sibling_file(make_project: Callable[..., Path]) -> None:
    """main() writes <stem>.sh next to the module and returns 0."""
    py_file = make_project(rel="src/my_consts.py")
    assert gen.main([str(py_file)]) == 0
    out = py_file.with_suffix(".sh")
    assert out.read_text() == gen.build_shell(py_file, py_file.parent.parent)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_main_relative_path(
    make_project: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A module path relative to the working directory works too."""
    py_file = make_project()
    monkeypatch.chdir(py_file.parent.parent)
    assert gen.main(["src/project_constants.py"]) == 0
    assert py_file.with_suffix(".sh").is_file()


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_main_root_option(make_project: Callable[..., Path]) -> None:
    """--root overrides the grandparent default."""
    py_file = make_project(rel="config/sub/my_consts.py")
    root = py_file.parent.parent.parent
    assert gen.main([str(py_file), "--root", str(root)]) == 0
    out = py_file.with_suffix(".sh")
    assert out.read_text() == gen.build_shell(py_file, root)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_main_root_not_containing_file(
    make_project: Callable[..., Path],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A --root that does not contain the module gives exit code 1."""
    py_file = make_project()
    other = tmp_path / "other"
    other.mkdir()
    assert gen.main([str(py_file), "--root", str(other)]) == 1
    assert not py_file.with_suffix(".sh").exists()
    assert "[error]" in capsys.readouterr().err


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_main_check_up_to_date(make_project: Callable[..., Path]) -> None:
    """--check returns 0 when the file matches."""
    py_file = make_project()
    gen.main([str(py_file)])
    assert gen.main([str(py_file), "--check"]) == 0


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_main_check_stale_does_not_write(
    make_project: Callable[..., Path], capsys: pytest.CaptureFixture[str]
) -> None:
    """--check returns 1 for a stale file and leaves it untouched."""
    py_file = make_project()
    out = py_file.with_suffix(".sh")
    out.write_text("stale\n")
    assert gen.main([str(py_file), "--check"]) == 1
    assert out.read_text() == "stale\n"
    err = capsys.readouterr().err
    assert "out of date" in err
    assert "bh_gen_constants.py" in err


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_main_check_missing_file(make_project: Callable[..., Path]) -> None:
    """--check returns 1 when the generated file does not exist."""
    py_file = make_project()
    assert gen.main([str(py_file), "--check"]) == 1


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_main_export_error_returns_1_and_writes_nothing(
    make_project: Callable[..., Path], capsys: pytest.CaptureFixture[str]
) -> None:
    """An unsupported value gives exit code 1, an error, and no file."""
    py_file = make_project("class A:\n    MAP = {}\nSHELL_EXPORT = (A,)\n")
    assert gen.main([str(py_file)]) == 1
    assert not py_file.with_suffix(".sh").exists()
    assert "[error]" in capsys.readouterr().err


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_main_missing_module(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A module path that does not exist gives exit code 1."""
    assert gen.main([str(tmp_path / "src" / "nope.py")]) == 1
    assert "nope.py" in capsys.readouterr().err


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_main_not_a_python_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A path without .py gives exit code 1."""
    txt = tmp_path / "src" / "consts.txt"
    txt.parent.mkdir()
    txt.write_text("X = 1\n")
    assert gen.main([str(txt)]) == 1
    assert ".py" in capsys.readouterr().err
