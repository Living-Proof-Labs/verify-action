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
export LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES=""

tmp="${RUNNER_TEMP:-${TMPDIR:-/tmp}}"
tmp_abs="$(cd -- "$tmp" && pwd -P)"
installed_packages_file="${tmp_abs}/livingproof-installed-packages.json"
rm -f "$installed_packages_file"

install_specs=()
verifier_version="${INPUT_VERIFIER_VERSION:-}"
verifier_version="${verifier_version#"${verifier_version%%[![:space:]]*}"}"
verifier_version="${verifier_version%"${verifier_version##*[![:space:]]}"}"
if [[ -n "$verifier_version" ]]; then
  install_specs+=("livingproof-verifier=${verifier_version}")
fi
if [[ -n "${INPUT_PACKAGES:-}" ]]; then
  IFS=$' \t\n' read -r -d '' -a extra_packages <<<"$INPUT_PACKAGES" || true
  for pkg_spec in "${extra_packages[@]+"${extra_packages[@]}"}"; do
    if [[ -n "$pkg_spec" ]]; then
      install_specs+=("$pkg_spec")
    fi
  done
fi

artifact_paths=()
if [[ -n "${INPUT_ARTIFACTS:-}" ]]; then
  IFS=$' \t\n' read -r -d '' -a raw_artifacts <<<"$INPUT_ARTIFACTS" || true
  for artifact_path in "${raw_artifacts[@]+"${raw_artifacts[@]}"}"; do
    if [[ -n "$artifact_path" ]]; then
      artifact_paths+=("$artifact_path")
    fi
  done
fi

checksums_arg="${INPUT_CHECKSUMS:-}"
checksums_arg="${checksums_arg#"${checksums_arg%%[![:space:]]*}"}"
checksums_arg="${checksums_arg%"${checksums_arg##*[![:space:]]}"}"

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

  github_output_arg="${GITHUB_OUTPUT:-}"
  github_output_arg="${github_output_arg#"${github_output_arg%%[![:space:]]*}"}"
  github_output_arg="${github_output_arg%"${github_output_arg##*[![:space:]]}"}"
  github_output_dir=""
  if [[ -n "$github_output_arg" ]]; then
    if [[ -e "$github_output_arg" ]]; then
      github_output_arg="$(readlink -f -- "$github_output_arg")"
      github_output_dir="$(dirname -- "$github_output_arg")"
    else
      github_output_parent="$(dirname -- "$github_output_arg")"
      mkdir -p -- "$github_output_parent"
      github_output_dir="$(cd -- "$github_output_parent" && pwd -P)"
      github_output_arg="${github_output_dir}/$(basename -- "$github_output_arg")"
    fi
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

  artifact_dirs=()
  resolved_artifacts=()
  for artifact_path in "${artifact_paths[@]+"${artifact_paths[@]}"}"; do
    if [[ -e "$artifact_path" ]]; then
      artifact_abs="$(readlink -f -- "$artifact_path")"
      if [[ -d "$artifact_abs" ]]; then
        artifact_dirs+=("$artifact_abs")
      else
        artifact_dirs+=("$(dirname -- "$artifact_abs")")
      fi
      resolved_artifacts+=("$artifact_abs")
    else
      resolved_artifacts+=("$artifact_path")
    fi
  done

  resolved_checksums="$checksums_arg"
  checksums_dir=""
  if [[ -n "$resolved_checksums" && -e "$resolved_checksums" ]]; then
    resolved_checksums="$(readlink -f -- "$resolved_checksums")"
    if [[ -d "$resolved_checksums" ]]; then
      checksums_dir="$resolved_checksums"
    else
      checksums_dir="$(dirname -- "$resolved_checksums")"
    fi
  fi

  install_args=("${install_specs[@]+"${install_specs[@]}"}")
  for artifact_arg in "${resolved_artifacts[@]+"${resolved_artifacts[@]}"}"; do
    install_args+=(--artifact "$artifact_arg")
  done
  if [[ -n "$resolved_checksums" ]]; then
    install_args+=(--checksums "$resolved_checksums")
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

  host_uid="$(id -u)"
  host_gid="$(id -g)"
  if [[ ${#install_args[@]} -gt 0 ]]; then
    export LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES="$installed_packages_file"
    docker_args=(
      run --rm
      --entrypoint bash
      -e HOME=/tmp
    )
  else
    docker_args=(
      run --rm
      --entrypoint livingproof
      --user "${host_uid}:${host_gid}"
      -e HOME=/tmp
    )
  fi
  docker_args+=(
    -e "LIVINGPROOF_VERIFIER_EVALUATOR=${LIVINGPROOF_VERIFIER_EVALUATOR}"
    -e "LIVINGPROOF_VERIFIER_SCENARIO=${LIVINGPROOF_VERIFIER_SCENARIO}"
    -e "LIVINGPROOF_VERIFIER_ROBOT=${LIVINGPROOF_VERIFIER_ROBOT}"
    -e "LIVINGPROOF_VERIFIER_SIM=${LIVINGPROOF_VERIFIER_SIM}"
    -e "LIVINGPROOF_VERIFIER_MEDIA=${LIVINGPROOF_VERIFIER_MEDIA}"
    -e "LIVINGPROOF_VERIFIER_COMMIT=${LIVINGPROOF_VERIFIER_COMMIT}"
    -e "LIVINGPROOF_VERIFIER_CI_RUN_URL=${LIVINGPROOF_VERIFIER_CI_RUN_URL}"
    -e "LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES=${LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES}"
  )
  if [[ -n "$github_output_arg" ]]; then
    docker_args+=(-e "GITHUB_OUTPUT=${github_output_arg}")
  fi
  if [[ -n "$image_ref" ]]; then
    docker_args+=(-e "LIVINGPROOF_IMAGE_REF=${image_ref}")
  fi

  mount_ro_dir "$ws_abs"
  mount_ro_dir "$pwd_abs"
  mount_ro_dir "$config_dir"
  for ev_dir in "${evaluator_dirs[@]+"${evaluator_dirs[@]}"}"; do
    mount_ro_dir "$ev_dir"
  done
  for art_dir in "${artifact_dirs[@]+"${artifact_dirs[@]}"}"; do
    mount_ro_dir "$art_dir"
  done
  mount_ro_dir "$checksums_dir"
  mount_rw_dir "$tmp_abs"
  mount_rw_dir "$output_abs"
  if [[ -n "$github_output_arg" ]]; then
    best_rw_len=0
    for rw in "${mounted_rw[@]+"${mounted_rw[@]}"}"; do
      if [[ "$github_output_dir" == "$rw" || "$github_output_dir" == "$rw"/* ]]; then
        if [[ "${#rw}" -gt "$best_rw_len" ]]; then
          best_rw_len="${#rw}"
        fi
      fi
    done
    best_ro_len=0
    for ro in "${mounted_ro[@]+"${mounted_ro[@]}"}"; do
      if [[ "$github_output_dir" == "$ro" || "$github_output_dir" == "$ro"/* ]]; then
        if [[ "${#ro}" -gt "$best_ro_len" ]]; then
          best_ro_len="${#ro}"
        fi
      fi
    done
    if [[ "$best_rw_len" -le "$best_ro_len" ]]; then
      if [[ -e "$github_output_arg" ]]; then
        if [[ ! -d "$github_output_arg" ]]; then
          docker_args+=(-v "${github_output_arg}:${github_output_arg}")
        else
          mount_ro_dir "$github_output_arg"
        fi
      else
        ro_exact=0
        for ro in "${mounted_ro[@]+"${mounted_ro[@]}"}"; do
          if [[ "$github_output_dir" == "$ro" ]]; then
            ro_exact=1
            break
          fi
        done
        if [[ "$ro_exact" -eq 1 || "$github_output_dir" == "/" || "$github_output_dir" == "/tmp" ]]; then
          : > "$github_output_arg"
          docker_args+=(-v "${github_output_arg}:${github_output_arg}")
        else
          mount_rw_dir "$github_output_dir"
        fi
      fi
    fi
  fi

  docker_args+=(-w "$pwd_abs" "$resolved_image")
  if [[ ${#install_args[@]} -gt 0 ]]; then
    docker "${docker_args[@]}" -c '
      set -euo pipefail
      install_count="$1"
      host_uid="$2"
      host_gid="$3"
      config_arg="$4"
      output_arg="$5"
      installed_packages_file="$6"
      shift 6
      rc=0
      livingproof install --json "${@:1:install_count}" > "$installed_packages_file" || rc=$?
      if [[ "$rc" -ne 0 ]]; then
        rm -f "$installed_packages_file"
        exit "$rc"
      fi
      livingproof verifier run --config "$config_arg" --output "$output_arg" || rc=$?
      if [[ -e "$output_arg" ]]; then
        chown -R "${host_uid}:${host_gid}" "$output_arg"
      fi
      if [[ -e "$installed_packages_file" ]]; then
        chown "${host_uid}:${host_gid}" "$installed_packages_file"
      fi
      if [[ -n "${GITHUB_OUTPUT:-}" && -e "${GITHUB_OUTPUT}" && ! -d "${GITHUB_OUTPUT}" ]]; then
        chown "${host_uid}:${host_gid}" "${GITHUB_OUTPUT}"
      fi
      exit "$rc"
    ' _ "${#install_args[@]}" "$host_uid" "$host_gid" "$config_arg" "$output_arg" "$installed_packages_file" "${install_args[@]}"
  else
    docker "${docker_args[@]}" verifier run --config "$config_arg" --output "$output_arg"
  fi
else
  install_args=("${install_specs[@]+"${install_specs[@]}"}")
  for artifact_path in "${artifact_paths[@]+"${artifact_paths[@]}"}"; do
    install_args+=(--artifact "$artifact_path")
  done
  if [[ -n "$checksums_arg" ]]; then
    install_args+=(--checksums "$checksums_arg")
  fi
  if [[ ${#install_args[@]} -gt 0 ]]; then
    rc=0
    livingproof install --json "${install_args[@]}" > "$installed_packages_file" || rc=$?
    if [[ "$rc" -ne 0 ]]; then
      rm -f "$installed_packages_file"
      exit "$rc"
    fi
    export LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES="$installed_packages_file"
  fi
  livingproof verifier run --config "$INPUT_CONFIG" --output "$INPUT_OUTPUT"
fi
