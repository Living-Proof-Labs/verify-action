# SPDX-License-Identifier: Apache-2.0
"""Guards for the thin verify action. Each test fails when its guard is removed."""

import importlib.metadata
import json
import os
import re
import subprocess
from pathlib import Path

from livingproof_evaluator_mock import DESCRIPTORS_ROOT

ROOT = Path(__file__).resolve().parents[1]
RUN_SH = ROOT / "run.sh"
ACTION = ROOT / "action.yml"
README = ROOT / "README.md"
VERIFY_WORKFLOW = ROOT / ".github" / "workflows" / "verify.yml"
PYPROJECT = ROOT / "pyproject.toml"

REPORTING = (
    re.compile(r"pull-requests:\s*write"),
    re.compile(r"checks:\s*write"),
    re.compile(r"pages:\s*write"),
    re.compile(r"issues:\s*write"),
    re.compile(r"GITHUB_STEP_SUMMARY"),
    re.compile(r"createComment"),
    re.compile(r"createReviewComment"),
    re.compile(r"actions/github-script"),
    re.compile(r"peter-evans/create-or-update-comment"),
    re.compile(r"marocchino/sticky-pull-request-comment"),
    re.compile(r"peaceiris/actions-gh-pages"),
    re.compile(r"upload-pages-artifact"),
    re.compile(r"dorny/test-reporter"),
    re.compile(r"github\.rest\.issues"),
    re.compile(r"github\.rest\.pulls"),
    re.compile(r"github\.rest\.checks"),
)


def _descriptors() -> Path:
    return Path(str(DESCRIPTORS_ROOT))


def _config(tmp_path: Path, descriptor: Path) -> Path:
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
    return config


def _base_env(tmp_path: Path) -> dict[str, str]:
    env = os.environ.copy()
    for name in (
        "GITHUB_OUTPUT",
        "LIVINGPROOF_VERIFIER_RESULT_FILE",
        "LIVINGPROOF_VERIFIER_EVALUATOR",
        "LIVINGPROOF_VERIFIER_SCENARIO",
        "LIVINGPROOF_VERIFIER_ROBOT",
        "LIVINGPROOF_VERIFIER_CONFIG",
        "LIVINGPROOF_VERIFIER_OUTPUT",
    ):
        env.pop(name, None)
    env["RUNNER_TEMP"] = str(tmp_path)
    return env


def _run_action(tmp_path: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(RUN_SH)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
        cwd=tmp_path,
    )


def _saved_run(output: Path) -> dict:
    runs = sorted(output.glob("runs/*/run.json"))
    assert len(runs) == 1
    assert (output / "index.json").is_file()
    return json.loads(runs[0].read_text(encoding="utf-8"))


