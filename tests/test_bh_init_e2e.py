"""End-to-end tests for the exit traps set up by lib/bh_init.sh.

Each test runs a bash snippet that sources bh_init.sh exactly like a
project script does, then exits in a given way.
"""

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# IMPORTS

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

# writes the temp paths to a file, so the test can check them after exit
SETUP: str = """
. bh_init.sh
touch "${WORKING_DIR}/in_wd"
extra="${TMPDIR}/extra_tmp"
touch "${extra}"
TEMPFILES+=("${extra}")
src="${TMPDIR}/to_move"
touch "${src}"
MOVE_FROM+=("${src}")
MOVE_TO+=("${TMPDIR}/moved")
printf '%s\\n%s\\n' "${WORKING_DIR}" "${extra}" > "${TMPDIR}/paths"
"""


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# HELPERS


def _run(
    body: str, lib_env: dict[str, str], tmp_path: Path
) -> tuple[subprocess.CompletedProcess[str], Path, Path]:
    """Run SETUP plus ``body`` in bash; return the process and temp paths.

    Parameters
    ----------
    body : `str`
        Bash code run after SETUP, normally ending the script.
    lib_env : `dict` [`str`, `str`]
        Environment with bash-helpers/lib on PATH.
    tmp_path : `pathlib.Path`
        Directory used as TMPDIR for the script.

    Returns
    -------
    result : `subprocess.CompletedProcess`
        The finished bash process.
    working_dir : `pathlib.Path`
        The WORKING_DIR that bh_init.sh created.
    extra : `pathlib.Path`
        The temp file that was added to TEMPFILES.
    """
    env = dict(lib_env)
    env["TMPDIR"] = str(tmp_path)
    result = subprocess.run(
        ["bash", "-c", SETUP + body],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    working_dir, extra = (tmp_path / "paths").read_text().split()
    return result, Path(working_dir), Path(extra)


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# TESTS


@pytest.mark.parametrize("code", [2, 3, 42])
def test_nonzero_exit_removes_temp_files(
    code: int, lib_env: dict[str, str], tmp_path: Path
) -> None:
    """An explicit non-zero exit removes WORKING_DIR and TEMPFILES."""
    result, working_dir, extra = _run(f"exit {code}", lib_env, tmp_path)
    assert result.returncode == code, result.stderr
    assert not working_dir.exists()
    assert not extra.exists()


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_nonzero_exit_does_not_move_files(
    lib_env: dict[str, str], tmp_path: Path
) -> None:
    """A non-zero exit leaves MOVE_FROM files where they are."""
    result, _, _ = _run("exit 3", lib_env, tmp_path)
    assert result.returncode == 3, result.stderr
    assert (tmp_path / "to_move").exists()
    assert not (tmp_path / "moved").exists()
    assert "*** END ***" not in result.stdout + result.stderr


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_failing_command_removes_temp_files(
    lib_env: dict[str, str], tmp_path: Path
) -> None:
    """A failing command (ERR trap) removes temp files and exits 1."""
    result, working_dir, extra = _run("false", lib_env, tmp_path)
    assert result.returncode == 1, result.stderr
    assert not working_dir.exists()
    assert not extra.exists()


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_nonzero_exit_keeps_working_dir_if_requested(
    lib_env: dict[str, str], tmp_path: Path
) -> None:
    """With REMOVE_WD=1 a non-zero exit keeps WORKING_DIR."""
    result, working_dir, extra = _run(
        "REMOVE_WD=1\nexit 3", lib_env, tmp_path
    )
    assert result.returncode == 3, result.stderr
    assert working_dir.is_dir()
    assert not extra.exists()


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
def test_clean_exit_moves_and_removes(
    lib_env: dict[str, str], tmp_path: Path
) -> None:
    """A zero exit moves files, removes temp files and logs the end."""
    result, working_dir, extra = _run("exit 0", lib_env, tmp_path)
    assert result.returncode == 0, result.stderr
    assert not working_dir.exists()
    assert not extra.exists()
    assert (tmp_path / "moved").exists()
    assert not (tmp_path / "to_move").exists()
