# shellcheck shell=bash
# @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@ #
# Project constants for bash scripts, generated from Python.                  #
#                                                                             #
# A project keeps its constants in src/project_constants.py (the single       #
# source of truth). bh_gen_constants.py writes src/project_constants.sh from  #
# it; this library finds the project root and sources that file, after       #
# checking it is not out of date. Requires bash-helpers/lib on $PATH.         #
#                                                                             #
# Usage, after shflags parsing and before `set -euo pipefail`:                #
#   . bh_constants.sh                                                         #
#   set -euo pipefail                                                         #
#   bh_project_root "${FLAGS_root}" "${BASH_SOURCE[0]}"                       #
#   bh_source_constants                                                       #
#   echo "${PATHS_DATA}"                                                      #
#                                                                             #
# Both functions exit the script on error (not just return), so a missing or #
# stale constants file can never be used, with or without `set -e`.          #
# @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@ #

# shellcheck disable=SC1091  # found on PATH at runtime
. bh_utils.sh

# layout of a project, relative to its root (not readonly: may be re-sourced)
BH_CONSTANTS_PY="src/project_constants.py"
BH_CONSTANTS_SH="src/project_constants.sh"
BH_CONSTANTS_REGEN="bh_gen_constants.py --project"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# Print the sha256 hex digest of a file (sha256sum, else shasum -a 256).
#
# Parameters
# ----------
#   $1 - file : File to hash.
#
# Returns
# -------
#   0 on success, 1 if no hashing tool is found or the file is unreadable.
#
# Outputs
# -------
#   The 64-character hex digest on stdout.
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
_bh_sha256() {
    local file="${1:?Error: file required}"
    local -a hasher
    if [[ ! -r "${file}" ]]; then
        error_msg "cannot read file to hash: ${file}"
        return 1
    fi
    if command -v sha256sum > /dev/null 2>&1; then
        hasher=(sha256sum)
    elif command -v shasum > /dev/null 2>&1; then
        hasher=(shasum -a 256)
    else
        error_msg "neither sha256sum nor shasum found on PATH"
        return 1
    fi
    local digest
    digest="$("${hasher[@]}" "${file}")" || return 1
    echo "${digest%% *}"
}


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# Set the readonly global PROJECT_ROOT to the absolute project root.
#
# Uses the --root value if given, otherwise the parent of the script's
# directory (scripts live in <root>/src/). Either way the result must hold
# src/project_constants.py, so a wrong guess fails loudly: under sbatch the
# script runs from a spool-dir copy, and --root is then required.
#
# Parameters
# ----------
#   $1 - root_flag   : Value of --root; may be empty.
#   $2 - script_path : The calling script, i.e. "${BASH_SOURCE[0]}".
#
# Returns
# -------
#   0 on success (also when PROJECT_ROOT is already this root). Exits the
#   script with 1 if the root holds no src/project_constants.py, or if
#   PROJECT_ROOT is already set to another directory.
#
# Example
# -------
#   bh_project_root "${FLAGS_root}" "${BASH_SOURCE[0]}"
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
bh_project_root() {
    local root_flag="${1-}"
    local script_path="${2-}"
    local candidate
    local resolved
    if [[ -n "${root_flag}" ]]; then
        candidate="${root_flag}"
    elif [[ -n "${script_path}" ]]; then
        candidate="$(dirname "${script_path}")/.."
    else
        error_msg "bh_project_root: give --root or the script path"
        exit 1
    fi
    if [[ ! -f "${candidate}/${BH_CONSTANTS_PY}" ]]; then
        error_msg "not a project root (no ${BH_CONSTANTS_PY}): ${candidate}"
        if [[ -z "${root_flag}" ]]; then
            # error_msg prints only its first argument: one string
            error_msg "pass the project root with --root (required under \
sbatch, which runs a copy of the script)"
        fi
        exit 1
    fi
    resolved="$(cd "${candidate}" && pwd -P)"
    if [[ -n "${PROJECT_ROOT:-}" ]]; then
        if [[ "${PROJECT_ROOT}" == "${resolved}" ]]; then
            return 0
        fi
        error_msg "PROJECT_ROOT is already ${PROJECT_ROOT}, not ${resolved}"
        exit 1
    fi
    PROJECT_ROOT="${resolved}"
    readonly PROJECT_ROOT
}


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# Source ${PROJECT_ROOT}/src/project_constants.sh after checking it matches
# src/project_constants.py (sha256 in its header).
#
# Parameters
# ----------
#   None; needs PROJECT_ROOT (see bh_project_root).
#
# Returns
# -------
#   0 on success. Exits the script with 1 if PROJECT_ROOT is unset, the
#   generated file is missing or has no sha256 header, or it is out of
#   date; the message names the command that regenerates it.
#
# Outputs
# -------
#   Defines the readonly <CLASS>_<ATTR> constants in the calling shell.
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
bh_source_constants() {
    if [[ -z "${PROJECT_ROOT:-}" ]]; then
        error_msg "PROJECT_ROOT is not set: call bh_project_root first"
        exit 1
    fi
    local py_file="${PROJECT_ROOT}/${BH_CONSTANTS_PY}"
    local sh_file="${PROJECT_ROOT}/${BH_CONSTANTS_SH}"
    local regen="${BH_CONSTANTS_REGEN} ${PROJECT_ROOT}"
    local expected
    local actual
    if [[ ! -f "${sh_file}" ]]; then
        error_msg "missing ${sh_file}; generate it with: ${regen}"
        exit 1
    fi
    expected="$(sed -n 's/^# sha256: \([0-9a-f]\{64\}\)$/\1/p' "${sh_file}")"
    if [[ -z "${expected}" ]]; then
        error_msg "no '# sha256:' header in ${sh_file}; regenerate: ${regen}"
        exit 1
    fi
    if ! actual="$(_bh_sha256 "${py_file}")"; then
        exit 1
    fi
    if [[ "${expected}" != "${actual}" ]]; then
        error_msg "${sh_file} is out of date with ${py_file}"
        error_msg "regenerate with: ${regen}"
        exit 1
    fi
    # shellcheck disable=SC1090  # generated per project, path known at runtime
    . "${sh_file}"
}
