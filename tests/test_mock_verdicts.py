# SPDX-License-Identifier: Apache-2.0
"""Lasting checks for livingproof verifier run against the mock evaluators."""

import json
import subprocess
from pathlib import Path

from livingproof_evaluator_mock import DESCRIPTORS_ROOT


def _descriptors() -> Path:
    return Path(str(DESCRIPTORS_ROOT))


def _run(tmp_path: Path, descriptor: Path) -> dict:
    (tmp_path / "manifest.json").write_text("{}\n", encoding="utf-8")
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps(
            {
                "format": "livingproof-verifier-config/1.0.0",
                "trial": {"name": "mock", "evidence_manifest": "manifest.json"},
                "evaluators": [{"descriptor": str(descriptor)}],
            }
        ),
        encoding="utf-8",
    )
    output = tmp_path / "results"
    completed = subprocess.run(
        [
            "livingproof",
            "verifier",
            "run",
            "--config",
            str(config),
            "--output",
            str(output),
            "--evaluator",
            str(descriptor),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    runs = sorted(output.glob("runs/*/run.json"))
    assert len(runs) == 1
    return json.loads(runs[0].read_text(encoding="utf-8"))


def test_pass_mock_records_pass(tmp_path):
    document = _run(tmp_path, _descriptors() / "mock-evaluator-pass.json")
    assert document["evaluators"][0]["id"] == "mock-evaluator-pass"
    assert document["verdict"] == "PASS"


def test_fail_mock_records_fail(tmp_path):
    document = _run(tmp_path, _descriptors() / "mock-evaluator-fail.json")
    assert document["evaluators"][0]["id"] == "mock-evaluator-fail"
    assert document["verdict"] == "FAIL"


def test_advisory_mock_records_inconclusive(tmp_path):
    document = _run(tmp_path, _descriptors() / "mock-evaluator-advisory.json")
    assert document["evaluators"][0]["id"] == "mock-evaluator-advisory"
    assert document["verdict"] == "INCONCLUSIVE"
