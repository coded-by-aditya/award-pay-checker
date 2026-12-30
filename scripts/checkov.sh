#!/usr/bin/env bash
# Prove checkov works, then scan the repo with it.
# Usage: uv run --locked --only-group checkov scripts/checkov.sh
#
# Why the proof: Homebrew's checkov 3.4.20 shipped without most of its rules.
# It passed a wide-open bucket and exited 0. A silent scanner is worse than none.
set -euo pipefail
cd "$(dirname "$0")/.."

# Uses the project config, so skipping this rule there also fails the proof
verdict() {
  checkov --directory "tests/checkov/$1" --framework terraform --config-file .checkov.yaml \
    --output json --soft-fail |
    jq -r '[.results | (.failed_checks, .passed_checks)[] | select(.check_id == "CKV2_AWS_6") | .check_result.result] | join(",")'
}

expect() {
  got=$(verdict "$1")
  if [ "$got" != "$2" ]; then
    echo "SELF-TEST FAILED: $1 should be $2 for CKV2_AWS_6, but checkov said '${got:-nothing}'" >&2
    exit 1
  fi
  echo "self-test ok: $1 is $2"
}

expect open_bucket FAILED
expect blocked_bucket PASSED

# The self-test bucket is bad on purpose, so leave it out of the real scan
checkov --directory . --framework terraform github_actions --config-file .checkov.yaml \
  --skip-path tests/checkov --compact --quiet
echo "repo scan ok"
