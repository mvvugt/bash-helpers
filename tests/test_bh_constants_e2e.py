"""End-to-end tests: generate a constants .sh file and use it from bash.

The generator runs as a command (subprocess); the bash side sources
lib/bh_constants.sh exactly like a project script does.
"""

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# IMPORTS

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from conftest import GENERATOR

# sourcing order used by project scripts: bh_* libs before set -euo pipefail
PREAMBLE: str = ". bh_constants.sh\nset -euo pipefail\n"
LAX_PREAMBLE: str = ". bh_constants.sh\n"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# HELPERS


def _generate(py_file: Path, env: dict[str, str], *extra: str) -> Path:
    """Run the generator command, assert success, return the .sh path."""
    result = subprocess.run(
        [sys.executable, str(GENERATOR), str(py_file), *extra],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return py_file.with_suffix(".sh")


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def _bash(
    script: str, env: dict[str, str], cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Run a bash snippet (bash -c) and return the completed process."""
    return subprocess.run(
        ["bash", "-c", script],
        env=env,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def _run_script(
    script: Path, env: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    """Run a bash script file and return the completed process."""
    return subprocess.run(
        ["bash", str(script)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# VALUES


def test_values_round_trip(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """Every exported value reads back exactly in bash."""
    py_file = make_project()
    sh_file = _generate(py_file, lib_env)
    result = _bash(
        PREAMBLE
        + f'bh_source_constants "{sh_file}"\n'
        + 'printf "%s\\n" "${PATHS_HERE}" "${PATHS_RAW}" '
        + '"${PATHS_EXTERNAL}" "${PATHS_SUBDIR}" "${CONSTANTS_NAME}" '
        + '"${CONSTANTS_COUNT}" "${CONSTANTS_RATIO}" '
        + '"${CONSTANTS_ENABLED}" "${CONSTANTS_DISABLED}" '
        + '"${#CONSTANTS_ORDER[@]}" "${CONSTANTS_ORDER[@]}" '
        + '"${CONSTANTS_CODES[@]}" "${CONSTANTS_FILES[@]}" '
        + '"${LOWER_CASE_ID_COL}"\n',
        lib_env,
    )
    assert result.returncode == 0, result.stderr
    real = py_file.parent.parent.resolve()
    assert result.stdout.splitlines() == [
        str(real),
        str(real / "data" / "raw"),
        "/opt/ext data",
        "sensitivity",
        'it\'s a "name" with $HOME and `cmd`',
        "4",
        "0.5",
        "0",
        "1",
        "3",
        "b",
        "a",
        "c d",
        "x",
        "y",
        "z",
        str(real / "data" / "raw" / "a.tsv"),
        "/abs/b.tsv",
        "eid",
    ]


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_moved_project_uses_new_location(
    make_project: Callable[..., Path],
    lib_env: dict[str, str],
    tmp_path: Path,
) -> None:
    """Generated once, then copied: paths follow the copy (other machine)."""
    py_file = make_project()
    _generate(py_file, lib_env)
    moved = tmp_path / "other machine" / "proj"
    shutil.copytree(py_file.parent.parent, moved)
    result = _bash(
        PREAMBLE
        + f'bh_source_constants "{moved}/src/project_constants.sh"\n'
        + 'echo "${PROJECT_ROOT}"\necho "${PATHS_DATA}"\n',
        lib_env,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        str(moved.resolve()),
        str(moved.resolve() / "data"),
    ]


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.mark.parametrize(
    "assignment", ["CONSTANTS_COUNT=5", "PROJECT_ROOT=/elsewhere"]
)
def test_constants_and_root_are_readonly(
    make_project: Callable[..., Path],
    lib_env: dict[str, str],
    assignment: str,
) -> None:
    """Assigning to a constant or PROJECT_ROOT after sourcing fails."""
    sh_file = _generate(make_project(), lib_env)
    result = _bash(
        PREAMBLE
        + f'bh_source_constants "{sh_file}"\n'
        + f"{assignment}\necho AFTER\n",
        lib_env,
    )
    assert result.returncode != 0
    assert "AFTER" not in result.stdout


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_sourcing_twice_is_harmless(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """A second bh_source_constants call is a no-op, not a readonly error."""
    py_file = make_project()
    sh_file = _generate(py_file, lib_env)
    result = _bash(
        PREAMBLE
        + f'bh_source_constants "{sh_file}"\n'
        + f'bh_source_constants "{sh_file}"\n'
        + 'echo "${PATHS_DATA}"\n',
        lib_env,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(
        py_file.parent.parent.resolve() / "data"
    )


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_generated_file_works_on_its_own(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """Sourced directly (no library), the file still sets PROJECT_ROOT."""
    py_file = make_project()
    sh_file = _generate(py_file, lib_env)
    result = _bash(
        f'set -euo pipefail\n. "{sh_file}"\n'
        + 'echo "${PROJECT_ROOT}"\necho "${PATHS_DATA}"\n',
        lib_env,
    )
    assert result.returncode == 0, result.stderr
    root = py_file.parent.parent.resolve()
    assert result.stdout.splitlines() == [str(root), str(root / "data")]


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.mark.skipif(
    shutil.which("shellcheck") is None, reason="shellcheck not installed"
)
def test_generated_file_passes_shellcheck(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """The generated file is clean under shellcheck."""
    sh_file = _generate(make_project(), lib_env)
    result = subprocess.run(
        ["shellcheck", str(sh_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# PROJECT ROOT


def test_custom_name_and_root(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """Any file name and depth: --root decides PROJECT_ROOT."""
    py_file = make_project(
        "from pathlib import Path\n"
        "class P:\n"
        "    HERE = Path(__file__).resolve().parent.parent.parent\n"
        "    DATA = HERE / 'data'\n"
        "SHELL_EXPORT = (P,)\n",
        rel="config/sub/my_consts.py",
    )
    root = py_file.parent.parent.parent
    sh_file = _generate(py_file, lib_env, "--root", str(root))
    assert sh_file.name == "my_consts.sh"
    result = _bash(
        PREAMBLE
        + f'bh_source_constants "{sh_file}"\n'
        + 'echo "${PROJECT_ROOT}"\necho "${P_DATA}"\n',
        lib_env,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        str(root.resolve()),
        str(root.resolve() / "data"),
    ]


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_relative_path_gives_absolute_root(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """A .sh path relative to the working dir still gives an absolute root."""
    py_file = make_project()
    _generate(py_file, lib_env)
    root = py_file.parent.parent
    result = _bash(
        PREAMBLE
        + 'bh_source_constants "proj/src/project_constants.sh"\n'
        + 'echo "${PROJECT_ROOT}"\n',
        lib_env,
        cwd=root.parent,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(root.resolve())


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_two_files_in_one_project(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """Two constants files of the same project can both be loaded."""
    first = make_project("class A:\n    X = 1\nSHELL_EXPORT = (A,)\n")
    second = make_project(
        "class B:\n    Y = 2\nSHELL_EXPORT = (B,)\n", rel="src/more.py"
    )
    result = _bash(
        PREAMBLE
        + f'bh_source_constants "{_generate(first, lib_env)}"\n'
        + f'bh_source_constants "{_generate(second, lib_env)}"\n'
        + 'echo "${A_X} ${B_Y}"\n',
        lib_env,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "1 2"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.mark.parametrize("preamble", [PREAMBLE, LAX_PREAMBLE])
def test_files_from_two_projects_exit(
    make_project: Callable[..., Path],
    lib_env: dict[str, str],
    preamble: str,
) -> None:
    """A second project's file would change PROJECT_ROOT: the script exits."""
    one = _generate(make_project(name="one"), lib_env)
    two = _generate(
        make_project(
            "class B:\n    Y = 2\nSHELL_EXPORT = (B,)\n",
            name="two",
            rel="src/other.py",
        ),
        lib_env,
    )
    result = _bash(
        preamble
        + f'bh_source_constants "{one}"\nbh_source_constants "{two}"\n'
        + "echo AFTER\n",
        lib_env,
    )
    assert result.returncode != 0
    assert "AFTER" not in result.stdout
    assert "PROJECT_ROOT" in result.stderr


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_root_from_script_location(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """A script in src/ loads the file next to it; root is the project."""
    py_file = make_project()
    _generate(py_file, lib_env)
    script = py_file.parent / "run.sh"
    script.write_text(
        "#!/usr/bin/env bash\n"
        + PREAMBLE
        + 'bh_source_constants "$(dirname "${BASH_SOURCE[0]}")/'
        + 'project_constants.sh"\n'
        + 'echo "${PROJECT_ROOT}"\n'
    )
    result = _run_script(script, lib_env)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(py_file.parent.parent.resolve())


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.mark.parametrize("preamble", [PREAMBLE, LAX_PREAMBLE])
def test_spool_copy_exits_with_hint(
    tmp_path: Path, lib_env: dict[str, str], preamble: str
) -> None:
    """sbatch runs a copy from a spool dir: no constants there, so exit.

    Exits even without set -e, and names the missing file.
    """
    spool = tmp_path / "spool" / "job1"
    spool.mkdir(parents=True)
    script = spool / "slurm_script"
    script.write_text(
        preamble
        + 'bh_source_constants "$(dirname "${BASH_SOURCE[0]}")/'
        + 'project_constants.sh"\necho AFTER\n'
    )
    result = _run_script(script, lib_env)
    assert result.returncode != 0
    assert "AFTER" not in result.stdout
    assert "project_constants.py" in result.stderr
    assert "sbatch" in result.stderr


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# STALE, MISSING AND WRONG FILES


@pytest.mark.parametrize("preamble", [PREAMBLE, LAX_PREAMBLE])
def test_stale_constants_exit(
    make_project: Callable[..., Path],
    lib_env: dict[str, str],
    preamble: str,
) -> None:
    """Editing the .py after generating stops the script."""
    py_file = make_project()
    sh_file = _generate(py_file, lib_env)
    py_file.write_text(py_file.read_text() + "\n# edited\n")
    result = _bash(
        preamble + f'bh_source_constants "{sh_file}"\necho AFTER\n',
        lib_env,
    )
    assert result.returncode != 0
    assert "AFTER" not in result.stdout
    assert "out of date" in result.stderr
    assert f"bh_gen_constants.py {py_file}" in result.stderr


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_missing_generated_file_exits(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """A .py without its .sh: exit with the command that generates it."""
    py_file = make_project()
    result = _bash(
        PREAMBLE
        + f'bh_source_constants "{py_file.with_suffix(".sh")}"\n'
        + "echo AFTER\n",
        lib_env,
    )
    assert result.returncode != 0
    assert "AFTER" not in result.stdout
    assert f"bh_gen_constants.py {py_file}" in result.stderr


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_missing_hash_line_exits(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """A hand-written file without the sha256 header is refused."""
    sh_file = make_project().with_suffix(".sh")
    sh_file.write_text("readonly X=1\n")
    result = _bash(
        PREAMBLE + f'bh_source_constants "{sh_file}"\necho AFTER\n',
        lib_env,
    )
    assert result.returncode != 0
    assert "AFTER" not in result.stdout
    assert "sha256" in result.stderr


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.mark.parametrize("argument", ["", "consts.py"])
def test_bad_argument_exits(
    lib_env: dict[str, str], tmp_path: Path, argument: str
) -> None:
    """No argument, or one that is not a .sh file, exits with a message."""
    result = _bash(
        LAX_PREAMBLE + f'bh_source_constants "{argument}"\necho AFTER\n',
        lib_env,
        cwd=tmp_path,
    )
    assert result.returncode != 0
    assert "AFTER" not in result.stdout
    assert ".sh" in result.stderr


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# HASHING


def test_sha256_matches_python(tmp_path: Path, lib_env: dict[str, str]) -> None:
    """_bh_sha256 gives the same digest as Python's hashlib."""
    target = tmp_path / "f.txt"
    target.write_bytes(b"some bytes\n")
    result = _bash(f'. bh_constants.sh\n_bh_sha256 "{target}"\n', lib_env)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == hashlib.sha256(b"some bytes\n").hexdigest()
