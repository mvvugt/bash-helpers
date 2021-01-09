# An initialisation routine for setting up bash cleanup functions after this is
# called you can setup and cmdline args and then call init_traps.sh
# Functions common to all bash helper scripts. source in from helper script
START=$(date)
START_SECONDS=$(date '+%s')

# 1 is False 0 is True as per shflags
VERBOSE=1
if [[ ! -z "$FLAGS_verbose" ]] && [[ "$FLAGS_verbose" -eq 0 ]]; then
    VERBOSE=0
fi

# @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
# Store all the paths to the intermediate files, these will all be deleted when
# exitting cleanly or with an error. The "" is to stop unbound errors
TEMPFILES=("")

# This ensures that the working directory that s created is removed upon exit
# If this is set to 0 then it will not happen
REMOVE_WD=1

# Setup a working temp working directory
if [[ -z "$TMPDIR" ]]; then
    WORKING_DIR=$(mktemp -d)
else
    WORKING_DIR=$(mktemp -d -p"$TMPDIR")
fi

# Make a note of the directory the script is running in. We cd back into this
# when the program exits just in case we have moved out of during execution
RUN_DIR="$PWD"


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
body() {
    IFS= read -r header
    printf '%s\n' "$header"
    "$@"
}

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
error_msg() {
    # Output an error message
    local msg="[error] ""$1"

    # We output to STDERR and STDOUT
    echo "$msg" 1>&2
}

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
info_msg() {
    if [[ $VERBOSE -eq 0 ]]; then
        # Output an error message
        local msg="[info] ""$1"

        # We output to STDOUT
        echo "$msg"
    fi
}

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
calc_run_time() {
    local start_seconds="$1"
    if [[ -z $start_seconds ]]; then
	      info_msg "runtime: unable to calculate runtime"
    else
	      local end=$(date)
	      local end_seconds=$(date '+%s')

	      # To get the floating point numbers easier than bc
	      runtime_hours=$(awk -vstart="$start_seconds" -vend="$end_seconds" 'BEGIN{time=(end-start)/3600; printf "%.2fh", time}')
	      info_msg "ended at $end"
	      info_msg "runtime: $runtime_hours"
    fi
}

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
echo_prog_name() {
    local prog_path=$1

    # The program name
    if [[ $VERBOSE -eq 0 ]]; then
        echo "=== "$(basename $prog_path)" ==="
    fi
    info_msg "started at $START"
}


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
error_exit() {
    # Called if we exit with an error, takes the line number of where the error
    # took place
    local LN="$1"

    # Make sure we clean up all the temp files before exiting with an error
    # exit code
    rmtemp_files

    # Errors are output to STDERR and STDOUT
    echo "[fatal] error on or near, '$LN'" 1>&2
    echo "!!!! ERROR EXIT !!!!" 1>&2

    cd "$RUN_DIR"
    exit 1
}

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
clean_exit() {
    # Only run the exit cleanup if we have exited cleanly, this condition has
    # been added as the EXIT trap is fireing when it is erroring out
    if [[ $? -eq 0 ]]; then
	      # Called if we exit cleanly
	      rmtemp_files

	      # calculate the runtime
	      calc_run_time "$START_SECONDS"
	      info_msg "*** END ***"
    fi

    cd "$RUN_DIR"
    exit $?
}

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
rmtemp_files() {
    # Ensure all the temp directories and files created in this script are
    # removed when it exists

    if [[ $REMOVE_WD -eq 1 ]] && [[ "$WORKING_DIR" != "" ]]; then
        rm -r "$WORKING_DIR"
    fi

    # Not strictly necessary but just in case the above fails
    for i in ${TEMPFILES[@]}; do
	      if [[ -e "$i" ]]; then
	          info_msg "deleting $i"
	          rm "$i"
	      fi
    done
}

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# If using shflags and have the global FLAGS_HELP set to a usage string, this
# will output it to STDERR
# Globals:
#   FLAGS_HELP
# Arguments:
#   None
# Outputs:
#   None
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
echo_help() {
    flags_help
    # echo "$FLAGS_HELP" 1>&2
}

# Also, don't forget set -x if you want to debug
set -Euo pipefail

# If the script works, the function will be called and all the tmp files
# removed
trap 'clean_exit' EXIT

# If any command fail, or cntrl+C, then the exit function will be
# called.
trap 'error_exit $LINENO' SIGINT ERR SIGTERM

