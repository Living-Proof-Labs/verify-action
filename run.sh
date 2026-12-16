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

tmp="${RUNNER_TEMP:-${TMPDIR:-/tmp}}"
tmp_abs="$(cd -- "$tmp" && pwd -P)"
result_file="${tmp_abs}/livingproof-verifier-result.env"
export LIVINGPROOF_VERIFIER_RESULT_FILE="$result_file"
rm -f "$result_file"

if [[ -n "${INPUT_IMAGE:-}" ]]; then
  resolved_image="${INPUT_IMAGE}"
  if [[ -n "${INPUT_IMAGE_VERSION:-}" ]]; then
    if [[ "$INPUT_IMAGE" == *@* || "${INPUT_IMAGE##*/}" == *:* ]]; then
      printf 'image-version cannot be combined with a tagged or digest-pinned image: %s\n' "$INPUT_IMAGE" >&2
      exit 1
    fi
    resolved_image="${resolved_image}:${INPUT_IMAGE_VERSION}"
  fi

  if [[ -z "${INPUT_OUTPUT:-}" ]]; then
    printf 'output is empty\n' >&2
    exit 1
  fi

  image_ref=""
  if [[ "$resolved_image" =~ ^[^@[:space:]]+@sha256:[0-9a-f]{64}$ ]]; then
    image_ref="$resolved_image"
  else
    if ! docker image inspect "$resolved_image" >/dev/null 2>&1; then
      docker pull "$resolved_image" >/dev/null
    fi
    repo="${resolved_image%%@*}"
    if [[ "${repo##*/}" == *:* ]]; then
      repo="${repo%:*}"
    fi
    digest=""
    while IFS= read -r entry; do
      if [[ "$entry" == "${repo}@sha256:"* ]]; then
        digest="${entry#*@}"
        break
      fi
      if [[ -z "$digest" && "$entry" =~ ^[^@[:space:]]+@(sha256:[0-9a-f]{64})$ ]]; then
        digest="${BASH_REMATCH[1]}"
      fi
    done < <(docker image inspect --format '{{range .RepoDigests}}{{.}}{{"\n"}}{{end}}' "$resolved_image")
    if [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]; then
      image_ref="${resolved_image}@${digest}"
    fi
  fi

  pwd_abs="$(pwd -P)"
  ws_abs=""
  if [[ -n "${GITHUB_WORKSPACE:-}" && -d "${GITHUB_WORKSPACE}" ]]; then
    ws_abs="$(cd -- "$GITHUB_WORKSPACE" && pwd -P)"
  fi

  if [[ ! -e "$INPUT_OUTPUT" && ! -L "$INPUT_OUTPUT" ]]; then
    mkdir -p -- "$INPUT_OUTPUT"
  fi
  if [[ -d "$INPUT_OUTPUT" ]]; then
    output_abs="$(cd -- "$INPUT_OUTPUT" && pwd -P)"
    output_arg="$output_abs"
  else
    output_parent="$(dirname -- "$INPUT_OUTPUT")"
    mkdir -p -- "$output_parent"
    output_abs="$(cd -- "$output_parent" && pwd -P)"
    output_arg="${output_abs}/$(basename -- "$INPUT_OUTPUT")"
  fi

  config_arg="${INPUT_CONFIG:-}"
  config_dir=""
  if [[ -n "$config_arg" && -e "$config_arg" ]]; then
    config_arg="$(readlink -f -- "$config_arg")"
    config_dir="$(dirname -- "$config_arg")"
  fi

  evaluator_dirs=()
  if [[ -n "${INPUT_EVALUATORS:-}" ]]; then
    IFS=$' \t\n' read -r -a ev_paths <<<"$INPUT_EVALUATORS"
    resolved_evaluators=()
    for ev_path in "${ev_paths[@]+"${ev_paths[@]}"}"; do
      if [[ -e "$ev_path" ]]; then
        ev_abs="$(readlink -f -- "$ev_path")"
        evaluator_dirs+=("$(dirname -- "$ev_abs")")
        if [[ "$ev_abs" == *[[:space:]]* ]]; then
          if [[ "$ev_abs" == "$pwd_abs"/* && "${ev_abs#"$pwd_abs"/}" != *[[:space:]]* ]]; then
            resolved_evaluators+=("${ev_abs#"$pwd_abs"/}")
          else
            resolved_evaluators+=("$ev_path")
          fi
        else
          resolved_evaluators+=("$ev_abs")
        fi
      else
        resolved_evaluators+=("$ev_path")
      fi
    done
    if [[ ${#resolved_evaluators[@]} -gt 0 ]]; then
      LIVINGPROOF_VERIFIER_EVALUATOR="${resolved_evaluators[*]}"
    fi
  fi

  mounted_ro=()
  mounted_rw=()

  is_exact_or_child_of() {
    local target="$1" parent
    shift
    for parent in "$@"; do
      if [[ "$parent" == "/" || "$target" == "$parent" || "$target" == "$parent"/* ]]; then
        return 0
      fi
    done
    return 1
  }

  mount_ro_dir() {
    local dir="$1"
    if [[ -z "$dir" || "$dir" == "/" ]]; then
      return 0
    fi
    if [[ "$dir" == "$tmp_abs" || "$dir" == "$output_abs" ]]; then
      return 0
    fi
    if is_exact_or_child_of "$dir" "${mounted_rw[@]+"${mounted_rw[@]}"}" "${mounted_ro[@]+"${mounted_ro[@]}"}"; then
      return 0
    fi
    docker_args+=(-v "${dir}:${dir}:ro")
    mounted_ro+=("$dir")
  }

  mount_rw_dir() {
    local dir="$1"
    if [[ -z "$dir" || "$dir" == "/" ]]; then
      return 0
    fi
    local rw ro under_rw=0
    for rw in "${mounted_rw[@]+"${mounted_rw[@]}"}"; do
      if [[ "$dir" == "$rw" ]]; then
        return 0
      fi
      if [[ "$dir" == "$rw"/* ]]; then
        under_rw=1
      fi
    done
    if [[ "$under_rw" -eq 1 ]]; then
      local under_ro=0
      for ro in "${mounted_ro[@]+"${mounted_ro[@]}"}"; do
        if [[ "$dir" == "$ro" || "$dir" == "$ro"/* ]]; then
          under_ro=1
          break
        fi
      done
      if [[ "$under_ro" -eq 0 ]]; then
        return 0
      fi
    fi
    docker_args+=(-v "${dir}:${dir}")
    mounted_rw+=("$dir")
  }

  docker_args=(
    run --rm
    --entrypoint livingproof
    --user "$(id -u):$(id -g)"
    -e HOME=/tmp
    -e "LIVINGPROOF_VERIFIER_EVALUATOR=${LIVINGPROOF_VERIFIER_EVALUATOR}"
    -e "LIVINGPROOF_VERIFIER_SCENARIO=${LIVINGPROOF_VERIFIER_SCENARIO}"
    -e "LIVINGPROOF_VERIFIER_ROBOT=${LIVINGPROOF_VERIFIER_ROBOT}"
    -e "LIVINGPROOF_VERIFIER_SIM=${LIVINGPROOF_VERIFIER_SIM}"
    -e "LIVINGPROOF_VERIFIER_MEDIA=${LIVINGPROOF_VERIFIER_MEDIA}"
    -e "LIVINGPROOF_VERIFIER_COMMIT=${LIVINGPROOF_VERIFIER_COMMIT}"
    -e "LIVINGPROOF_VERIFIER_CI_RUN_URL=${LIVINGPROOF_VERIFIER_CI_RUN_URL}"
    -e "LIVINGPROOF_VERIFIER_RESULT_FILE=${LIVINGPROOF_VERIFIER_RESULT_FILE}"
  )
  if [[ -n "$image_ref" ]]; then
    docker_args+=(-e "LIVINGPROOF_IMAGE_REF=${image_ref}")
  fi

  mount_ro_dir "$ws_abs"
  mount_ro_dir "$pwd_abs"
  mount_ro_dir "$config_dir"
  for ev_dir in "${evaluator_dirs[@]+"${evaluator_dirs[@]}"}"; do
    mount_ro_dir "$ev_dir"
  done
  mount_rw_dir "$tmp_abs"
  mount_rw_dir "$output_abs"

  docker_args+=(-w "$pwd_abs" "$resolved_image")
  docker "${docker_args[@]}" verifier run --config "$config_arg" --output "$output_arg"
else
  livingproof verifier run --config "$INPUT_CONFIG" --output "$INPUT_OUTPUT"
fi

if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
  cat "$result_file" >> "$GITHUB_OUTPUT"
fi
