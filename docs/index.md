# Verify Action

Runs verification in GitHub Actions.

## Scope

Run verification and save the result. Return the run reference and any recorded
verdict immediately. No report generation or publication.

## Current limits

- The job must run in the Living Proof image. `ghcr.io/living-proof-labs/livingproof:4.0.3`
  still ships verifier 10; the `runs/<id>/` results layout needs verifier 11 or later
  until that image is rebuilt.
- A recorded FAIL exits 0, because the run completed and its results were saved. Gate
  on the `verdict` output.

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
