"""End-to-end tests: generate project_constants.sh and use it from bash.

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


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# HELPERS


def _generate(root: Path, env: dict[str, str]) -> None:
    """Run the generator command for a project and assert it succeeded."""
    result = subprocess.run(
        [sys.executable, str(GENERATOR), "--project", str(root)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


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
# VALUES


def test_values_round_trip(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """Every exported value reads back exactly in bash."""
    root = make_project()
    _generate(root, lib_env)
    result = _bash(
        PREAMBLE
        + f'bh_project_root "{root}" ""\n'
        + "bh_source_constants\n"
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
    real = root.resolve()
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
    root = make_project()
    _generate(root, lib_env)
    moved = tmp_path / "other machine" / "proj"
    shutil.copytree(root, moved)
    result = _bash(
        PREAMBLE
        + f'bh_project_root "{moved}" ""\n'
        + 'bh_source_constants\necho "${PATHS_DATA}"\n',
        lib_env,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(moved.resolve() / "data")


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_constants_are_readonly(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """Assigning to a constant after sourcing fails."""
    root = make_project()
    _generate(root, lib_env)
    result = _bash(
        PREAMBLE
        + f'bh_project_root "{root}" ""\nbh_source_constants\n'
        + "CONSTANTS_COUNT=5\necho AFTER\n",
        lib_env,
    )
    assert result.returncode != 0
    assert "AFTER" not in result.stdout


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_sourcing_twice_is_harmless(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """A second bh_source_constants call is a no-op, not a readonly error."""
    root = make_project()
    _generate(root, lib_env)
    result = _bash(
        PREAMBLE
        + f'bh_project_root "{root}" ""\n'
        + 'bh_source_constants\nbh_source_constants\necho "${PATHS_DATA}"\n',
        lib_env,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(root.resolve() / "data")


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_generated_file_needs_project_root(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """Sourcing the file directly without PROJECT_ROOT stops the script."""
    root = make_project()
    _generate(root, lib_env)
    result = _bash(
        f'set -euo pipefail\n. "{root}/src/project_constants.sh"\n'
        + "echo AFTER\n",
        lib_env,
    )
    assert result.returncode != 0
    assert "AFTER" not in result.stdout
    assert "PROJECT_ROOT" in result.stderr


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.mark.skipif(
    shutil.which("shellcheck") is None, reason="shellcheck not installed"
)
def test_generated_file_passes_shellcheck(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """The generated file is clean under shellcheck."""
    root = make_project()
    _generate(root, lib_env)
    result = subprocess.run(
        ["shellcheck", str(root / "src" / "project_constants.sh")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# PROJECT ROOT


def test_root_from_script_location(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """Without --root, the parent of the script's directory is the root."""
    root = make_project()
    script = root / "src" / "run.sh"
    script.write_text(
        "#!/usr/bin/env bash\n"
        + PREAMBLE
        + 'bh_project_root "" "${BASH_SOURCE[0]}"\necho "${PROJECT_ROOT}"\n'
    )
    result = subprocess.run(
        ["bash", str(script)],
        env=lib_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(root.resolve())


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_relative_root_becomes_absolute(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """A relative --root is resolved to an absolute path."""
    root = make_project()
    result = _bash(
        PREAMBLE + 'bh_project_root "proj" ""\necho "${PROJECT_ROOT}"\n',
        lib_env,
        cwd=root.parent,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(root.resolve())


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_root_is_readonly(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """PROJECT_ROOT cannot be changed after bh_project_root."""
    root = make_project()
    result = _bash(
        PREAMBLE + f'bh_project_root "{root}" ""\n'
        "PROJECT_ROOT=/elsewhere\necho AFTER\n",
        lib_env,
    )
    assert result.returncode != 0
    assert "AFTER" not in result.stdout


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_root_same_twice_is_fine_different_exits(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """Calling again with the same root is a no-op; another root exits."""
    one = make_project(name="one")
    two = make_project(name="two")
    same = _bash(
        PREAMBLE
        + f'bh_project_root "{one}" ""\nbh_project_root "{one}" ""\n'
        + "echo AFTER\n",
        lib_env,
    )
    assert same.returncode == 0, same.stderr
    other = _bash(
        PREAMBLE
        + f'bh_project_root "{one}" ""\nbh_project_root "{two}" ""\n'
        + "echo AFTER\n",
        lib_env,
    )
    assert other.returncode != 0
    assert "AFTER" not in other.stdout


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
@pytest.mark.parametrize("strict", [True, False])
def test_wrong_root_exits_with_hint(
    tmp_path: Path, lib_env: dict[str, str], strict: bool
) -> None:
    """A dir without src/project_constants.py exits, even without set -e.

    Mimics sbatch: the script runs from a spool dir copy, so its parent is
    no project. The error hints at --root.
    """
    spool = tmp_path / "spool" / "job1"
    spool.mkdir(parents=True)
    preamble = PREAMBLE if strict else ". bh_constants.sh\n"
    script = spool / "slurm_script"
    script.write_text(
        preamble + 'bh_project_root "" "${BASH_SOURCE[0]}"\necho AFTER\n'
    )
    result = subprocess.run(
        ["bash", str(script)],
        env=lib_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "AFTER" not in result.stdout
    assert "src/project_constants.py" in result.stderr
    assert "--root" in result.stderr


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# STALE AND MISSING FILES


@pytest.mark.parametrize("strict", [True, False])
def test_stale_constants_exit(
    make_project: Callable[..., Path],
    lib_env: dict[str, str],
    strict: bool,
) -> None:
    """Editing project_constants.py after generating stops the script."""
    root = make_project()
    _generate(root, lib_env)
    py = root / "src" / "project_constants.py"
    py.write_text(py.read_text() + "\n# edited\n")
    preamble = PREAMBLE if strict else ". bh_constants.sh\n"
    result = _bash(
        preamble
        + f'bh_project_root "{root}" ""\nbh_source_constants\necho AFTER\n',
        lib_env,
    )
    assert result.returncode != 0
    assert "AFTER" not in result.stdout
    assert "out of date" in result.stderr
    assert "bh_gen_constants.py --project" in result.stderr


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_missing_generated_file_exits(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """No project_constants.sh: exit with the command that generates it."""
    root = make_project()
    result = _bash(
        PREAMBLE
        + f'bh_project_root "{root}" ""\nbh_source_constants\necho AFTER\n',
        lib_env,
    )
    assert result.returncode != 0
    assert "AFTER" not in result.stdout
    assert "bh_gen_constants.py --project" in result.stderr


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_missing_hash_line_exits(
    make_project: Callable[..., Path], lib_env: dict[str, str]
) -> None:
    """A hand-written file without the sha256 header is refused."""
    root = make_project()
    (root / "src" / "project_constants.sh").write_text("readonly X=1\n")
    result = _bash(
        PREAMBLE
        + f'bh_project_root "{root}" ""\nbh_source_constants\necho AFTER\n',
        lib_env,
    )
    assert result.returncode != 0
    assert "AFTER" not in result.stdout
    assert "sha256" in result.stderr


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_source_constants_without_root_exits(
    lib_env: dict[str, str],
) -> None:
    """bh_source_constants before bh_project_root exits with a message."""
    result = _bash(PREAMBLE + "bh_source_constants\necho AFTER\n", lib_env)
    assert result.returncode != 0
    assert "AFTER" not in result.stdout
    assert "bh_project_root" in result.stderr


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# HASHING


def test_sha256_matches_python(tmp_path: Path, lib_env: dict[str, str]) -> None:
    """_bh_sha256 gives the same digest as Python's hashlib."""
    target = tmp_path / "f.txt"
    target.write_bytes(b"some bytes\n")
    result = _bash(f'. bh_constants.sh\n_bh_sha256 "{target}"\n', lib_env)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == hashlib.sha256(b"some bytes\n").hexdigest()
