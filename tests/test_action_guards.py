# SPDX-License-Identifier: Apache-2.0
"""Guards for the thin verify action. Each test fails when its guard is removed."""

import importlib.metadata
import json
import os
import re
import subprocess
from pathlib import Path

import pytest
from livingproof_evaluator_mock import DESCRIPTORS_ROOT

ROOT = Path(__file__).resolve().parents[1]
RUN_SH = ROOT / "run.sh"
ACTION = ROOT / "action.yml"
README = ROOT / "README.md"
WORKFLOWS = ROOT / ".github" / "workflows"
VERIFY_WORKFLOW = WORKFLOWS / "verify.yml"
RELEASE_WORKFLOW = WORKFLOWS / "release.yml"
MANUAL_WORKFLOW = WORKFLOWS / "manual.yml"
PYPROJECT = ROOT / "pyproject.toml"

# Permission keys whose write grant is reporting. contents: write on the release job
# is the semantic-release workflow and is not in this list.
_REPORTING_WRITE_KEYS = frozenset({"pull-requests", "issues", "checks", "pages", "statuses"})
# The manual deploy's permissions, and the one stale-deploy summary line. Only
# release.yml's deploy-docs job may carry them.
_DEPLOY_DOCS_PERMISSIONS = {
    "contents": "read",
    "pages": "write",
    "id-token": "write",
}
_PAGES_WRITE_LINE = "pages: write"
_STALE_DEPLOY_SUMMARY = 'with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:'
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
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps(
            {
                "format": "livingproof-verifier-config/2.0.0",
                "trial": {"name": "mock"},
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
        "GITHUB_WORKSPACE",
        "LIVINGPROOF_IMAGE_REF",
        "LIVINGPROOF_VERIFIER_RESULT_FILE",
        "LIVINGPROOF_VERIFIER_EVALUATOR",
        "LIVINGPROOF_VERIFIER_SCENARIO",
        "LIVINGPROOF_VERIFIER_ROBOT",
        "LIVINGPROOF_VERIFIER_SIM",
        "LIVINGPROOF_VERIFIER_MEDIA",
        "LIVINGPROOF_VERIFIER_COMMIT",
        "LIVINGPROOF_VERIFIER_CI_RUN_URL",
        "LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES",
        "LIVINGPROOF_VERIFIER_CONFIG",
        "LIVINGPROOF_VERIFIER_OUTPUT",
        "INPUT_IMAGE",
        "INPUT_IMAGE_VERSION",
        "INPUT_VERIFIER_VERSION",
        "INPUT_PACKAGES",
        "INPUT_ARTIFACTS",
        "INPUT_CHECKSUMS",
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


def _captured_scenario(
    tmp_path: Path, scenario: str | None, inherited: str | None = None
) -> tuple[str, list[str]]:
    """Run run.sh against a stub CLI; return the LIVINGPROOF_VERIFIER_SCENARIO it saw and its args."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "livingproof").write_text(
        "#!/bin/sh\n"
        'printf \'%s\\n\' "$@" > "$CAPTURE_ARGS"\n'
        'printf \'%s\' "${LIVINGPROOF_VERIFIER_SCENARIO-<unset>}" > "$CAPTURE_SCENARIO"\n',
        encoding="utf-8",
    )
    (bin_dir / "livingproof").chmod(0o755)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["CAPTURE_ARGS"] = str(tmp_path / "args")
    env["CAPTURE_SCENARIO"] = str(tmp_path / "scenario")
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(tmp_path / "out")
    if scenario is not None:
        env["INPUT_SCENARIO"] = scenario
    if inherited is not None:
        env["LIVINGPROOF_VERIFIER_SCENARIO"] = inherited
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    args = (tmp_path / "args").read_text(encoding="utf-8").splitlines()
    return (tmp_path / "scenario").read_text(encoding="utf-8"), args


def test_scenario_input_reaches_the_verifier_unchanged_through_its_environment_variable(tmp_path):
    # The verifier resolves the reference (and exits 1 when it cannot); the action only passes it.
    scenario, args = _captured_scenario(tmp_path, "walk-hallway@0.1.0")
    assert scenario == "walk-hallway@0.1.0"
    assert not any(arg.startswith("--scenario") for arg in args)


@pytest.mark.parametrize("scenario", [None, ""])
def test_unset_or_empty_scenario_passes_empty_and_an_inherited_one_does_not_leak(
    tmp_path, scenario
):
    # Empty is the verifier's "no flag", so the config's trial.scenario (or none) applies.
    captured, _args = _captured_scenario(tmp_path, scenario, inherited="walk-hallway@9.9.9")
    assert captured == ""


def test_action_forwards_robot(tmp_path):
    descriptors = _descriptors()
    config = _config(tmp_path, descriptors / "mock-evaluator-pass.json")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_ROBOT"] = "mock"
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert "not wired yet" not in completed.stderr
    _saved_run(output)


def test_action_forwards_unknown_robot(tmp_path):
    descriptors = _descriptors()
    config = _config(tmp_path, descriptors / "mock-evaluator-pass.json")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_ROBOT"] = "nope-robot"
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 1
    assert "nope-robot" in completed.stderr
    assert not (output / "runs").exists()


def _sim_env(tmp_path: Path, sim: str | None) -> tuple[dict[str, str], Path]:
    config = _config(tmp_path, _descriptors() / "mock-evaluator-pass.json")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    if sim is not None:
        env["INPUT_SIM"] = sim
    return env, output


def test_action_forwards_sim(tmp_path):
    env, output = _sim_env(tmp_path, "mock")
    env["INPUT_ROBOT"] = "mock"
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    document = _saved_run(output)
    assert document["provenance"]["simulator"]["name"] == "mock"


def test_action_forwards_unknown_sim(tmp_path):
    env, output = _sim_env(tmp_path, "nope-sim")
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 1
    assert "nope-sim" in completed.stderr
    assert not (output / "runs").exists()


@pytest.mark.parametrize("sim", [None, ""])
def test_action_without_sim_records_no_simulator(tmp_path, sim):
    env, output = _sim_env(tmp_path, sim)
    env["INPUT_ROBOT"] = "mock"
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert "simulator" not in _saved_run(output)["provenance"]


def _capture_sim_env(tmp_path: Path, sim: str | None) -> subprocess.CompletedProcess[str]:
    """Run run.sh against a stub CLI that records the argument list and the sim variable."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "livingproof").write_text(
        "#!/bin/sh\n"
        'printf \'%s\\n\' "$@" > "$CAPTURE_ARGS"\n'
        'printf \'%s\' "${LIVINGPROOF_VERIFIER_SIM-<unset>}" > "$CAPTURE_SIM"\n',
        encoding="utf-8",
    )
    (bin_dir / "livingproof").chmod(0o755)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["CAPTURE_ARGS"] = str(tmp_path / "args")
    env["CAPTURE_SIM"] = str(tmp_path / "sim")
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(tmp_path / "out")
    if sim is not None:
        env["INPUT_SIM"] = sim
    return _run_action(tmp_path, env)


def test_sim_input_reaches_the_verifier_through_its_environment_variable(tmp_path):
    completed = _capture_sim_env(tmp_path, "mock")
    assert completed.returncode == 0, completed.stderr
    assert (tmp_path / "sim").read_text(encoding="utf-8") == "mock"
    args = (tmp_path / "args").read_text(encoding="utf-8").splitlines()
    assert "--sim" not in args, "the action passes the simulator by environment, not a flag"


@pytest.mark.parametrize("sim", [None, ""])
def test_empty_sim_means_no_simulator(tmp_path, sim):
    completed = _capture_sim_env(tmp_path, sim)
    assert completed.returncode == 0, completed.stderr
    assert (tmp_path / "sim").read_text(encoding="utf-8") == ""
    args = (tmp_path / "args").read_text(encoding="utf-8").splitlines()
    assert not any(arg.startswith("--sim") for arg in args)


def test_a_sim_in_the_environment_is_not_inherited_when_the_input_is_empty(tmp_path):
    env, output = _sim_env(tmp_path, "")
    env["LIVINGPROOF_VERIFIER_SIM"] = "nope-sim"
    env["INPUT_ROBOT"] = "mock"
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert "simulator" not in _saved_run(output)["provenance"]


def _action_input(name: str) -> str:
    """The text of one input block in action.yml, from its key to the next input or section."""
    text = ACTION.read_text(encoding="utf-8")
    inputs = text[text.index("\ninputs:\n") : text.index("\noutputs:\n")]
    match = re.search(rf"(?m)^  {name}:\n((?:    .*\n)+)", inputs)
    assert match, f"action.yml does not declare the {name} input"
    return match.group(1)


def test_sim_input_is_declared_with_its_description_and_default():
    block = _action_input("sim")
    assert "description: Simulator passed through to the CLI" in block
    assert "required: false" in block
    assert re.search(r'(?m)^    default: ""$', block), "sim must default to the empty string"
    assert "INPUT_SIM: ${{ inputs.sim }}" in ACTION.read_text(encoding="utf-8")


def test_run_script_exports_the_sim_environment_variable_next_to_the_robot():
    lines = RUN_SH.read_text(encoding="utf-8").splitlines()
    robot = lines.index('export LIVINGPROOF_VERIFIER_ROBOT="${INPUT_ROBOT:-}"')
    assert lines[robot + 1] == 'export LIVINGPROOF_VERIFIER_SIM="${INPUT_SIM:-}"'


def test_readme_and_docs_describe_the_sim_input():
    readme = README.read_text(encoding="utf-8")
    assert re.search(r'(?m)^\s+sim: ""$', readme), "the README example must show the sim input"
    assert "LIVINGPROOF_VERIFIER_SIM" in readme
    assert "empty `sim` means no simulator" in readme
    index = (ROOT / "docs" / "index.md").read_text(encoding="utf-8")
    assert "`sim`" in index
    assert "LIVINGPROOF_VERIFIER_SIM" in index
    assert "provenance.simulator" in index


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


def _surfaces() -> list[Path]:
    """Every file the reporting guard scans: the action, run.sh and every workflow."""
    return [ACTION, RUN_SH, *sorted(WORKFLOWS.glob("*.yml"))]


def _job(text: str, name: str) -> str:
    """Return one job body, from its key through the line before the next job."""
    lines = text.splitlines(keepends=True)
    header = f"  {name}:"
    start = next((i for i, line in enumerate(lines) if line.startswith(header)), None)
    if start is None:
        raise AssertionError(f"job {name} is missing")
    end = start + 1
    while end < len(lines) and not re.match(r"^  [A-Za-z0-9_-]+:\s*(?:#.*)?$", lines[end]):
        end += 1
    return "".join(lines[start:end])


def _scalar(value: str) -> str:
    """One YAML scalar without its trailing comment or quotes."""
    return re.sub(r"\s+#.*$", "", value.strip()).strip().strip("'\"")


def _permissions_value(lines: list[str], indent: int) -> object | None:
    """The permissions value at one indent: a string, a mapping, or None when absent."""
    pad = " " * indent
    key = re.compile(rf"^{pad}[\"']?permissions[\"']?\s*:\s*(.*)$")
    for number, line in enumerate(lines):
        match = key.match(line.rstrip("\n"))
        if not match:
            continue
        rest = re.sub(r"^#.*$|\s+#.*$", "", match.group(1)).strip()
        if rest.startswith("{"):
            items = rest.strip("{} ").split(",")
            pairs = [item.split(":", 1) for item in items if ":" in item]
            return {_scalar(name): _scalar(item) for name, item in pairs}
        if rest:
            return _scalar(rest)
        found: dict[str, str] = {}
        for follow in lines[number + 1 :]:
            if not follow.strip() or follow.lstrip().startswith("#"):
                continue
            if len(follow) - len(follow.lstrip(" ")) <= indent:
                break
            name, _, item = follow.strip().partition(":")
            found[_scalar(name)] = _scalar(item)
        return found
    return None


def _permissions_entries(text: str) -> list[tuple[str | None, object]]:
    """Top-level permissions (job None), then each job's permissions, parsed per job."""
    entries: list[tuple[str | None, object]] = []
    lines = text.splitlines(keepends=True)
    jobs_at = next((i for i, line in enumerate(lines) if re.match(r"^jobs:\s*(#.*)?$", line)), None)
    top = _permissions_value(lines[:jobs_at], 0)
    if top is not None:
        entries.append((None, top))
    if jobs_at is None:
        return entries
    for name in re.findall(
        r"(?m)^  [\"']?([A-Za-z0-9_-]+)[\"']?:\s*(?:#.*)?$", "".join(lines[jobs_at:])
    ):
        value = _permissions_value(_job("".join(lines[jobs_at:]), name).splitlines(), 4)
        if value is not None:
            entries.append((name, value))
    return entries


def _is_release_deploy_docs(path: Path, name: str | None) -> bool:
    """The jobs that may publish the manual: release.yml and manual-previews.yml deploy-docs."""
    return (
        path in (RELEASE_WORKFLOW, ROOT / ".github" / "workflows" / "manual-previews.yml")
        and name == "deploy-docs"
    )


def _reporting_writes(value: object) -> list[str]:
    """Reporting writes and write-all granted by one permissions value."""
    if value == "write-all":
        return ["write-all"]
    if not isinstance(value, dict):
        return []
    return [
        f"{key}: write"
        for key, item in value.items()
        if key in _REPORTING_WRITE_KEYS and item == "write"
    ]


def _permission_problems(text: str, path: Path) -> list[str]:
    """Reporting writes in the parsed top-level and per-job permissions.

    Only release.yml's deploy-docs job may grant ``pages: write``, and only as the
    exact mapping. Any other reporting write, anywhere, is a problem.
    """
    problems: list[str] = []
    for name, value in _permissions_entries(text):
        if _is_release_deploy_docs(path, name):
            if value != _DEPLOY_DOCS_PERMISSIONS:
                problems.append("deploy-docs permissions are not the manual deploy mapping")
            continue
        problems.extend(f"{name or 'workflow'} {write}" for write in _reporting_writes(value))
    return problems


def _without_deploy_docs_allowance(text: str, path: Path) -> str:
    """Drop release.yml and manual-previews.yml deploy-docs's literal pages/upload/summary lines.

    The same lines in any other file or job, and every other summary line, stay visible
    to the reporting scan. Other permission spellings are read by the parsed check.
    """
    if path not in (
        RELEASE_WORKFLOW,
        ROOT / ".github" / "workflows" / "manual-previews.yml",
    ) or not re.search(r"(?m)^  deploy-docs:\s*$", text):
        return text
    job = _job(text, "deploy-docs")
    kept = [
        line
        for line in job.splitlines(keepends=True)
        if line.strip()
        not in {
            _STALE_DEPLOY_SUMMARY,
            _PAGES_WRITE_LINE,
            "uses: actions/upload-pages-artifact@fc324d3547104276b827a68afc52ff2a11cc49c9 # v5.0.0",
        }
    ]
    return text.replace(job, "".join(kept), 1)


def _reporting_problems(path: Path, text: str) -> list[str]:
    """Everything the reporting guard refuses in one file's text."""
    problems: list[str] = []
    if path.suffix == ".yml":
        problems.extend(f"{path.name} {item}" for item in _permission_problems(text, path))
    scanned = _without_deploy_docs_allowance(text, path)
    for pattern in REPORTING:
        if pattern.search(scanned):
            problems.append(f"{path.name} matches {pattern.pattern}")
    return problems


def test_action_does_not_report():
    hits = []
    for path in _surfaces():
        hits.extend(_reporting_problems(path, path.read_text(encoding="utf-8")))
    assert hits == []


def test_action_is_only_the_verifier_command():
    text = ACTION.read_text(encoding="utf-8")
    assert text.count("\n    - name:") == 1
    assert 'bash "${{ github.action_path }}/run.sh"' in text
    run_text = RUN_SH.read_text(encoding="utf-8")
    invocations = [
        line.strip()
        for line in run_text.splitlines()
        if "verifier run" in line and not line.lstrip().startswith("#")
    ]
    assert invocations == [
        'livingproof verifier run --config "$config_arg" --output "$output_arg" || rc=$?',
        'docker "${docker_args[@]}" verifier run --config "$config_arg" --output "$output_arg" || rc=$?',
        'livingproof verifier run --config "$INPUT_CONFIG" --output "$INPUT_OUTPUT"',
    ]
    assert "--entrypoint livingproof" in run_text
    assert "--entrypoint bash" in run_text
    assert "write_outputs" not in run_text
    assert "LIVINGPROOF_VERIFIER_RESULT_FILE" not in run_text
    assert not re.search(r"(?m)^\s*trap\s", run_text)


def _release(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.match(r"\d+(?:\.\d+)*", text).group(0).split("."))


def test_verifier_floor_is_at_least_the_first_release_with_sim():
    """livingproof-verifier 11.3.0 is the first release with --sim (verifier PR 34)."""
    import tomllib

    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    specs = [d for d in data["project"]["dependencies"] if d.startswith("livingproof-verifier")]
    assert len(specs) == 1, specs
    match = re.fullmatch(r"livingproof-verifier\s*>=\s*(\S+)", specs[0])
    assert match, f"livingproof-verifier must be a floor (>=), not {specs[0]!r}"
    assert _release(match.group(1)) >= (11, 3, 0)
    assert "livingproof-verifier" not in data.get("tool", {}).get("uv", {}).get("sources", {})
    assert _release(importlib.metadata.version("livingproof-verifier")) >= (11, 3, 0)


def test_verifier_floor_is_at_least_the_first_release_with_github_output():
    """livingproof-verifier 20.10.0 is the first release writing GITHUB_OUTPUT (verifier#135)."""
    import tomllib

    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    specs = [d for d in data["project"]["dependencies"] if d.startswith("livingproof-verifier")]
    assert len(specs) == 1, specs
    match = re.fullmatch(r"livingproof-verifier\s*>=\s*(\S+)", specs[0])
    assert match, f"livingproof-verifier must be a floor (>=), not {specs[0]!r}"
    assert _release(match.group(1)) >= (20, 10, 0)
    assert _release(importlib.metadata.version("livingproof-verifier")) >= (20, 10, 0)


def test_evaluator_ships_all_mock_descriptors():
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


def test_readme_sim_example_pins_at_least_the_first_release_with_sim():
    """verify-action v1.2.0 is the first release with the sim input (PR 11)."""
    text = README.read_text(encoding="utf-8")
    assert re.search(r"(?m)^\s+sim: ", text), "the README example must show the sim input"
    refs = re.findall(r"Living-Proof-Labs/verify-action@v(\d+\.\d+\.\d+)", text)
    assert refs
    for ref in refs:
        assert _release(ref) >= (1, 2, 0), f"README pins verify-action v{ref}, before the sim input"


def test_docs_say_sim_needs_the_first_verifier_release_with_sim():
    pattern = re.compile(r"livingproof-verifier\s+(\d+\.\d+\.\d+) or later")
    sources = {
        "README.md": README.read_text(encoding="utf-8"),
        "docs/index.md": (ROOT / "docs" / "index.md").read_text(encoding="utf-8"),
    }
    for name, text in sources.items():
        floors = pattern.findall(" ".join(text.split()))
        assert floors, f"{name} must say which livingproof-verifier release sim needs"
        assert all(_release(floor) >= (11, 3, 0) for floor in floors), (name, floors)


def test_exercise_workflow_passes_the_fixture_inputs():
    text = VERIFY_WORKFLOW.read_text(encoding="utf-8")
    assert "uses: ./" in text
    assert "id: exercise" in text
    assert "config: fixtures/config.json" in text
    assert "output: results/fixture" in text
    assert "evaluators:" in text
    assert "scenario:" in text
    assert "robot: mock" in text
    assert "sim: mock" in text
    assert "steps.exercise.outputs.verdict" in text
    assert "steps.exercise.outputs.run_id" in text
    assert "steps.exercise.outputs.run_json" in text
    assert 'test "$VERDICT" = PASS' in text
    fixture = json.loads((ROOT / "fixtures" / "config.json").read_text(encoding="utf-8"))
    assert fixture["format"] == "livingproof-verifier-config/2.0.0"
    assert "evidence_manifest" not in fixture["trial"]
    container_fixture = json.loads(
        (ROOT / "fixtures" / "container-config.json").read_text(encoding="utf-8")
    )
    assert container_fixture["format"] == "livingproof-verifier-config/2.0.0"
    assert "evidence_manifest" not in container_fixture["trial"]
    image_job = _job(text, "exercise-image")
    assert "runs-on: ubuntu-24.04" in image_job
    assert "setup-uv" not in image_job
    assert "setup-task" not in image_job
    assert "image: ghcr.io/living-proof-labs/livingproof" in image_job
    assert "image-version: 17.2.1" in image_job
    assert "config: fixtures/container-config.json" in image_job
    assert "output: results/container" in image_job
    assert 'provenance["image"]' in image_job
    assert '"installed_packages" not in provenance' in image_job
    assert "id: exercise-install" in image_job
    assert "verifier-version: 20.10.0" in image_job
    assert "packages: livingproof-evaluator=4.4.2" in image_job
    assert 'provenance["verifier_version"] == "20.10.0"' in image_job
    assert 'provenance["installed_packages"]' in image_job
    assert "id: exercise-artifacts" in image_job
    assert "artifacts: ${{ steps.local-wheel.outputs.wheel }}" in image_job
    assert "checksums: ${{ steps.local-wheel.outputs.checksums }}" in image_job
    assert 'doc["provenance"]["installed_packages"]' in image_job
    assert 'doc["evaluators"][0]["id"] == "local-candidate-evaluator"' in image_job
    gate = _job(text, "verification-gate")
    assert "exercise-image" in gate


def test_reporting_scan_covers_release_yml_and_every_workflow():
    surfaces = _surfaces()
    assert RELEASE_WORKFLOW in surfaces, "release.yml is not scanned for reporting"
    assert ACTION in surfaces
    assert RUN_SH in surfaces
    workflows = sorted(WORKFLOWS.glob("*.yml"))
    assert {VERIFY_WORKFLOW, MANUAL_WORKFLOW} <= set(workflows)
    missing = [path.name for path in workflows if path not in surfaces]
    assert missing == [], f"workflows not scanned for reporting: {missing}"


def _release_deploy_docs_job() -> str:
    return _job(RELEASE_WORKFLOW.read_text(encoding="utf-8"), "deploy-docs")


def test_release_deploy_docs_keeps_only_its_pages_grant_and_summary_line():
    job = _release_deploy_docs_job()
    text = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    assert dict(_permissions_entries(text))["deploy-docs"] == _DEPLOY_DOCS_PERMISSIONS
    summary_lines = [line.strip() for line in job.splitlines() if "GITHUB_STEP_SUMMARY" in line]
    assert summary_lines == [_STALE_DEPLOY_SUMMARY]
    assert _reporting_problems(RELEASE_WORKFLOW, text) == []
    other_jobs = text.replace(job, "", 1)
    assert "GITHUB_STEP_SUMMARY" not in other_jobs
    assert not re.search(r"pages:\s*['\"]?write", other_jobs)


def _synthetic_release(*extra_jobs: str, deploy_docs: str | None = None) -> str:
    """A small release.yml-shaped workflow. The real file is never edited."""
    deploy = deploy_docs or (
        "  deploy-docs:\n"
        "    runs-on: ubuntu-24.04\n"
        "    permissions:\n"
        "      contents: read\n"
        "      pages: write\n"
        "      id-token: write\n"
        "    steps:\n"
        "      - run: |\n"
        "          python3 - <<'PYTHON'\n"
        f"          {_STALE_DEPLOY_SUMMARY}\n"
        "          PYTHON\n"
    )
    other = (
        "  build-manual:\n"
        "    runs-on: ubuntu-24.04\n"
        "    permissions:\n"
        "      contents: read\n"
        "    steps:\n"
        "      - run: task manual:build\n"
    )
    return (
        "name: Release\n"
        "on:\n  push:\n    branches: [main]\n"
        "permissions:\n  contents: read\n"
        "jobs:\n" + other + deploy + "".join(extra_jobs)
    )


def test_synthetic_release_with_only_the_deploy_docs_allowance_passes():
    text = _synthetic_release()
    assert _reporting_problems(RELEASE_WORKFLOW, text) == []
    assert _permission_problems(text, RELEASE_WORKFLOW) == []


def test_pull_requests_write_with_github_script_in_release_yml_fails():
    """A reporting job added to release.yml must fail, as it did before the manual."""
    job = (
        "  report:\n"
        "    runs-on: ubuntu-24.04\n"
        "    permissions:\n"
        "      pull-requests: write\n"
        "    steps:\n"
        "      - uses: actions/github-script@v7\n"
    )
    problems = _reporting_problems(RELEASE_WORKFLOW, _synthetic_release(job))
    assert "release.yml matches pull-requests:\\s*write" in problems, problems
    assert "release.yml matches actions/github-script" in problems, problems
    assert "release.yml report pull-requests: write" in problems, problems


@pytest.mark.parametrize("grant", ["issues", "checks", "pull-requests", "statuses"])
@pytest.mark.parametrize("quote", ["", "'", '"'])
def test_other_reporting_job_permissions_in_release_yml_fail(grant: str, quote: str):
    job = (
        "  report:\n"
        "    runs-on: ubuntu-24.04\n"
        "    permissions:\n"
        f"      {grant}: {quote}write{quote} # reports\n"
        "    steps:\n"
        "      - run: echo hi\n"
    )
    problems = _reporting_problems(RELEASE_WORKFLOW, _synthetic_release(job))
    assert f"release.yml report {grant}: write" in problems, problems


@pytest.mark.parametrize("grant", ["'write'", '"write"', "write"])
@pytest.mark.parametrize("extra", ["", "      contents: read\n      id-token: write\n"])
def test_pages_write_on_another_release_job_fails(grant: str, extra: str):
    """The exact deploy-docs mapping on a differently named job is still refused."""
    job = (
        "  publish:\n"
        "    runs-on: ubuntu-24.04\n"
        "    permissions:\n"
        f"      pages: {grant}\n"
        f"{extra}"
        "    steps:\n"
        "      - run: echo hi\n"
    )
    problems = _reporting_problems(RELEASE_WORKFLOW, _synthetic_release(job))
    assert "release.yml publish pages: write" in problems, problems


@pytest.mark.parametrize("name", ["verify.yml", "manual.yml"])
def test_deploy_docs_job_in_another_workflow_cannot_write_pages(name: str):
    path = WORKFLOWS / name
    problems = _reporting_problems(path, _synthetic_release())
    assert f"{name} deploy-docs pages: write" in problems, problems
    assert f"{name} matches pages:\\s*write" in problems, problems
    assert f"{name} matches GITHUB_STEP_SUMMARY" in problems, problems


_DEPLOY_DOCS_PERMISSION_EDITS = [
    pytest.param("issues: write", id="issues-write"),
    pytest.param("checks: write", id="checks-write"),
    pytest.param("pull-requests: write", id="pull-requests-write"),
    pytest.param("statuses: write", id="statuses-write"),
    pytest.param("issues: 'write'", id="issues-single-quoted"),
    pytest.param('checks: "write"', id="checks-double-quoted"),
    pytest.param("issues: write # keep", id="issues-commented"),
    pytest.param("contents: write", id="contents-write"),
    pytest.param("actions: write", id="actions-write"),
    pytest.param("deployments: 'write'", id="deployments-quoted"),
]


@pytest.mark.parametrize("line", _DEPLOY_DOCS_PERMISSION_EDITS)
def test_another_permission_on_deploy_docs_fails(line: str):
    deploy = _synthetic_release().split("  deploy-docs:\n", 1)[1]
    deploy = deploy.replace("      id-token: write\n", f"      id-token: write\n      {line}\n", 1)
    text = _synthetic_release(deploy_docs=f"  deploy-docs:\n{deploy}")
    problems = _reporting_problems(RELEASE_WORKFLOW, text)
    assert "release.yml deploy-docs permissions are not the manual deploy mapping" in problems, (
        problems
    )


@pytest.mark.parametrize(
    "step",
    [
        "      - uses: actions/github-script@v7\n",
        "      - uses: dorny/test-reporter@v1\n",
        "      - uses: actions/upload-pages-artifact@v3\n",
    ],
)
def test_reporting_step_in_deploy_docs_fails(step: str):
    base = _synthetic_release().split("  deploy-docs:\n", 1)[1]
    text = _synthetic_release(deploy_docs=f"  deploy-docs:\n{base}{step}")
    assert _reporting_problems(RELEASE_WORKFLOW, text), step


def test_summary_line_in_deploy_docs_other_than_the_stale_one_fails():
    base = _synthetic_release().split("  deploy-docs:\n", 1)[1]
    step = '      - run: echo hi >> "$GITHUB_STEP_SUMMARY"\n'
    text = _synthetic_release(deploy_docs=f"  deploy-docs:\n{base}{step}")
    problems = _reporting_problems(RELEASE_WORKFLOW, text)
    assert "release.yml matches GITHUB_STEP_SUMMARY" in problems, problems


def test_summary_line_in_another_release_job_fails():
    job = (
        "  notify:\n"
        "    runs-on: ubuntu-24.04\n"
        "    steps:\n"
        "      - run: |\n"
        f"          {_STALE_DEPLOY_SUMMARY}\n"
    )
    problems = _reporting_problems(RELEASE_WORKFLOW, _synthetic_release(job))
    assert "release.yml matches GITHUB_STEP_SUMMARY" in problems, problems


def test_changed_stale_summary_line_in_deploy_docs_fails():
    deploy = _synthetic_release().split("  deploy-docs:\n", 1)[1]
    deploy = deploy.replace(_STALE_DEPLOY_SUMMARY, _STALE_DEPLOY_SUMMARY.replace('"a"', '"w"'), 1)
    text = _synthetic_release(deploy_docs=f"  deploy-docs:\n{deploy}")
    problems = _reporting_problems(RELEASE_WORKFLOW, text)
    assert "release.yml matches GITHUB_STEP_SUMMARY" in problems, problems


@pytest.mark.parametrize("where", ["workflow", "job"])
@pytest.mark.parametrize("spelling", ["write-all", "'write-all'"])
def test_write_all_in_release_yml_fails(where: str, spelling: str):
    if where == "workflow":
        text = _synthetic_release().replace(
            "permissions:\n  contents: read\njobs:", f"permissions: {spelling}\njobs:", 1
        )
    else:
        text = _synthetic_release().replace(
            "    permissions:\n      contents: read\n    steps:\n      - run: task manual:build",
            f"    permissions: {spelling}\n    steps:\n      - run: task manual:build",
            1,
        )
    assert "write-all" in " ".join(_permission_problems(text, RELEASE_WORKFLOW))


def _captured_media(tmp_path: Path, media: str | None, inherited: str | None = None) -> str:
    """Run run.sh against a stub CLI and return the LIVINGPROOF_VERIFIER_MEDIA it saw."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "livingproof").write_text(
        '#!/bin/sh\nprintf \'%s\' "${LIVINGPROOF_VERIFIER_MEDIA-<unset>}" > "$CAPTURE_MEDIA"\n',
        encoding="utf-8",
    )
    (bin_dir / "livingproof").chmod(0o755)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["CAPTURE_MEDIA"] = str(tmp_path / "media")
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(tmp_path / "out")
    if media is not None:
        env["INPUT_MEDIA"] = media
    if inherited is not None:
        env["LIVINGPROOF_VERIFIER_MEDIA"] = inherited
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    return (tmp_path / "media").read_text(encoding="utf-8")


@pytest.mark.parametrize("media", ["true", "false"])
def test_media_input_reaches_the_verifier_through_its_environment_variable(tmp_path, media):
    assert _captured_media(tmp_path, media) == media


@pytest.mark.parametrize("media", [None, ""])
def test_unset_or_empty_media_passes_empty_so_the_verifier_default_applies(tmp_path, media):
    # The default lives in the verifier (an empty value is its default, on); an inherited
    # value never leaks through.
    assert _captured_media(tmp_path, media, inherited="false") == ""


_PROVENANCE = {
    "INPUT_COMMIT": ("LIVINGPROOF_VERIFIER_COMMIT", "1" * 40),
    "INPUT_CI_RUN_URL": (
        "LIVINGPROOF_VERIFIER_CI_RUN_URL",
        "https://github.com/Living-Proof-Labs/example/actions/runs/123",
    ),
}


def _captured_provenance(
    tmp_path: Path, inputs: dict[str, str], inherited: dict[str, str] | None = None
) -> dict[str, str]:
    """Run run.sh against a stub CLI and return the provenance variables it saw."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "livingproof").write_text(
        "#!/bin/sh\n"
        "printf '%s\\n%s\\n' \"${LIVINGPROOF_VERIFIER_COMMIT-<unset>}\" "
        '"${LIVINGPROOF_VERIFIER_CI_RUN_URL-<unset>}" > "$CAPTURE_PROVENANCE"\n',
        encoding="utf-8",
    )
    (bin_dir / "livingproof").chmod(0o755)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["CAPTURE_PROVENANCE"] = str(tmp_path / "provenance")
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(tmp_path / "out")
    env.update(inputs)
    env.update(inherited or {})
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    commit, url = (tmp_path / "provenance").read_text(encoding="utf-8").splitlines()
    return {"LIVINGPROOF_VERIFIER_COMMIT": commit, "LIVINGPROOF_VERIFIER_CI_RUN_URL": url}