def test_action_calls_livingproof_verifier_run(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    capture = tmp_path / "args"
    (bin_dir / "livingproof").write_text(
        '#!/bin/sh\nprintf \'%s\\n\' "$@" > "$CAPTURE_ARGS"\n',
        encoding="utf-8",
    )
    (bin_dir / "livingproof").chmod(0o755)
    config = tmp_path / "config.json"
    output = tmp_path / "out"
    config.write_text("{}", encoding="utf-8")
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["CAPTURE_ARGS"] = str(capture)
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert capture.read_text(encoding="utf-8").splitlines()[:2] == ["verifier", "run"]


def test_action_forwards_config_and_output(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    capture = tmp_path / "args"
    (bin_dir / "livingproof").write_text(
        '#!/bin/sh\nprintf \'%s\\n\' "$@" > "$CAPTURE_ARGS"\n',
        encoding="utf-8",
    )
    (bin_dir / "livingproof").chmod(0o755)
    config = tmp_path / "verifier.json"
    output = tmp_path / "results"
    config.write_text("{}", encoding="utf-8")
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["CAPTURE_ARGS"] = str(capture)
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert capture.read_text(encoding="utf-8").splitlines() == [
        "verifier",
        "run",
        "--config",
        str(config),
        "--output",
        str(output),
    ]


def test_action_forwards_evaluators(tmp_path):
    descriptors = _descriptors()
    config = _config(tmp_path, descriptors / "mock-evaluator-pass.json")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_EVALUATORS"] = str(descriptors / "mock-evaluator-fail.json")
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    document = _saved_run(output)
    assert document["evaluators"][0]["id"] == "mock-evaluator-fail"
    assert document["verdict"] == "FAIL"


def test_action_forwards_scenario(tmp_path):
    descriptors = _descriptors()
    config = _config(tmp_path, descriptors / "mock-evaluator-pass.json")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_SCENARIO"] = "left"
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert "--scenario is not wired yet; 'left'" in completed.stderr


def test_action_forwards_robot(tmp_path):
    descriptors = _descriptors()
    config = _config(tmp_path, descriptors / "mock-evaluator-pass.json")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_ROBOT"] = "demo"
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert "--robot is not wired yet; 'demo'" in completed.stderr


def test_empty_evaluator_does_not_override(tmp_path):
    descriptors = _descriptors()
    config = _config(tmp_path, descriptors / "mock-evaluator-pass.json")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["LIVINGPROOF_VERIFIER_EVALUATOR"] = str(descriptors / "mock-evaluator-fail.json")
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_EVALUATORS"] = ""
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    document = _saved_run(output)
    assert document["evaluators"][0]["id"] == "mock-evaluator-pass"
    assert document["verdict"] == "PASS"


def test_action_saves_the_results_folder(tmp_path):
    descriptors = _descriptors()
    config = _config(tmp_path, descriptors / "mock-evaluator-pass.json")
    output = tmp_path / "saved"
    env = _base_env(tmp_path)
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    document = _saved_run(output)
    assert document["verdict"] == "PASS"
    assert output.is_dir()


def test_action_returns_run_reference_and_verdict(tmp_path):
    descriptors = _descriptors()
    config = _config(tmp_path, descriptors / "mock-evaluator-advisory.json")
    output = tmp_path / "results"
    github_output = tmp_path / "github-output.txt"
    env = _base_env(tmp_path)
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["GITHUB_OUTPUT"] = str(github_output)
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    values = dict(
        line.split("=", 1) for line in github_output.read_text(encoding="utf-8").splitlines()
    )
    document = _saved_run(output)
    assert values["verdict"] == document["verdict"] == "INCONCLUSIVE"
    assert values["run_id"] == document["id"]
    saved = output / "runs" / document["id"] / "run.json"
    assert Path(values["run_json"]).read_text(encoding="utf-8") == saved.read_text(encoding="utf-8")


def test_action_does_not_report():
    surfaces = [ACTION, RUN_SH, VERIFY_WORKFLOW, ROOT / ".github" / "workflows" / "manual.yml"]
    hits = []
    for path in surfaces:
        text = path.read_text(encoding="utf-8")
        for pattern in REPORTING:
            if pattern.search(text):
                hits.append(f"{path.relative_to(ROOT)} matches {pattern.pattern}")
    assert hits == []


def test_action_is_only_the_verifier_command():
    text = ACTION.read_text(encoding="utf-8")
    assert text.count("\n    - name:") == 1
    assert 'bash "${{ github.action_path }}/run.sh"' in text
    invocations = [
        line.strip()
        for line in RUN_SH.read_text(encoding="utf-8").splitlines()
        if "livingproof verifier run" in line and not line.lstrip().startswith("#")
    ]
    assert invocations == [
        'livingproof verifier run --config "$INPUT_CONFIG" --output "$INPUT_OUTPUT"'
    ]


def test_evaluator_pin_is_4_2_0():
    assert "livingproof-evaluator==4.2.0" in PYPROJECT.read_text(encoding="utf-8")
    assert importlib.metadata.version("livingproof-evaluator") == "4.2.0"
    names = sorted(path.name for path in _descriptors().iterdir())
    assert names == [
        "mock-evaluator-advisory.json",
        "mock-evaluator-fail.json",
        "mock-evaluator-pass.json",
    ]


def test_readme_uses_the_livingproof_image():
    text = README.read_text(encoding="utf-8")
    assert "ghcr.io/living-proof-labs/livingproof:4.0.3" in text
    assert "still ships verifier 10" in text
    assert "needs verifier 11 or later" in text
    assert "https://github.com/Living-Proof-Labs/livingproof/issues/261" in text
    assert "livingproof verifier run" in text
    assert "config:" in text
    assert "output:" in text
    assert "space-separated" in text
    assert "FAIL exits 0" in text
    assert "Gate on the `verdict` output" in text


def test_readme_verify_action_refs_are_full_versions():
    refs = re.findall(r"Living-Proof-Labs/verify-action@(\S+)", README.read_text(encoding="utf-8"))
    assert refs
    for ref in refs:
        assert re.fullmatch(r"v\d+\.\d+\.\d+", ref), ref


def test_exercise_workflow_passes_the_fixture_inputs():
    text = VERIFY_WORKFLOW.read_text(encoding="utf-8")
    assert "uses: ./" in text
    assert "id: exercise" in text
    assert "config: fixtures/config.json" in text
    assert "output: results/fixture" in text
    assert "evaluators:" in text
    assert "scenario:" in text
    assert "robot:" in text
    assert "steps.exercise.outputs.verdict" in text
    assert "steps.exercise.outputs.run_id" in text
    assert "steps.exercise.outputs.run_json" in text
    assert 'test "$VERDICT" = PASS' in text
    fixture = json.loads((ROOT / "fixtures" / "config.json").read_text(encoding="utf-8"))
    assert fixture["format"] == "livingproof-verifier-config/1.0.0"
    assert (ROOT / "fixtures" / "manifest.json").is_file()
