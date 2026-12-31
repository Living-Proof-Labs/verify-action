# verify-action

**[Start here: documentation](https://docs.livingprooflabs.com/verify-action/)**

## Scope

Run verification and save the result. Return the run reference and any recorded verdict immediately. No report generation or publication.

## Technology

Reusable GitHub Actions workflow (YAML) and the Living Proof image.

## Usage

Set `image` (and optionally `image-version`) to run inside a Living Proof container image, or leave `image` empty when `livingproof` is already on `PATH` (for example by running the job in the Living Proof image). The action calls `livingproof verifier run --config … --output …` and saves the results folder. It returns `run_id`, `verdict`, and `run_json`. It does not post pull request comments, check-run summaries, or publications.

The `runs/<id>/` results layout needs `livingproof-verifier` 11 or later, and `livingproof-verifier-config/2.0.0` needs `livingproof-verifier` 18.0.0 or later (`ghcr.io/living-proof-labs/livingproof:17.9.0` ships `livingproof-verifier` 20.18.3).

A recorded FAIL exits 0, because the run completed and its results were saved. Gate on the `verdict` output.

When `livingproof verifier run` exits non-zero after recording its run, `livingproof-verifier` 20.10.0 or later writes `run_id`, `verdict`, and `run_json` directly to `GITHUB_OUTPUT` and the step still fails with the verifier's exit code. A later step can save that run with `if: ${{ !cancelled() && steps.verify.outputs.run_id != '' }}`.

```yaml
jobs:
  verify:
    runs-on: ubuntu-24.04
    container: ghcr.io/living-proof-labs/livingproof:17.9.0
    steps:
      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0
      - id: verify
        uses: Living-Proof-Labs/verify-action@v2.0.28
        with:
          config: verifier.json
          output: results
          evaluators: ""
          scenario: ""
          robot: ""
          sim: ""
          media: "true"
      - name: Gate on the recorded verdict
        env:
          VERDICT: ${{ steps.verify.outputs.verdict }}
        run: test "$VERDICT" = PASS
```

`config` and `output` are the CLI flags. The action does not read the config: it is the verifier's `livingproof-verifier-config` document. The verifier from 18.0.0 reads format `2.0.0` (no `trial.evidence_manifest`; the verifier generates the evidence manifest) and refuses `1.0.0`, so the image the job runs in and the config move together. This repository's fixture and tests use `2.0.0`. `evaluators`, `scenario`, `robot`, `sim`, and `media` are optional pass-throughs. `image` is an optional Living Proof container image to run `livingproof` inside (for example, `ghcr.io/living-proof-labs/livingproof`). Empty runs `livingproof` from `PATH`. `image-version` is an optional tag for `image` when `image` is set without a tag or digest (for example, `17.0.15`). When `image` is set, the action mounts the workspace and `output` folder, passes `LIVINGPROOF_IMAGE_REF` when a digest is present or resolved from the pulled image so `run.json` records `provenance.image`, forwards `GITHUB_OUTPUT` (mounting the file or its directory writable so `livingproof-verifier` 20.10.0 or later writes step outputs directly), and runs `livingproof verifier run` inside that container. `verifier-version` and `packages` install exact package versions with `livingproof install` before running verification when set; they default to `""` to keep the image's versions, so callers normally leave them unset. `verifier-version` installs `livingproof-verifier=<version>`, and `packages` takes space-separated `NAME=VERSION` specs (for example `livingproof-sim-mujoco=5.1.0 livingproof-unitree-g1=3.0.0`). `artifacts` and `checksums` install verified local `.whl` files offline with `livingproof install --artifact … --checksums …` before running verification when set; they default to `""` to keep the image's versions. `artifacts` takes space-separated local wheel paths (for example `dist/livingproof_verifier-20.2.5-py3-none-any.whl`), and `checksums` takes the matching `SHA256SUMS` path. When `image` is set, those wheel and checksums paths are mounted read-only; how options combine (such as requiring `checksums` with `artifacts` and whether local artifacts may be mixed with package specs) follows what `livingproof install` accepts. When any install input runs, the action captures `livingproof install --json` output into a temporary file and passes its path through `LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES`, so a verifier release that supports it (`livingproof-verifier` 20.9.0 or later with `livingproof` 17.2.0 or later) records each installed package's name, version, wheel filename, and verified SHA-256 digest in `run.json` `provenance.installed_packages`; when no install step runs, `LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES` is cleared. `media` (default `"true"`) is passed as `LIVINGPROOF_VERIFIER_MEDIA`: the verifier's `--media` asks the simulator for trial media such as a screencast and records it in the run, and `"false"` is `--no-media`. A verifier release without that option ignores it. `commit` and `ci-run-url` are passed as `LIVINGPROOF_VERIFIER_COMMIT` and `LIVINGPROOF_VERIFIER_CI_RUN_URL`, the verifier's `--commit` and `--ci-run-url`, and recorded as `provenance.commit` and `provenance.ci_run_url` in `run.json`. They default to the workflow's commit (`github.sha`) and this run's URL (`github.server_url/github.repository/actions/runs/github.run_id`), so a run records both with no `provenance` block in the config. Set either to another value to override it. Because they are on by default, `commit` and `ci-run-url` override a `provenance` block in the verifier config (the verifier ranks them above it); set an input to `""` to let the config value through. On `pull_request` events `github.sha` is the test merge commit (`refs/pull/<n>/merge`), not the pull request head; to record the head, pass `commit: ${{ github.event.pull_request.head.sha }}`. A verifier release without those options ignores them. `evaluators` is space-separated. An empty `evaluators` value does not override the config. `scenario` is a scenario reference such as `walk-hallway@0.1.0`, passed unchanged as `LIVINGPROOF_VERIFIER_SCENARIO`; the verifier resolves it. An empty `scenario` means no override, so the config's `trial.scenario` applies. On a livingproof-verifier release that resolves scenarios, a reference it cannot resolve (an unknown scenario or revision, or a world or profile document the config does not name) fails the step with exit 1 and writes no run. Older verifier releases accept the value and ignore it with a warning. `sim` names a simulator and is passed to the verifier as `--sim` (environment variable `LIVINGPROOF_VERIFIER_SIM`). An empty `sim` means no simulator, and the run records no `provenance.simulator`. The `sim` input needs verify-action `v1.2.0` or later and livingproof-verifier 11.3.0 or later, the first verifier release with `--sim`.

## Relationships

Calls [Living Proof](https://github.com/Living-Proof-Labs/livingproof) to run [Verifier](https://github.com/Living-Proof-Labs/livingproof-verifier) and save via [GitHub Actions storage](https://github.com/Living-Proof-Labs/livingproof-results-github-actions). [Report Action](https://github.com/Living-Proof-Labs/report-action) runs independently.
