# @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@ #
# A set of functions that I find useful to have around when creating bash     #
# scripts. Some of the functions required that bh_init.sh is called first,    #
# these are indicated in their docstrings                                     #
# @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@ #


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# When passed a directory path, this will create it (using mkdir -p) and set
# it to a global OUTDIR variable. It will also echo out the location of the
# output directory (if VERBOSE=0). This required that info_msg is available
# (i.e bh_init.sh has been called).
#
# Globals:
#   None
# Arguments:
#   $1: The name of the output directory you want set
# Outputs:
#   None but it does set a global OUTDIR variable
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
set_global_outdir() {
    if [ $# -eq 0 ]; then
        echo 'error: outdir is missing' >&2
        flags_help
        exit 1
    fi
    OUTDIR=$1
    mkdir -p "$OUTDIR"
    info_msg "output directory: $OUTDIR"
}

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
check_dir_readable() {
    local dir_name="$1"

    if [[ ! -d "$dir_name" ]] || [[ ! -r "$dir_name" ]]; then
        error_msg "not readable: $dir_name"
        exit 1
    fi
}

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
check_dir_writable() {
    local dir_name="$1"

    if [[ ! -d "$dir_name" ]] || [[ ! -w "$dir_name" ]]; then
        error_msg "not readable: $dir_name"
        exit 1
    fi
}

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# Return the 1-based position of a string in an array
#
# Globals:
#   None
# Arguments:
#   $1: The name of what we want to find in the array
#   $@: The array we want to check
# Outputs:
#   The 1-based index position of $1 in the array, or -1 if it is not found
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
get_index_one() {
    local col_name="$1"
    shift
    local columns=("$@")

    local idx="1"
    local colno="-1"
    for i in "${columns[@]}"; do
        if [[ "$i" == "$col_name" ]]; then
            colno="$idx"
            break
        fi
        idx=$(( idx + 1 ))
    done
    echo "$colno"
}

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# Return the 0-based position of a string in an array
#
# Globals:
#   None
# Arguments:
#   $1: The name of what we want to find in the array
#   $@: The array we want to check
# Outputs:
#   The 0-based index position of $1 in the array, or -1 if it is not found
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
get_index_zero() {
    local col_name="$1"
    shift
    local columns=("$@")

    local idx="0"
    local colno="-1"
    for i in "${columns[@]}"; do
        if [[ "$i" == "$col_name" ]]; then
            colno="$idx"
            break
        fi
        idx=$(( idx + 1 ))
    done
    echo "$colno"
}

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# Given an array of integers this returns the rank order of the integers in
# the same order that they were passed to the function. I would only use this
# so small sets. I mainly use this to determine column index after cutting
# columns from a file.
#
# Globals:
#   None
# Arguments:
#   $@: An integer array
# Outputs:
#   $@: An integer array but with the rank order of the integers that were
#       passed in
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
rank_order() {
    local integers=("$@")

    # This is a bit nasty but I could not think of any other way to do it off
    # the top of my head
    echo ${integers[@]} |
        tr ' ' '\n' |
        awk '{print $1,NR}' |
        sort -n -k1,1 |
        awk '{print $0, NR}' |
        sort -k2,2 |
        cut -d' ' -f3 |
        tr '\n' ' '
}

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# Set the sort parameters in an array. This sets up "optional" sort arguments
# such as `--compressed`, `--parallel`, `--buffer-size` and `--tmp-dir` (not
# strictly an argument to sort). These are performance options for sort and
# might vary depending on the user requirements.
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
set_sort_args() {
    # Initialise the global
    SORT_ARGS=()

    # If set -e is on I need to switch off while I check for cmd-line args
    # being set
    has_e=${-//[^e]/}
    if [[ "$has_e" == 'e' ]]; then
        set +e
    fi

    if [[ -d "$FLAGS_tmp_dir" ]]; then
       SORT_ARGS+=('-T' "$FLAGS_tmp_dir")
    fi

    if [[ "$FLAGS_parallel" -gt 1 ]]; then
        SORT_ARGS+=('--parallel' "$FLAGS_parallel")
    fi

    if [[ ! -z "$FLAGS_buffer_size" ]] && [[ "$FLAGS_buffer_size" -gt 0 ]]; then
        SORT_ARGS+=('-S' "$FLAGS_buffer_size")
    fi

    if [[ "$has_e" == 'e' ]]; then
        set -e
    fi
}


check_positional_args() {
    local expected="$1"
    shift
    local args=("$@")

    if [[ ${#args[@]} -ne $expected ]]; then
        error_msg "positional args expected '$expected' got '${#args[@]}'"
        return 1
    fi
    return 0
}