def test_commit_and_ci_run_url_reach_the_verifier_unchanged(tmp_path):
    seen = _captured_provenance(tmp_path, {key: value for key, (_, value) in _PROVENANCE.items()})
    assert seen == dict(_PROVENANCE.values())


@pytest.mark.parametrize("value", [None, ""])
def test_unset_or_empty_provenance_passes_empty_and_an_inherited_one_does_not_leak(tmp_path, value):
    # Empty is no override in the verifier, so the config's provenance block applies.
    inputs = {} if value is None else {key: value for key in _PROVENANCE}
    inherited = {name: "stale" for name, _ in _PROVENANCE.values()}
    seen = _captured_provenance(tmp_path, inputs, inherited)
    assert seen == {name: "" for name, _ in _PROVENANCE.values()}


def test_the_action_records_commit_and_ci_run_url_in_run_json(tmp_path):
    """run.sh plus the locked verifier record both inputs as run.json provenance.

    Fails with a verifier that predates --commit / --ci-run-url (before 17.1.0), which
    ignores the variables and records null.
    """
    commit = "1" * 40
    url = "https://github.com/Living-Proof-Labs/verify-action/actions/runs/123"
    config = _config(tmp_path, _descriptors() / "mock-evaluator-pass.json")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_COMMIT"] = commit
    env["INPUT_CI_RUN_URL"] = url
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    provenance = _saved_run(output)["provenance"]
    assert provenance["commit"] == commit
    assert provenance["ci_run_url"] == url


