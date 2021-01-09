# A set of handy utility functions that you can source in to you bash scripts
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
check_outdir() {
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
# Name:
#   get_index_one
# Return the 1-based position of a string in an array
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
# Name:
#   get_index_zero
# Return the 0-based position of a string in an array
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
