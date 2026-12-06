# verify-action

## Scope

Run verification and save the result. Return the run reference and any recorded verdict immediately. No report generation or publication.

## Technology

Reusable GitHub Actions workflow (YAML) and the Living Proof image.

## Relationships

Calls [Living Proof](https://github.com/Living-Proof-Labs/livingproof) to run [Verifier](https://github.com/Living-Proof-Labs/livingproof-verifier) and save via [GitHub Actions storage](https://github.com/Living-Proof-Labs/livingproof-results-github-actions). [Report Action](https://github.com/Living-Proof-Labs/report-action) runs independently.