def test_image_inputs_are_declared_with_report_action_wording():
    image_block = _action_input("image")
    assert "Optional Living Proof container image to run livingproof inside" in image_block
    assert "ghcr.io/living-proof-labs/livingproof" in image_block
    assert "Empty runs" in image_block
    assert "livingproof from PATH." in image_block
    assert "required: false" in image_block
    assert re.search(r'(?m)^    default: ""$', image_block)

    version_block = _action_input("image-version")
    assert "Optional tag for image when image is set without a tag or digest" in version_block
    assert "17.0.15" in version_block
    assert "required: false" in version_block
    assert re.search(r'(?m)^    default: ""$', version_block)

    action_text = ACTION.read_text(encoding="utf-8")
    assert "INPUT_IMAGE: ${{ inputs.image }}" in action_text
    assert "INPUT_IMAGE_VERSION: ${{ inputs.image-version }}" in action_text


def test_readme_and_docs_describe_image_inputs_like_report_action():
    for path in (README, ROOT / "docs" / "index.md"):
        text = " ".join(path.read_text(encoding="utf-8").split())
        lower = text.lower()
        assert "optional living proof container image to run" in lower, path
        assert "ghcr.io/living-proof-labs/livingproof" in text, path
        assert "from `PATH`" in text, path
        assert "tag for `image` when `image` is set without a tag or digest" in text, path
        assert "`17.0.15`" in text, path
        assert "LIVINGPROOF_IMAGE_REF" in text, path
        assert "provenance.image" in text, path


