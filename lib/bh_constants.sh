# shellcheck shell=bash
# @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@ #
# Project constants for bash scripts, generated from Python.                  #
#                                                                             #
# A project keeps its constants in a Python module, e.g.                      #
# src/project_constants.py (the single source of truth).                      #
# bh_gen_constants.py writes src/project_constants.sh next to it. That file  #
# sets PROJECT_ROOT from its own location (by default the parent of its      #
# directory) and defines the constants. This library checks the .sh is not   #
# out of date with the .py, then sources it. Needs bash-helpers/lib on PATH. #
#                                                                             #
# Usage, after shflags parsing and before `set -euo pipefail`:                #
#   . bh_constants.sh                                                         #
#   set -euo pipefail                                                         #
#   bh_source_constants "$(dirname "${BASH_SOURCE[0]}")/project_constants.sh" #
#   echo "${PROJECT_ROOT}" "${PATHS_DATA}"                                    #
#                                                                             #
# bh_source_constants exits the script on error (not just returns), so a     #
# missing or stale constants file can never be used, with or without set -e. #
# @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@ #

# shellcheck disable=SC1091  # found on PATH at runtime
. bh_utils.sh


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
# Source a generated constants file after checking it matches its .py.
#
# The .py with the same name must sit next to the .sh; the sha256 in the
# .sh header must match it. Sourcing sets the readonly PROJECT_ROOT (from
# the file's own location) and the <CLASS>_<ATTR> constants.
#
# Parameters
# ----------
#   $1 - sh_file : The generated file, e.g. <root>/src/project_constants.sh.
#
# Returns
# -------
#   0 on success, also when the file was already sourced. Exits the script
#   with 1 if the argument is no .sh file, the .py or .sh is missing, the
#   .sh has no sha256 header or is out of date, or PROJECT_ROOT is already
#   set to another project; the message says how to fix it.
#
# Outputs
# -------
#   Defines PROJECT_ROOT and the constants in the calling shell.
#
# Example
# -------
#   bh_source_constants "$(dirname "${BASH_SOURCE[0]}")/project_constants.sh"
#   bh_source_constants "${FLAGS_root}/src/project_constants.sh"
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
bh_source_constants() {
    local sh_file="${1-}"
    local py_file
    local regen
    local expected
    local actual
    if [[ "${sh_file}" != *.sh ]]; then
        error_msg "bh_source_constants: give the constants .sh file path"
        exit 1
    fi
    py_file="${sh_file%.sh}.py"
    regen="bh_gen_constants.py ${py_file}"
    if [[ ! -f "${py_file}" ]]; then
        error_msg "constants module not found: ${py_file}"
        # error_msg prints only its first argument: one string
        error_msg "is the path right? Under sbatch the script runs from a \
copy, so pass the project root (e.g. --root)"
        exit 1
    fi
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
        error_msg "regenerate with: ${regen} (add --root if the project \
root is not its grandparent)"
        exit 1
    fi
    # shellcheck disable=SC1090  # generated per project, path known at runtime
    if ! . "${sh_file}"; then
        exit 1
    fi
}
