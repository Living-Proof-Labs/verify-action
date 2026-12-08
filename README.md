# verify-action

## Scope

Run verification and save the result. Return the run reference and any recorded verdict immediately. No report generation or publication.

## Technology

Reusable GitHub Actions workflow (YAML) and the Living Proof image.

## Usage

Run the job in the Living Proof image. The action calls `livingproof verifier run --config … --output …` and saves the results folder. It returns `run_id`, `verdict`, and `run_json`. It does not post pull request comments, check-run summaries, or publications.

```yaml
jobs:
  verify:
    runs-on: ubuntu-24.04
    container: ghcr.io/living-proof-labs/livingproof:4.0.3
    steps:
      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0
      - uses: Living-Proof-Labs/verify-action@v1
        with:
          config: verifier.json
          output: results
          evaluators: ""
          scenario: ""
          robot: ""
```

`config` and `output` are the CLI flags. `evaluators`, `scenario`, and `robot` are optional pass-throughs. An empty `evaluators` value does not override the config.

## Relationships

Calls [Living Proof](https://github.com/Living-Proof-Labs/livingproof) to run [Verifier](https://github.com/Living-Proof-Labs/livingproof-verifier) and save via [GitHub Actions storage](https://github.com/Living-Proof-Labs/livingproof-results-github-actions). [Report Action](https://github.com/Living-Proof-Labs/report-action) runs independently.