def _stub_docker(
    tmp_path: Path,
    *,
    repo_digests: list[str] | None = None,
    cached: bool = True,
    pull_rc: int = 0,
    run_rc: int = 0,
    write_result: bool = True,
) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    capture = tmp_path / "docker-calls.jsonl"
    (bin_dir / "livingproof").write_text(
        "#!/bin/sh\necho 'host livingproof should not be called' >&2\nexit 99\n",
        encoding="utf-8",
    )
    (bin_dir / "livingproof").chmod(0o755)
    script = f"""#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

capture = Path({str(capture)!r})
calls = []
if capture.exists():
    calls = [json.loads(line) for line in capture.read_text(encoding="utf-8").splitlines() if line]
args = sys.argv[1:]
calls.append({{"args": args, "env": {{k: v for k, v in os.environ.items() if k.startswith("LIVINGPROOF_")}}}})
capture.write_text("\\n".join(json.dumps(c) for c in calls) + "\\n", encoding="utf-8")

state_file = Path({str(tmp_path / "docker-pulled")!r})
if args[:2] == ["image", "inspect"]:
    cached = {cached!r} or state_file.exists()
    if not cached:
        sys.exit(1)
    if "--format" in args:
        for entry in {repo_digests or []!r}:
            print(entry)
    sys.exit(0)
if args[:1] == ["pull"]:
    if {pull_rc!r} != 0:
        print("manifest unknown", file=sys.stderr)
        sys.exit({pull_rc!r})
    state_file.write_text("pulled", encoding="utf-8")
    sys.exit(0)
if args[:1] == ["run"]:
    container_env = {{}}
    mounts = []
    i = 1
    while i < len(args):
        if args[i] == "-e" and i + 1 < len(args):
            k, _, v = args[i + 1].partition("=")
            container_env[k] = v
            i += 2
        elif args[i] == "-v" and i + 1 < len(args):
            mounts.append(args[i + 1])
            i += 2
        elif args[i] in ("--entrypoint", "--user", "-w"):
            i += 2
        else:
            i += 1
    assert "LIVINGPROOF_VERIFIER_RESULT_FILE" not in container_env, container_env
    gout = container_env.get("GITHUB_OUTPUT", "").strip()
    calls[-1]["github_output_existed"] = bool(gout and Path(gout).exists())
    capture.write_text("\\n".join(json.dumps(c) for c in calls) + "\\n", encoding="utf-8")
    if {write_result!r}:
        if gout:
            target = Path(gout)
            best_mode = None
            best_len = -1
            for spec in mounts:
                parts = spec.split(":")
                mount_dst = Path(parts[1])
                mode = parts[2] if len(parts) > 2 else "rw"
                if target == mount_dst or mount_dst in target.parents:
                    depth = len(mount_dst.parts)
                    if depth > best_len:
                        best_len = depth
                        best_mode = mode
            assert best_mode == "rw", (gout, mounts, best_mode)
            with target.open("a", encoding="utf-8") as handle:
                handle.write("run_json=/tmp/run.json\\nrun_id=0123\\nverdict=PASS\\n")
    sys.exit({run_rc!r})
sys.exit(2)
"""
    docker_bin = bin_dir / "docker"
    docker_bin.write_text(script, encoding="utf-8")
    docker_bin.chmod(0o755)
    return bin_dir


def _docker_calls(tmp_path: Path) -> list[dict]:
    capture = tmp_path / "docker-calls.jsonl"
    if not capture.exists():
        return []
    return [json.loads(line) for line in capture.read_text(encoding="utf-8").splitlines() if line]


def _mount_targets(run_args: list[str]) -> list[str]:
    mounts = []
    for i, arg in enumerate(run_args):
        if arg == "-v" and i + 1 < len(run_args):
            mounts.append(run_args[i + 1])
    return mounts


def test_image_mode_pulls_resolves_digest_mounts_workspace_and_writes_outputs(tmp_path):
    ws = tmp_path / "workspace"
    (ws / "fixtures").mkdir(parents=True)
    config = ws / "fixtures" / "config.json"
    config.write_text("{}", encoding="utf-8")
    rtemp = tmp_path / "runner-temp"
    rtemp.mkdir()
    digest = "sha256:" + "ab" * 32
    bin_dir = _stub_docker(
        tmp_path,
        repo_digests=[f"ghcr.io/living-proof-labs/livingproof@{digest}"],
        cached=False,
    )
    gout = tmp_path / "github-output.txt"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_WORKSPACE"] = str(ws)
    env["RUNNER_TEMP"] = str(rtemp)
    env["GITHUB_OUTPUT"] = str(gout)
    env["LIVINGPROOF_IMAGE_REF"] = "stale-host-ref"
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof"
    env["INPUT_IMAGE_VERSION"] = "17.0.15"
    env["INPUT_CONFIG"] = "fixtures/config.json"
    env["INPUT_OUTPUT"] = "results/container"
    env["INPUT_ROBOT"] = "mock"
    env["INPUT_SIM"] = "mock"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 0, completed.stderr
    assert (ws / "results" / "container").is_dir()

    calls = _docker_calls(tmp_path)
    assert [c["args"][0] for c in calls] == ["image", "pull", "image", "run"]
    assert calls[1]["args"] == ["pull", "ghcr.io/living-proof-labs/livingproof:17.0.15"]

    run_args = calls[3]["args"]
    assert (
        "--entrypoint" in run_args and run_args[run_args.index("--entrypoint") + 1] == "livingproof"
    )
    assert "-w" in run_args and run_args[run_args.index("-w") + 1] == str(ws.resolve())
    expected_tail = [
        "ghcr.io/living-proof-labs/livingproof:17.0.15",
        "verifier",
        "run",
        "--config",
        str(config.resolve()),
        "--output",
        str((ws / "results" / "container").resolve()),
    ]
    assert run_args[-len(expected_tail) :] == expected_tail

    mounts = _mount_targets(run_args)
    assert f"{ws.resolve()}:{ws.resolve()}:ro" in mounts
    assert f"{rtemp.resolve()}:{rtemp.resolve()}" in mounts
    out_resolved = (ws / "results" / "container").resolve()
    assert f"{out_resolved}:{out_resolved}" in mounts
    assert f"{gout.resolve()}:{gout.resolve()}" in mounts
    targets = [m.split(":")[1] for m in mounts]
    assert len(targets) == len(set(targets)), f"duplicate mount targets: {mounts}"

    env_flags = [run_args[i + 1] for i, a in enumerate(run_args) if a == "-e"]
    assert (
        f"LIVINGPROOF_IMAGE_REF=ghcr.io/living-proof-labs/livingproof:17.0.15@{digest}" in env_flags
    )
    assert "LIVINGPROOF_VERIFIER_ROBOT=mock" in env_flags
    assert "LIVINGPROOF_VERIFIER_SIM=mock" in env_flags
    assert "LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES=" in env_flags
    assert f"GITHUB_OUTPUT={gout.resolve()}" in env_flags
    assert not any(flag.startswith("LIVINGPROOF_VERIFIER_RESULT_FILE") for flag in env_flags)
    assert gout.read_text(encoding="utf-8").splitlines() == [
        "run_json=/tmp/run.json",
        "run_id=0123",
        "verdict=PASS",
    ]


