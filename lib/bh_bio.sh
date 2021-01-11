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
