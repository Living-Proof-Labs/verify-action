#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# One call to `livingproof verifier run`. Config and output are flags.
# Optional overrides use the CLI environment variables. An empty
# LIVINGPROOF_VERIFIER_EVALUATOR is not an override.
set -euo pipefail

export LIVINGPROOF_VERIFIER_EVALUATOR="${INPUT_EVALUATORS:-}"
export LIVINGPROOF_VERIFIER_SCENARIO="${INPUT_SCENARIO:-}"
export LIVINGPROOF_VERIFIER_ROBOT="${INPUT_ROBOT:-}"
export LIVINGPROOF_VERIFIER_SIM="${INPUT_SIM:-}"
export LIVINGPROOF_VERIFIER_MEDIA="${INPUT_MEDIA:-}"
export LIVINGPROOF_VERIFIER_COMMIT="${INPUT_COMMIT:-}"
export LIVINGPROOF_VERIFIER_CI_RUN_URL="${INPUT_CI_RUN_URL:-}"

result_file="${RUNNER_TEMP:-${TMPDIR:-/tmp}}/livingproof-verifier-result.env"
export LIVINGPROOF_VERIFIER_RESULT_FILE="$result_file"
rm -f "$result_file"

livingproof verifier run --config "$INPUT_CONFIG" --output "$INPUT_OUTPUT"

if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
  cat "$result_file" >> "$GITHUB_OUTPUT"
fi
