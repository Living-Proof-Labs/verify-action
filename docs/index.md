# Verify Action

Runs verification in GitHub Actions.

## Scope

Run verification and save the result. Return the run reference and any recorded
verdict immediately. No report generation or publication.

## Current limits

- When `image` is empty, `livingproof` must be on `PATH` (for example by running the
  job in the Living Proof image). `ghcr.io/living-proof-labs/livingproof:4.0.3` still
  ships verifier 10; the `runs/<id>/` results layout needs verifier 11 or later until
  that image is rebuilt.
- A recorded FAIL exits 0, because the run completed and its results were saved. Gate
  on the `verdict` output.
- When `livingproof verifier run` exits non-zero after writing its result, the action
  still sets `run_id`, `verdict`, and `run_json`, and the step still fails with the
  verifier's exit code. A later step can save that run with
  `if: ${{ !cancelled() && steps.verify.outputs.run_id != '' }}`. Writing `run_id`,
  `verdict`, and `run_json` to `GITHUB_OUTPUT` is handled directly by
  `livingproof-verifier` 20.10.0 or later.

## Container image

`image` is an optional Living Proof container image to run `livingproof` inside (for
example, `ghcr.io/living-proof-labs/livingproof`). Empty runs `livingproof` from
`PATH`. `image-version` is an optional tag for `image` when `image` is set without a
tag or digest (for example, `17.0.15`). When `image` is set, the action mounts the
workspace, `output` folder, and `GITHUB_OUTPUT` (passing `GITHUB_OUTPUT` through so
`livingproof-verifier` 20.10.0 or later writes step outputs directly), resolves the
image digest into `LIVINGPROOF_IMAGE_REF` when available so `run.json` records
`provenance.image`, and runs `livingproof verifier run` inside that container.

`verifier-version` and `packages` install exact package versions with `livingproof install`
before running verification when set; they default to `""` to keep the image's versions,
so callers normally leave them unset. `verifier-version` installs
`livingproof-verifier=<version>`, and `packages` takes space-separated `NAME=VERSION`
specs (for example `livingproof-sim-mujoco=5.1.0 livingproof-unitree-g1=3.0.0`).

`artifacts` and `checksums` install verified local `.whl` files offline with
`livingproof install --artifact … --checksums …` before running verification when set;
they default to `""` to keep the image's versions. `artifacts` takes space-separated
local wheel paths (for example `dist/livingproof_verifier-20.2.5-py3-none-any.whl`),
and `checksums` takes the matching `SHA256SUMS` path. When `image` is set, those wheel
and checksums paths are mounted read-only; validation and mixing rules remain in
`livingproof install`.

When any install input runs, the action captures `livingproof install --json` output
into a temporary file and passes its path through `LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES`,
so a verifier release that supports it (`livingproof-verifier` 20.9.0 or later with
`livingproof` 17.2.0 or later) records each installed package's name, version, exact
wheel filename, and verified SHA-256 digest in `run.json` `provenance.installed_packages`.
When no install step runs, `LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES` is cleared.

## Simulator

The optional `sim` input names a simulator. The action passes it to the verifier as
`--sim` through `LIVINGPROOF_VERIFIER_SIM`, and the saved run records it in
`provenance.simulator`. An empty `sim` means no simulator. The `sim` input needs
verify-action `v1.2.0` or later and livingproof-verifier 11.3.0 or later. See the
`sim` row on [Inputs and outputs](../inputs.md).

## Scenario

The optional `scenario` input is a scenario reference such as `walk-hallway@0.1.0`.
The action passes it unchanged through `LIVINGPROOF_VERIFIER_SCENARIO`, and the
verifier resolves it and records it in the evidence. An empty `scenario` means no
override, so the config's `trial.scenario` applies. On a verifier release that resolves
scenarios, a reference it cannot resolve fails the step with exit 1 and saves no run.

## Media

The optional `media` input (default `"true"`) is passed to the verifier through
`LIVINGPROOF_VERIFIER_MEDIA`. On, the verifier asks the simulator for trial media, such
as a screencast, and records it in the saved run. `"false"` turns it off, like the
verifier's `--no-media`. A verifier without that option ignores it.

## Provenance

The optional `commit` and `ci-run-url` inputs are passed to the verifier through
`LIVINGPROOF_VERIFIER_COMMIT` and `LIVINGPROOF_VERIFIER_CI_RUN_URL`, and recorded as
`provenance.commit` and `provenance.ci_run_url` in the saved run. They default to the
workflow's commit and this run's URL. Another value overrides them; `""` leaves the
config's `provenance` block in charge. A verifier without those options ignores them.

Because they are on by default, `commit` and `ci-run-url` override a `provenance` block in the verifier config (the verifier ranks them above it); set an input to `""` to let the config value through.

On `pull_request` events `github.sha` is the test merge commit (`refs/pull/<n>/merge`), not the pull request head; to record the head, pass `commit: ${{ github.event.pull_request.head.sha }}`.

## First useful action

Copy the workflow example on [Inputs and outputs](../inputs.md), point `config` at
your verifier config, and gate on the `verdict` output. What the action returns is on
[Contracts](../contracts.md).

- [Documentation home](https://docs.livingprooflabs.com/)
- [Repository overview](../README.md)
- [Contribute](contribute.md)
- [Help](../help.md)
