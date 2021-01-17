# @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@ #
# Not much in here but a could of functions that are useful for either passing #
# through VCF headers or stripping them on the fly                             #
# @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@ #

# Some useful constants
VCF_CHR_NAME=1
VCF_START_POS=2
VCF_VAR_ID=3
VCF_REF_ALLELE=4
VCF_ALT_ALLELES=5
VCF_QUALITY=6
VCF_FILTER=7
VCF_INFO=8
VCF_FORMAT=9

HUMAN_AUTOSOMES=(
    1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22
)

HUMAN_SEX_CHROMOSOMES=(
    X Y
)

HUMAN_EXTRA_CHROMOSOMES=(
    MT
)

VCF_BASE_HEADER=(
    "#CHROM"
    "POS"
    "ID"
    "REF"
    "ALT"
    "QUAL"
    "FILTER"
    "INFO"
)

VCF_SAMPLE_HEADER=(
    ${VCF_BASE_HEADER[@]}
    "FORMAT"
)

# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# This passes the VCF header over a piped call but it is still output to
# STDOUT the other side
# so the command below will output the vcf header and the first 10 variants
# from the vcf file no matter how long the vcf header is. Note there is no pipe
# between `vcf_header_pass` and `head`:
# `zcat vcf_file.vcf.gz | vcf_header_pass head -n10`
#
# # Globals:
#   None
# Arguments:
#   $@: A command call with arguments
# Outputs:
#   vcf_header: The VCF header
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
vcf_header_pass() {
    while true; do
	      IFS= read -r header

	      if [[ "$header" =~ ^## ]]; then
	          printf '%s\n' "$header"
	          continue
	      elif [[ "$header" =~ ^#CHROM ]]; then
	          printf '%s\n' "$header"
	          break
	      else
	          echo "not a vcf!" 1>&2
	      fi
    done
    "$@"
}


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# This strips the VCF header before a piped call but leaves the `#CHROM` row
# (sample header) the remainder of the vcf file is output to the command.
# So the command below will output the first 10 variants from the vcf file no
# matter how long the vcf header is. Note there is no pipe between
# `vcf_header_pass` and `head`:
# `zcat vcf_file.vcf.gz | vcf_header_pass head -n10`
#
# # Globals:
#   None
# Arguments:
#   $@: A command call with arguments
# Outputs:
#   header: The sample header
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
vcf_header_strip() {
    while true; do
	      IFS= read -r header

	      if [[ "$header" =~ ^## ]]; then
	          continue
	      elif [[ "$header" =~ ^#CHROM ]]; then
	          printf '%s\n' "$header"
            # echo "$header"
	          break
	      else
	          echo "not a vcf!" 1>&2
	      fi
    done
    "$@"
}


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# This strips the full VCF header before a piped call, including the `#CHROM`
# row (sample header) the remainder of the vcf file is output to the command.
# So the command below will output the first 10 variants from the vcf file no
# matter how long the vcf header is. Note there is no pipe between
# `vcf_header_pass` and `head`:
# `zcat vcf_file.vcf.gz | vcf_header_pass head -n10`
#
# # Globals:
#   None
# Arguments:
#   $@: A command call with arguments
# Outputs:
#   header: The sample header
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
vcf_header_full_strip() {
    while true; do
	      IFS= read -r header

	      if [[ "$header" =~ ^## ]]; then
	          continue
	      elif [[ "$header" =~ ^#CHROM ]]; then
	          break
	      else
	          echo "not a vcf!" 1>&2
	      fi
    done
    "$@"
}


# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# Make sure the chromosome string input is valid. This is designed to process
# chromosome names from the command line given as a comma separated string and
# validate them against a set of valid chromosome names. This requires
# bh_utls.sh to be sourced in.
#
# Globals Required:
#   An array called CHR_NAMES with the valid chromosomes
# Arguments:
#   $1: A comma separated string of chromosomes passed by the user
# Globals Set:
#   An array called process_chrs with the validated chromosomes
# Returns:
#   1 if the chromosomes could not be validated and 0 if they can
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
check_chr_names() {
    local chr_name_str="$1"

    if [[ "$chr_name_str" == "" ]] || [[ "$chr_name_str" =~ ^\s+$ ]]; then
        process_chrs=("${CHR_NAMES[@]}")
    else
        process_chrs=($(echo "$chr_name_str" | tr ',' ' '))
        for i in "${process_chrs[@]}"; do
            idx=$(get_index_zero "$i" "${CHR_NAMES[@]}")

            if [[ $idx -eq -1 ]]; then
                error_msg "unknown chromosome: $i"
                error_exit "$LINENO"
            fi
        done
    fi
}