def test_image_mode_digest_pinned_image_passes_ref_without_inspect(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    digest = "sha256:" + "cd" * 32
    pinned = f"ghcr.io/living-proof-labs/livingproof:17.0.15@{digest}"
    bin_dir = _stub_docker(tmp_path)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_IMAGE"] = pinned
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 0, completed.stderr
    calls = _docker_calls(tmp_path)
    assert [c["args"][0] for c in calls] == ["run"]
    env_flags = [calls[0]["args"][i + 1] for i, a in enumerate(calls[0]["args"]) if a == "-e"]
    assert f"LIVINGPROOF_IMAGE_REF={pinned}" in env_flags


def test_image_mode_registry_port_with_image_version_and_empty_repo_digests(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    bin_dir = _stub_docker(tmp_path, repo_digests=[], cached=True)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_IMAGE"] = "localhost:5000/livingproof"
    env["INPUT_IMAGE_VERSION"] = "17.0.15"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 0, completed.stderr
    calls = _docker_calls(tmp_path)
    run_args = calls[-1]["args"]
    assert "localhost:5000/livingproof:17.0.15" in run_args
    env_flags = [run_args[i + 1] for i, a in enumerate(run_args) if a == "-e"]
    assert not any(flag.startswith("LIVINGPROOF_IMAGE_REF=") for flag in env_flags)


@pytest.mark.parametrize(
    "image",
    [
        "ghcr.io/living-proof-labs/livingproof:17.0.15",
        "ghcr.io/living-proof-labs/livingproof@sha256:" + "ab" * 32,
        "localhost:5000/livingproof:17.0.15",
    ],
)
def test_image_version_with_tagged_or_digest_image_fails_before_docker(tmp_path, image):
    bin_dir = _stub_docker(tmp_path)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_IMAGE"] = image
    env["INPUT_IMAGE_VERSION"] = "17.0.15"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = _run_action(tmp_path, env)
    assert completed.returncode != 0
    assert "image-version cannot be combined" in completed.stderr
    assert _docker_calls(tmp_path) == []


def test_image_mode_empty_output_fails_before_docker(tmp_path):
    bin_dir = _stub_docker(tmp_path)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.0.15"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = ""

    completed = _run_action(tmp_path, env)
    assert completed.returncode != 0
    assert "output is empty" in completed.stderr
    assert _docker_calls(tmp_path) == []


def test_image_mode_container_failure_propagates_without_writing_github_output(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    bin_dir = _stub_docker(tmp_path, run_rc=1, write_result=False)
    gout = tmp_path / "github-output.txt"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_OUTPUT"] = str(gout)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.0.15"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 1
    assert not gout.exists()


def test_empty_image_ignores_image_version_and_runs_from_path(tmp_path):
    descriptors = _descriptors()
    config = _config(tmp_path, descriptors / "mock-evaluator-pass.json")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_IMAGE"] = ""
    env["INPUT_IMAGE_VERSION"] = "17.0.15"
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert _saved_run(output)["verdict"] == "PASS"


def test_image_mode_does_not_duplicate_mounts_when_pwd_equals_runner_temp(tmp_path):
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    bin_dir = _stub_docker(tmp_path)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.0.15"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    run_args = _docker_calls(tmp_path)[-1]["args"]
    mounts = _mount_targets(run_args)
    assert mounts == [f"{tmp_path.resolve()}:{tmp_path.resolve()}"]


def test_image_mode_resolves_symlinks_external_paths_and_spaces(tmp_path):
    ws_real = tmp_path / "real workspace"
    ws_real.mkdir()
    ws_link = tmp_path / "ws-link"
    ws_link.symlink_to(ws_real)

    rt_real = tmp_path / "real temp"
    rt_real.mkdir()
    rt_link = tmp_path / "rt-link"
    rt_link.symlink_to(rt_real)

    ext_cfg_dir = tmp_path / "ext cfg"
    ext_cfg_dir.mkdir()
    real_cfg = ext_cfg_dir / "real config.json"
    real_cfg.write_text("{}", encoding="utf-8")
    cfg_link = ws_real / "cfg-link.json"
    cfg_link.symlink_to(real_cfg)

    ext_eval_dir = tmp_path / "ext-eval"
    ext_eval_dir.mkdir()
    eval_file = ext_eval_dir / "mock-*.json"
    eval_file.write_text("{}", encoding="utf-8")
    eval_link = ws_real / "eval-link.json"
    eval_link.symlink_to(eval_file)
    local_eval = ws_real / "local-eval.json"
    local_eval.write_text("{}", encoding="utf-8")

    bin_dir = _stub_docker(tmp_path)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_WORKSPACE"] = str(ws_link)
    env["RUNNER_TEMP"] = str(rt_link)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.0.15"
    env["INPUT_CONFIG"] = str(ws_link / "cfg-link.json")
    env["INPUT_OUTPUT"] = str(rt_link / "results dir")
    env["INPUT_EVALUATORS"] = f"{ws_link / 'eval-link.json'} local-eval.json"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws_link
    )
    assert completed.returncode == 0, completed.stderr
    run_args = _docker_calls(tmp_path)[-1]["args"]
    mounts = _mount_targets(run_args)
    assert f"{ext_cfg_dir.resolve()}:{ext_cfg_dir.resolve()}:ro" in mounts
    assert f"{ext_eval_dir.resolve()}:{ext_eval_dir.resolve()}:ro" in mounts
    assert f"{rt_real.resolve()}:{rt_real.resolve()}" in mounts
    assert run_args[run_args.index("--config") + 1] == str(real_cfg.resolve())
    assert run_args[run_args.index("--output") + 1] == str((rt_real / "results dir").resolve())
    env_flags = [run_args[i + 1] for i, a in enumerate(run_args) if a == "-e"]
    assert f"LIVINGPROOF_VERIFIER_EVALUATOR={eval_file.resolve()} local-eval.json" in env_flags


def test_image_mode_mounts_rw_output_under_ro_pwd_inside_runner_temp(tmp_path):
    rtemp = tmp_path / "rtemp"
    pwd = rtemp / "sub"
    pwd.mkdir(parents=True)
    (pwd / "config.json").write_text("{}", encoding="utf-8")
    bin_dir = _stub_docker(tmp_path)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["RUNNER_TEMP"] = str(rtemp)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.0.15"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=pwd
    )
    assert completed.returncode == 0, completed.stderr
    mounts = _mount_targets(_docker_calls(tmp_path)[-1]["args"])
    assert f"{pwd.resolve()}:{pwd.resolve()}:ro" in mounts
    assert f"{rtemp.resolve()}:{rtemp.resolve()}" in mounts
    assert f"{(pwd / 'out').resolve()}:{(pwd / 'out').resolve()}" in mounts


def test_image_mode_prefers_matching_repo_digest_and_propagates_pull_failure(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    first = "sha256:" + "11" * 32
    second = "sha256:" + "22" * 32
    bin_dir = _stub_docker(
        tmp_path,
        repo_digests=[
            f"localhost:5000/other@{first}",
            f"ghcr.io/living-proof-labs/livingproof@{second}",
        ],
        cached=True,
    )
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.0.15"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 0, completed.stderr
    run_args = _docker_calls(tmp_path)[-1]["args"]
    env_flags = [run_args[i + 1] for i, a in enumerate(run_args) if a == "-e"]
    assert (
        f"LIVINGPROOF_IMAGE_REF=ghcr.io/living-proof-labs/livingproof:17.0.15@{second}" in env_flags
    )

    # Pull failure propagates without running docker run or writing GITHUB_OUTPUT
    fail_tmp = tmp_path / "pull-fail"
    fail_tmp.mkdir()
    fail_bin = _stub_docker(fail_tmp, cached=False, pull_rc=1)
    gout = fail_tmp / "github-output.txt"
    fail_env = _base_env(fail_tmp)
    fail_env["PATH"] = f"{fail_bin}{os.pathsep}{fail_env.get('PATH', '')}"
    fail_env["GITHUB_OUTPUT"] = str(gout)
    fail_env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/missing:0.0.0"
    fail_env["INPUT_CONFIG"] = str(ws / "config.json")
    fail_env["INPUT_OUTPUT"] = str(fail_tmp / "out")
    failed = _run_action(fail_tmp, fail_env)
    assert failed.returncode != 0
    assert "manifest unknown" in failed.stderr
    assert not gout.exists()
    assert [c["args"][0] for c in _docker_calls(fail_tmp)] == ["image", "pull"]


def test_container_fixture_config_runs_with_mock_evaluator(tmp_path):
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["INPUT_CONFIG"] = str(ROOT / "fixtures" / "container-config.json")
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_ROBOT"] = "mock"
    env["INPUT_SIM"] = "mock"
    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    doc = _saved_run(output)
    assert doc["verdict"] == "PASS"
    assert doc["evaluators"][0]["id"] == "mock-evaluator-pass"
    assert doc["provenance"]["robot"]["name"] == "mock"
    assert doc["provenance"]["simulator"]["name"] == "mock"


def test_package_override_inputs_are_declared_with_report_action_wording():
    verifier_block = _action_input("verifier-version")
    assert (
        "Exact livingproof-verifier version to install with livingproof install" in verifier_block
    )
    assert "Empty keeps the image version." in verifier_block
    assert "required: false" in verifier_block
    assert re.search(r'(?m)^    default: ""$', verifier_block)

    packages_block = _action_input("packages")
    assert (
        "Space-separated NAME=VERSION package specs to install with livingproof" in packages_block
    )
    assert "Empty keeps" in packages_block
    assert "required: false" in packages_block
    assert re.search(r'(?m)^    default: ""$', packages_block)

    action_text = ACTION.read_text(encoding="utf-8")
    assert "INPUT_VERIFIER_VERSION: ${{ inputs.verifier-version }}" in action_text
    assert "INPUT_PACKAGES: ${{ inputs.packages }}" in action_text


def test_readme_and_docs_describe_package_override_inputs_like_report_action():
    for path in (README, ROOT / "docs" / "index.md"):
        text = " ".join(path.read_text(encoding="utf-8").split())
        assert "`verifier-version` and `packages`" in text, path
        assert "install exact package versions with `livingproof install`" in text, path
        assert 'default to `""` to keep the image\'s versions' in text, path
        assert "callers normally leave them unset" in text, path
        assert "livingproof-verifier=<version>" in text, path
        assert "`NAME=VERSION`" in text, path


def _stub_livingproof_multi(
    tmp_path: Path,
    *,
    install_rc: int = 0,
    install_stdout: str | None = None,
) -> tuple[Path, Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    capture = tmp_path / "livingproof-calls.jsonl"
    verifier_env_capture = tmp_path / "livingproof-verifier-env.json"
    script = f"""#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

capture = Path({str(capture)!r})
calls = []
if capture.exists():
    calls = [json.loads(line) for line in capture.read_text(encoding="utf-8").splitlines() if line]
args = sys.argv[1:]
calls.append(args)
capture.write_text("\\n".join(json.dumps(c) for c in calls) + "\\n", encoding="utf-8")
if args[:1] == ["install"]:
    if {install_stdout!r} is not None:
        sys.stdout.write({install_stdout!r})
        sys.stdout.flush()
    if {install_rc!r} != 0:
        print("install failed", file=sys.stderr)
    sys.exit({install_rc!r})
installed_path = os.environ.get("LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES")
installed_contents = None
if installed_path and Path(installed_path).is_file():
    installed_contents = Path(installed_path).read_text(encoding="utf-8")
Path({str(verifier_env_capture)!r}).write_text(
    json.dumps(
        {{
            "installed_packages_env": installed_path,
            "installed_packages_contents": installed_contents,
        }}
    ),
    encoding="utf-8",
)
sys.exit(0)
"""
    lp_bin = bin_dir / "livingproof"
    lp_bin.write_text(script, encoding="utf-8")
    lp_bin.chmod(0o755)
    return bin_dir, capture


def _lp_calls(capture: Path) -> list[list[str]]:
    if not capture.exists():
        return []
    return [json.loads(line) for line in capture.read_text(encoding="utf-8").splitlines() if line]


def test_run_sh_installs_exact_versions_before_verifier_run(tmp_path):
    bin_dir, capture = _stub_livingproof_multi(tmp_path)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_VERIFIER_VERSION"] = " 20.2.5 "
    env["INPUT_PACKAGES"] = "livingproof-sim-mujoco=5.1.0  livingproof-unitree-g1=3.0.0"

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert _lp_calls(capture) == [
        [
            "install",
            "--json",
            "livingproof-verifier=20.2.5",
            "livingproof-sim-mujoco=5.1.0",
            "livingproof-unitree-g1=3.0.0",
        ],
        [
            "verifier",
            "run",
            "--config",
            str(config),
            "--output",
            str(output),
        ],
    ]


def test_run_sh_packages_supports_multiline_input(tmp_path):
    bin_dir, capture = _stub_livingproof_multi(tmp_path)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_PACKAGES"] = "\n  livingproof-sim-mujoco=5.1.0\n  livingproof-unitree-g1=3.0.0\n"

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert _lp_calls(capture)[0] == [
        "install",
        "--json",
        "livingproof-sim-mujoco=5.1.0",
        "livingproof-unitree-g1=3.0.0",
    ]


@pytest.mark.parametrize("value", [None, "", "   "])
def test_run_sh_skips_install_when_package_override_inputs_are_empty_or_whitespace(tmp_path, value):
    bin_dir, capture = _stub_livingproof_multi(tmp_path)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    if value is not None:
        env["INPUT_VERIFIER_VERSION"] = value
        env["INPUT_PACKAGES"] = value

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert _lp_calls(capture) == [
        ["verifier", "run", "--config", str(config), "--output", str(output)],
    ]


def test_run_sh_packages_does_not_glob_expand(tmp_path):
    (tmp_path / "pkg-a").write_text("x", encoding="utf-8")
    (tmp_path / "pkg-b").write_text("y", encoding="utf-8")
    bin_dir, capture = _stub_livingproof_multi(tmp_path)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_PACKAGES"] = "pkg-*"

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert _lp_calls(capture)[0] == ["install", "--json", "pkg-*"]


def test_run_sh_install_failure_stops_before_verifier_run(tmp_path):
    bin_dir, capture = _stub_livingproof_multi(tmp_path, install_rc=1)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_VERIFIER_VERSION"] = "20.2.5"

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 1
    assert "install failed" in completed.stderr
    assert _lp_calls(capture) == [["install", "--json", "livingproof-verifier=20.2.5"]]


def test_image_mode_with_package_overrides_installs_runs_and_chowns_in_one_container(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    config = ws / "config.json"
    config.write_text("{}", encoding="utf-8")
    rtemp = tmp_path / "runner-temp"
    rtemp.mkdir()
    digest = "sha256:" + "ef" * 32
    bin_dir = _stub_docker(
        tmp_path,
        repo_digests=[f"ghcr.io/living-proof-labs/livingproof@{digest}"],
        cached=True,
    )
    gout = tmp_path / "github-output.txt"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_WORKSPACE"] = str(ws)
    env["RUNNER_TEMP"] = str(rtemp)
    env["GITHUB_OUTPUT"] = str(gout)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof"
    env["INPUT_IMAGE_VERSION"] = "17.0.15"
    env["INPUT_VERIFIER_VERSION"] = "20.2.5"
    env["INPUT_PACKAGES"] = "livingproof-evaluator=4.3.13"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "results/container-install"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 0, completed.stderr

    calls = _docker_calls(tmp_path)
    assert [c["args"][0] for c in calls] == ["image", "image", "run"]
    run_args = calls[2]["args"]
    assert "--entrypoint" in run_args and run_args[run_args.index("--entrypoint") + 1] == "bash"
    assert "--user" not in run_args
    env_flags = [run_args[i + 1] for i, a in enumerate(run_args) if a == "-e"]
    installed_json = rtemp.resolve() / "livingproof-installed-packages.json"
    assert f"LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES={installed_json}" in env_flags
    image_idx = run_args.index("ghcr.io/living-proof-labs/livingproof:17.0.15")
    tail = run_args[image_idx + 1 :]
    assert tail[0] == "-c"
    assert (
        'livingproof install --json "${@:1:install_count}" > "$installed_packages_file"' in tail[1]
    )
    assert 'livingproof verifier run --config "$config_arg" --output "$output_arg"' in tail[1]
    assert 'chown -R "${host_uid}:${host_gid}" "$output_arg"' in tail[1]
    assert 'chown "${host_uid}:${host_gid}" "$installed_packages_file"' in tail[1]
    assert tail[2:9] == [
        "_",
        "2",
        str(os.getuid()),
        str(os.getgid()),
        str(config.resolve()),
        str((ws / "results" / "container-install").resolve()),
        str(installed_json),
    ]
    assert tail[9:] == ["livingproof-verifier=20.2.5", "livingproof-evaluator=4.3.13"]
    assert f"GITHUB_OUTPUT={gout.resolve()}" in env_flags
    mounts = _mount_targets(run_args)
    assert f"{gout.resolve()}:{gout.resolve()}" in mounts
    assert gout.read_text(encoding="utf-8").splitlines() == [
        "run_json=/tmp/run.json",
        "run_id=0123",
        "verdict=PASS",
    ]


def test_image_mode_with_package_overrides_propagates_failure(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    bin_dir = _stub_docker(tmp_path, run_rc=1, write_result=False)
    gout = tmp_path / "github-output.txt"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_OUTPUT"] = str(gout)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.0.15"
    env["INPUT_VERIFIER_VERSION"] = "20.2.5"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 1
    assert not gout.exists()


def _outputs(gout: Path) -> dict[str, str]:
    return dict(line.split("=", 1) for line in gout.read_text(encoding="utf-8").splitlines())


def _failing_host_cli(tmp_path: Path, script: str) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "livingproof").write_text(script, encoding="utf-8")
    (bin_dir / "livingproof").chmod(0o755)
    return bin_dir


@pytest.mark.parametrize("packages", ["", "livingproof-evaluator=4.3.13"])
def test_host_verifier_failure_still_writes_outputs_and_keeps_its_exit_code(tmp_path, packages):
    bin_dir = _failing_host_cli(
        tmp_path,
        "#!/bin/sh\n"
        'if [ "$1" = install ]; then exit 0; fi\n'
        'if [ -n "${LIVINGPROOF_VERIFIER_RESULT_FILE:-}" ]; then exit 98; fi\n'
        "printf 'run_json=/tmp/run.json\\nrun_id=0456\\nverdict=FAIL\\n' "
        '>> "$GITHUB_OUTPUT"\n'
        "exit 3\n",
    )
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    gout = tmp_path / "github-output.txt"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_OUTPUT"] = str(gout)
    env["INPUT_CONFIG"] = str(tmp_path / "config.json")
    env["INPUT_OUTPUT"] = str(tmp_path / "out")
    env["INPUT_PACKAGES"] = packages

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 3
    assert _outputs(gout) == {"run_json": "/tmp/run.json", "run_id": "0456", "verdict": "FAIL"}


@pytest.mark.parametrize("verifier_version", ["", "20.2.5"])
def test_image_verifier_failure_still_writes_outputs_and_keeps_its_exit_code(
    tmp_path, verifier_version
):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    bin_dir = _stub_docker(tmp_path, run_rc=4, write_result=True)
    gout = tmp_path / "github-output.txt"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_OUTPUT"] = str(gout)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.0.15"
    env["INPUT_VERIFIER_VERSION"] = verifier_version
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 4
    assert _outputs(gout) == {"run_json": "/tmp/run.json", "run_id": "0123", "verdict": "PASS"}


def test_host_action_preserves_existing_github_output_without_trailing_newline(tmp_path):
    descriptors = _descriptors()
    config = _config(tmp_path, descriptors / "mock-evaluator-pass.json")
    output = tmp_path / "results"
    gout = tmp_path / "github-output.txt"
    gout.write_text("existing=yes", encoding="utf-8")
    env = _base_env(tmp_path)
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["GITHUB_OUTPUT"] = str(gout)

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    values = _outputs(gout)
    document = _saved_run(output)
    assert values["existing"] == "yes"
    assert values["verdict"] == document["verdict"] == "PASS"
    assert values["run_id"] == document["id"]
    assert Path(values["run_json"]) == output / "runs" / document["id"] / "run.json"


def test_image_mode_reuses_runner_temp_mount_when_github_output_is_inside_runner_temp(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    rtemp = tmp_path / "runner-temp"
    cmd_dir = rtemp / "_runner_file_commands"
    cmd_dir.mkdir(parents=True)
    gout = cmd_dir / "set_output_123"
    gout.write_text("prior=keep\n", encoding="utf-8")
    bin_dir = _stub_docker(tmp_path)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_WORKSPACE"] = str(ws)
    env["RUNNER_TEMP"] = str(rtemp)
    env["GITHUB_OUTPUT"] = str(gout)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.2.1"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 0, completed.stderr
    run_args = _docker_calls(tmp_path)[-1]["args"]
    mounts = _mount_targets(run_args)
    assert f"{gout.resolve()}:{gout.resolve()}" not in mounts
    assert f"{rtemp.resolve()}:{rtemp.resolve()}" in mounts
    env_flags = [run_args[i + 1] for i, a in enumerate(run_args) if a == "-e"]
    assert f"GITHUB_OUTPUT={gout.resolve()}" in env_flags
    assert gout.read_text(encoding="utf-8").splitlines() == [
        "prior=keep",
        "run_json=/tmp/run.json",
        "run_id=0123",
        "verdict=PASS",
    ]


def test_image_mode_mounts_rw_github_output_when_inside_ro_workspace(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    rtemp = tmp_path / "runner-temp"
    rtemp.mkdir()
    gout = ws / "github-output.txt"
    gout.write_text("", encoding="utf-8")
    bin_dir = _stub_docker(tmp_path)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_WORKSPACE"] = str(ws)
    env["RUNNER_TEMP"] = str(rtemp)
    env["GITHUB_OUTPUT"] = str(gout)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.2.1"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = str(tmp_path / "out")

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 0, completed.stderr
    mounts = _mount_targets(_docker_calls(tmp_path)[-1]["args"])
    assert f"{ws.resolve()}:{ws.resolve()}:ro" in mounts
    assert f"{gout.resolve()}:{gout.resolve()}" in mounts
    assert _outputs(gout) == {"run_json": "/tmp/run.json", "run_id": "0123", "verdict": "PASS"}


def test_image_mode_resolves_symlinked_github_output(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    rtemp = tmp_path / "runner-temp"
    rtemp.mkdir()
    ext = tmp_path / "ext"
    ext.mkdir()
    real_gout = ext / "real-output.txt"
    real_gout.write_text("", encoding="utf-8")
    gout_link = ws / "gout-link.txt"
    gout_link.symlink_to(real_gout)
    bin_dir = _stub_docker(tmp_path)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_WORKSPACE"] = str(ws)
    env["RUNNER_TEMP"] = str(rtemp)
    env["GITHUB_OUTPUT"] = str(gout_link)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.2.1"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = str(tmp_path / "out")

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 0, completed.stderr
    run_args = _docker_calls(tmp_path)[-1]["args"]
    mounts = _mount_targets(run_args)
    assert f"{real_gout.resolve()}:{real_gout.resolve()}" in mounts
    env_flags = [run_args[i + 1] for i, a in enumerate(run_args) if a == "-e"]
    assert f"GITHUB_OUTPUT={real_gout.resolve()}" in env_flags
    assert _outputs(real_gout) == {
        "run_json": "/tmp/run.json",
        "run_id": "0123",
        "verdict": "PASS",
    }


@pytest.mark.parametrize("raw", ["", "   \n\t "])
def test_image_mode_ignores_empty_or_whitespace_github_output(tmp_path, raw):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    bin_dir = _stub_docker(tmp_path)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_OUTPUT"] = raw
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.2.1"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 0, completed.stderr
    env_flags = [
        _docker_calls(tmp_path)[-1]["args"][i + 1]
        for i, a in enumerate(_docker_calls(tmp_path)[-1]["args"])
        if a == "-e"
    ]
    assert not any(flag.startswith("GITHUB_OUTPUT") for flag in env_flags)


def test_image_mode_preserves_existing_github_output_on_failure(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    gout = tmp_path / "github-output.txt"
    gout.write_text("keep=1\n", encoding="utf-8")
    bin_dir = _stub_docker(tmp_path, run_rc=1, write_result=False)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_OUTPUT"] = str(gout)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.2.1"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 1
    assert gout.read_text(encoding="utf-8") == "keep=1\n"


def test_image_mode_does_not_precreate_nonexistent_github_output_inside_runner_temp(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    rtemp = tmp_path / "runner-temp"
    rtemp.mkdir()
    gout = rtemp / "nested" / "nonexistent-output.txt"
    bin_dir = _stub_docker(tmp_path, run_rc=0, write_result=False)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_WORKSPACE"] = str(ws)
    env["RUNNER_TEMP"] = str(rtemp)
    env["GITHUB_OUTPUT"] = str(gout)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.2.1"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 0, completed.stderr
    assert not gout.exists()
    assert not (rtemp / "nested").exists()
    run_call = _docker_calls(tmp_path)[-1]
    assert not run_call["github_output_existed"]
    mounts = _mount_targets(run_call["args"])
    assert f"{gout.resolve()}:{gout.resolve()}" not in mounts
    assert f"{rtemp.resolve()}:{rtemp.resolve()}" in mounts


def test_image_mode_does_not_duplicate_mount_when_github_output_is_ro_workspace_dir(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    rtemp = tmp_path / "runner-temp"
    rtemp.mkdir()
    bin_dir = _stub_docker(tmp_path, run_rc=1, write_result=False)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_WORKSPACE"] = str(ws)
    env["RUNNER_TEMP"] = str(rtemp)
    env["GITHUB_OUTPUT"] = str(ws)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.2.1"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = str(tmp_path / "out")

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 1
    run_args = _docker_calls(tmp_path)[-1]["args"]
    mounts = _mount_targets(run_args)
    assert mounts.count(f"{ws.resolve()}:{ws.resolve()}:ro") == 1
    assert f"{ws.resolve()}:{ws.resolve()}" not in mounts
    targets = [m.split(":")[1] for m in mounts]
    assert len(targets) == len(set(targets)), f"duplicate mount targets: {mounts}"


def test_artifact_override_inputs_are_declared():
    artifacts_block = _action_input("artifacts")
    assert "local Python wheel (.whl) paths" in artifacts_block
    assert "livingproof install --artifact" in artifacts_block
    assert "Requires checksums" in artifacts_block
    assert "required: false" in artifacts_block
    assert re.search(r'(?m)^    default: ""$', artifacts_block)

    checksums_block = _action_input("checksums")
    assert "SHA256SUMS" in checksums_block
    assert "livingproof install --checksums" in checksums_block
    assert "required: false" in checksums_block
    assert re.search(r'(?m)^    default: ""$', checksums_block)

    action_text = ACTION.read_text(encoding="utf-8")
    assert "INPUT_ARTIFACTS: ${{ inputs.artifacts }}" in action_text
    assert "INPUT_CHECKSUMS: ${{ inputs.checksums }}" in action_text


def test_readme_and_docs_describe_artifact_and_checksums_inputs():
    for path in (README, ROOT / "docs" / "index.md"):
        text = " ".join(path.read_text(encoding="utf-8").split())
        assert "`artifacts` and `checksums`" in text, path
        assert "livingproof install --artifact … --checksums …" in text, path
        assert "SHA256SUMS" in text, path
        assert "mounted read-only" in text, path


def test_run_sh_passes_artifacts_and_checksums_on_host_path(tmp_path):
    bin_dir, capture = _stub_livingproof_multi(tmp_path)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    dist = tmp_path / "dist"
    dist.mkdir()
    whl_a = dist / "pkg_a-1.0.0-py3-none-any.whl"
    whl_b = dist / "pkg_b-2.0.0-py3-none-any.whl"
    sums_dir = tmp_path / "checksums dir"
    sums_dir.mkdir()
    sums = sums_dir / "SHA256SUMS"
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_ARTIFACTS"] = f"{whl_a} {whl_b}"
    env["INPUT_CHECKSUMS"] = f"  {sums}  "

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert _lp_calls(capture) == [
        [
            "install",
            "--json",
            "--artifact",
            str(whl_a),
            "--artifact",
            str(whl_b),
            "--checksums",
            str(sums),
        ],
        [
            "verifier",
            "run",
            "--config",
            str(config),
            "--output",
            str(output),
        ],
    ]


def test_run_sh_artifacts_supports_multiline_and_does_not_glob_expand(tmp_path):
    (tmp_path / "a.whl").write_text("x", encoding="utf-8")
    (tmp_path / "b.whl").write_text("y", encoding="utf-8")
    bin_dir, capture = _stub_livingproof_multi(tmp_path)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    env["INPUT_ARTIFACTS"] = "\n  *.whl\n  dist/other.whl\n"
    env["INPUT_CHECKSUMS"] = "dist/SHA256SUMS"

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert _lp_calls(capture)[0] == [
        "install",
        "--json",
        "--artifact",
        "*.whl",
        "--artifact",
        "dist/other.whl",
        "--checksums",
        "dist/SHA256SUMS",
    ]


@pytest.mark.parametrize(
    ("inputs", "expected_install"),
    [
        (
            {"INPUT_ARTIFACTS": "dist/a.whl"},
            ["install", "--json", "--artifact", "dist/a.whl"],
        ),
        (
            {"INPUT_CHECKSUMS": "dist/SHA256SUMS"},
            ["install", "--json", "--checksums", "dist/SHA256SUMS"],
        ),
        (
            {
                "INPUT_VERIFIER_VERSION": "20.2.5",
                "INPUT_PACKAGES": "livingproof-sim-mujoco=5.1.0",
                "INPUT_ARTIFACTS": "dist/a.whl",
                "INPUT_CHECKSUMS": "dist/SHA256SUMS",
            },
            [
                "install",
                "--json",
                "livingproof-verifier=20.2.5",
                "livingproof-sim-mujoco=5.1.0",
                "--artifact",
                "dist/a.whl",
                "--checksums",
                "dist/SHA256SUMS",
            ],
        ),
    ],
)
def test_run_sh_forwards_partial_or_mixed_install_inputs_to_livingproof(
    tmp_path, inputs, expected_install
):
    bin_dir, capture = _stub_livingproof_multi(tmp_path, install_rc=2)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(tmp_path / "results")
    env.update(inputs)

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 2
    assert _lp_calls(capture) == [expected_install]


@pytest.mark.parametrize("value", [None, "", "   ", "\n  \n"])
def test_run_sh_skips_install_when_artifact_inputs_are_empty_or_whitespace(tmp_path, value):
    bin_dir, capture = _stub_livingproof_multi(tmp_path)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    output = tmp_path / "results"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(output)
    if value is not None:
        env["INPUT_ARTIFACTS"] = value
        env["INPUT_CHECKSUMS"] = value

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    assert _lp_calls(capture) == [
        ["verifier", "run", "--config", str(config), "--output", str(output)],
    ]


def test_image_mode_with_artifacts_and_checksums_mounts_ro_resolves_symlinks_and_passes_args(
    tmp_path,
):
    ws_real = tmp_path / "real ws"
    ws_real.mkdir()
    ws_link = tmp_path / "ws-link"
    ws_link.symlink_to(ws_real)
    config = ws_real / "config.json"
    config.write_text("{}", encoding="utf-8")

    ext_dist = tmp_path / "ext dist"
    ext_dist.mkdir()
    real_wheel = ext_dist / "pkg_a-1.0.0-py3-none-any.whl"
    real_wheel.write_text("wheel", encoding="utf-8")
    wheel_link = ws_real / "wheel-link.whl"
    wheel_link.symlink_to(real_wheel)

    local_wheel = ws_real / "local.whl"
    local_wheel.write_text("local", encoding="utf-8")

    sums_dir = tmp_path / "ext sums"
    sums_dir.mkdir()
    real_sums = sums_dir / "SHA256SUMS"
    real_sums.write_text("abc  pkg_a-1.0.0-py3-none-any.whl\n", encoding="utf-8")

    rtemp = tmp_path / "runner-temp"
    rtemp.mkdir()
    digest = "sha256:" + "ab" * 32
    bin_dir = _stub_docker(
        tmp_path,
        repo_digests=[f"ghcr.io/living-proof-labs/livingproof@{digest}"],
        cached=True,
    )
    gout = tmp_path / "github-output.txt"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_WORKSPACE"] = str(ws_link)
    env["RUNNER_TEMP"] = str(rtemp)
    env["GITHUB_OUTPUT"] = str(gout)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof"
    env["INPUT_IMAGE_VERSION"] = "17.0.15"
    env["INPUT_ARTIFACTS"] = f"{ws_link / 'wheel-link.whl'} local.whl"
    env["INPUT_CHECKSUMS"] = str(real_sums)
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "results/container-artifact"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws_link
    )
    assert completed.returncode == 0, completed.stderr

    calls = _docker_calls(tmp_path)
    assert [c["args"][0] for c in calls] == ["image", "image", "run"]
    run_args = calls[2]["args"]
    assert "--entrypoint" in run_args and run_args[run_args.index("--entrypoint") + 1] == "bash"
    assert "--user" not in run_args

    mounts = _mount_targets(run_args)
    assert f"{ws_real.resolve()}:{ws_real.resolve()}:ro" in mounts
    assert f"{ext_dist.resolve()}:{ext_dist.resolve()}:ro" in mounts
    assert f"{sums_dir.resolve()}:{sums_dir.resolve()}:ro" in mounts
    assert f"{rtemp.resolve()}:{rtemp.resolve()}" in mounts
    targets = [m.split(":")[1] for m in mounts]
    assert len(targets) == len(set(targets)), f"duplicate mount targets: {mounts}"

    env_flags = [run_args[i + 1] for i, a in enumerate(run_args) if a == "-e"]
    installed_json = rtemp.resolve() / "livingproof-installed-packages.json"
    assert f"LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES={installed_json}" in env_flags

    image_idx = run_args.index("ghcr.io/living-proof-labs/livingproof:17.0.15")
    tail = run_args[image_idx + 1 :]
    assert tail[0] == "-c"
    assert tail[2:9] == [
        "_",
        "6",
        str(os.getuid()),
        str(os.getgid()),
        str(config.resolve()),
        str((ws_real / "results" / "container-artifact").resolve()),
        str(installed_json),
    ]
    assert tail[9:] == [
        "--artifact",
        str(real_wheel.resolve()),
        "--artifact",
        str(local_wheel.resolve()),
        "--checksums",
        str(real_sums.resolve()),
    ]
    assert gout.read_text(encoding="utf-8").splitlines() == [
        "run_json=/tmp/run.json",
        "run_id=0123",
        "verdict=PASS",
    ]


def test_image_mode_with_artifacts_in_runner_temp_and_missing_path_does_not_duplicate_mounts(
    tmp_path,
):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    rtemp = tmp_path / "runner-temp"
    rtemp.mkdir()
    wheel = rtemp / "pkg-1.0.0-py3-none-any.whl"
    wheel.write_text("wheel", encoding="utf-8")
    bin_dir = _stub_docker(tmp_path, run_rc=2, write_result=False)
    gout = tmp_path / "github-output.txt"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_WORKSPACE"] = str(ws)
    env["RUNNER_TEMP"] = str(rtemp)
    env["GITHUB_OUTPUT"] = str(gout)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.0.15"
    env["INPUT_ARTIFACTS"] = f"{wheel} missing/other.whl"
    env["INPUT_CHECKSUMS"] = str(rtemp / "SHA256SUMS")
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 2
    assert not gout.exists()

    run_args = _docker_calls(tmp_path)[-1]["args"]
    mounts = _mount_targets(run_args)
    assert f"{rtemp.resolve()}:{rtemp.resolve()}" in mounts
    assert f"{rtemp.resolve()}:{rtemp.resolve()}:ro" not in mounts
    targets = [m.split(":")[1] for m in mounts]
    assert len(targets) == len(set(targets)), f"duplicate mount targets: {mounts}"

    image_idx = run_args.index("ghcr.io/living-proof-labs/livingproof:17.0.15")
    tail = run_args[image_idx + 1 :]
    assert tail[9:] == [
        "--artifact",
        str(wheel.resolve()),
        "--artifact",
        "missing/other.whl",
        "--checksums",
        str(rtemp / "SHA256SUMS"),
    ]


def test_run_sh_forwards_install_json_output_through_installed_packages_env_on_host_path(tmp_path):
    payload = (
        json.dumps(
            {
                "installed": [
                    {
                        "name": "livingproof-verifier",
                        "version": "20.9.0",
                        "wheel": "livingproof_verifier-20.9.0-py3-none-any.whl",
                        "sha256": "a" * 64,
                    }
                ]
            }
        )
        + "\n"
    )
    bin_dir, _capture = _stub_livingproof_multi(tmp_path, install_stdout=payload)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(tmp_path / "results")
    env["INPUT_VERIFIER_VERSION"] = "20.9.0"

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    captured = json.loads((tmp_path / "livingproof-verifier-env.json").read_text(encoding="utf-8"))
    expected_path = str((tmp_path / "livingproof-installed-packages.json").resolve())
    assert captured["installed_packages_env"] == expected_path
    assert captured["installed_packages_contents"] == payload


def test_run_sh_clears_inherited_installed_packages_and_stale_file_when_no_install_runs(
    tmp_path,
):
    bin_dir, _capture = _stub_livingproof_multi(tmp_path)
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    stale_file = tmp_path / "livingproof-installed-packages.json"
    stale_file.write_text('{"installed": []}\n', encoding="utf-8")
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES"] = "/stale/installed.json"
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(tmp_path / "results")

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 0, completed.stderr
    captured = json.loads((tmp_path / "livingproof-verifier-env.json").read_text(encoding="utf-8"))
    assert captured["installed_packages_env"] == ""
    assert not stale_file.exists()


def test_run_sh_removes_installed_packages_file_and_skips_verifier_when_install_fails(tmp_path):
    bin_dir, capture = _stub_livingproof_multi(
        tmp_path, install_rc=2, install_stdout='{"partial": true}\n'
    )
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    stale_file = tmp_path / "livingproof-installed-packages.json"
    stale_file.write_text('{"installed": []}\n', encoding="utf-8")
    gout = tmp_path / "github-output.txt"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["GITHUB_OUTPUT"] = str(gout)
    env["INPUT_CONFIG"] = str(config)
    env["INPUT_OUTPUT"] = str(tmp_path / "results")
    env["INPUT_VERIFIER_VERSION"] = "20.9.0"

    completed = _run_action(tmp_path, env)
    assert completed.returncode == 2
    assert not stale_file.exists()
    assert not gout.exists()
    assert not (tmp_path / "livingproof-verifier-env.json").exists()
    assert _lp_calls(capture) == [["install", "--json", "livingproof-verifier=20.9.0"]]


def test_image_mode_clears_inherited_installed_packages_when_no_install_runs(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    rtemp = tmp_path / "runner-temp"
    rtemp.mkdir()
    stale_file = rtemp / "livingproof-installed-packages.json"
    stale_file.write_text('{"installed": []}\n', encoding="utf-8")
    bin_dir = _stub_docker(tmp_path)
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["RUNNER_TEMP"] = str(rtemp)
    env["LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES"] = "/stale/host.json"
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.2.0"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "out"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == 0, completed.stderr
    assert not stale_file.exists()
    run_args = _docker_calls(tmp_path)[-1]["args"]
    env_flags = [run_args[i + 1] for i, a in enumerate(run_args) if a == "-e"]
    assert "LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES=" in env_flags


def test_run_sh_does_not_parse_installed_packages_json():
    run_text = RUN_SH.read_text(encoding="utf-8")
    assert "jq" not in run_text
    assert "python" not in run_text
    assert "sha256sum" not in run_text


def test_readme_and_docs_describe_installed_packages_provenance():
    for path in (README, ROOT / "docs" / "index.md"):
        text = " ".join(path.read_text(encoding="utf-8").split())
        assert "livingproof install --json" in text, path
        assert "LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES" in text, path
        assert "provenance.installed_packages" in text, path


@pytest.mark.parametrize(
    ("install_rc", "verifier_rc", "expected_rc", "expected_calls"),
    [
        (0, 0, 0, 2),
        (2, 0, 2, 1),
        (0, 1, 1, 2),
    ],
    ids=["ok", "install-fails", "verifier-fails"],
)
def test_image_mode_inline_script_executes_install_verifier_cleanup_and_chown(
    tmp_path, install_rc, verifier_rc, expected_rc, expected_calls
):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "config.json").write_text("{}", encoding="utf-8")
    rtemp = tmp_path / "runner-temp"
    rtemp.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    inner_bin = tmp_path / "inner-bin"
    inner_bin.mkdir()

    payload = json.dumps(
        {
            "installed": [
                {
                    "name": "livingproof-verifier",
                    "version": "20.9.0",
                    "wheel": "livingproof_verifier-20.9.0-py3-none-any.whl",
                    "sha256": "b" * 64,
                }
            ]
        }
    )
    lp_calls = tmp_path / "inner-lp-calls.jsonl"
    chown_calls = tmp_path / "inner-chown-calls.jsonl"
    seen_env = tmp_path / "inner-seen-env.json"

    (inner_bin / "livingproof").write_text(
        f"""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
calls_path = Path({str(lp_calls)!r})
calls = [json.loads(l) for l in calls_path.read_text().splitlines() if l] if calls_path.exists() else []
args = sys.argv[1:]
calls.append(args)
calls_path.write_text("\\n".join(json.dumps(c) for c in calls) + "\\n")
if args[:1] == ["install"]:
    print({payload!r})
    sys.stdout.flush()
    sys.exit({install_rc!r})
installed_path = os.environ.get("LIVINGPROOF_VERIFIER_INSTALLED_PACKAGES", "")
Path({str(seen_env)!r}).write_text(json.dumps({{
    "env": installed_path,
    "contents": Path(installed_path).read_text() if installed_path and Path(installed_path).is_file() else None,
}}))
out_dir = Path(args[args.index("--output") + 1])
out_dir.mkdir(parents=True, exist_ok=True)
with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as handle:
    handle.write("run_json=/tmp/r.json\\nrun_id=1\\nverdict=PASS\\n")
sys.exit({verifier_rc!r})
""",
        encoding="utf-8",
    )
    (inner_bin / "livingproof").chmod(0o755)
    (inner_bin / "chown").write_text(
        f"""#!/usr/bin/env python3
import json, sys
from pathlib import Path
p = Path({str(chown_calls)!r})
calls = [json.loads(l) for l in p.read_text().splitlines() if l] if p.exists() else []
calls.append(sys.argv[1:])
p.write_text("\\n".join(json.dumps(c) for c in calls) + "\\n")
""",
        encoding="utf-8",
    )
    (inner_bin / "chown").chmod(0o755)

    (bin_dir / "docker").write_text(
        f"""#!/usr/bin/env python3
import os, subprocess, sys
args = sys.argv[1:]
if args[:2] == ["image", "inspect"]:
    sys.exit(0)
if args[:1] == ["run"]:
    env = {{"PATH": f"{inner_bin!s}:{{os.environ.get('PATH', '')}}"}}
    i = 1
    while i < len(args):
        if args[i] == "-e" and i + 1 < len(args):
            k, _, v = args[i + 1].partition("=")
            env[k] = v
            i += 2
        elif args[i] in ("--entrypoint", "--user", "-v", "-w"):
            i += 2
        elif args[i] == "-c":
            completed = subprocess.run(["bash", "-c", *args[i + 1 :]], env=env)
            sys.exit(completed.returncode)
        else:
            i += 1
sys.exit(2)
""",
        encoding="utf-8",
    )
    (bin_dir / "docker").chmod(0o755)

    gout = tmp_path / "github-output.txt"
    env = _base_env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["RUNNER_TEMP"] = str(rtemp)
    env["GITHUB_OUTPUT"] = str(gout)
    env["INPUT_IMAGE"] = "ghcr.io/living-proof-labs/livingproof:17.2.1"
    env["INPUT_VERIFIER_VERSION"] = "20.10.0"
    env["INPUT_CONFIG"] = "config.json"
    env["INPUT_OUTPUT"] = "results"

    completed = subprocess.run(
        ["bash", str(RUN_SH)], check=False, capture_output=True, text=True, env=env, cwd=ws
    )
    assert completed.returncode == expected_rc, completed.stderr
    calls = [json.loads(line) for line in lp_calls.read_text(encoding="utf-8").splitlines() if line]
    assert len(calls) == expected_calls
    assert calls[0] == ["install", "--json", "livingproof-verifier=20.10.0"]
    installed_json = rtemp.resolve() / "livingproof-installed-packages.json"
    if install_rc != 0:
        assert not installed_json.exists()
        assert not seen_env.exists()
        assert not chown_calls.exists()
        assert not gout.exists()
    else:
        assert installed_json.is_file()
        seen = json.loads(seen_env.read_text(encoding="utf-8"))
        assert seen["env"] == str(installed_json)
        assert seen["contents"] == payload + "\n"
        chowns = [
            json.loads(line)
            for line in chown_calls.read_text(encoding="utf-8").splitlines()
            if line
        ]
        chowned_targets = {entry[-1] for entry in chowns}
        assert str(installed_json) in chowned_targets
        assert str((ws / "results").resolve()) in chowned_targets
        assert str(gout.resolve()) in chowned_targets
        assert _outputs(gout) == {"run_json": "/tmp/r.json", "run_id": "1", "verdict": "PASS"}
