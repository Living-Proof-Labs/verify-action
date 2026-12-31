# SPDX-License-Identifier: Apache-2.0
"""Fail if the repository manual, its PR and merge-queue build, or its deploy is removed."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github/workflows"
CONFIG = json.loads((ROOT / "tools/manual/manual.json").read_text())


def _block(text: str, header: str, indent: str) -> str:
    """Return the YAML block that starts at ``indent + header`` up to the next sibling."""
    match = re.search(rf"^{indent}{re.escape(header)}\s*$", text, re.MULTILINE)
    assert match, f"missing {header!r}"
    rest = text[match.end() :]
    end = re.search(rf"^{indent}\S", rest, re.MULTILINE)
    return rest[: end.start()] if end else rest


def _job(path: Path, name: str) -> str:
    return _block(_block(path.read_text(), "jobs:", ""), f"{name}:", "  ")


def test_repository_manual_files_are_present() -> None:
    for rel in (
        "LICENSE",
        "docs/index.md",
        "docs/contribute.md",
        "tools/manual/build.py",
        "tools/manual/manual.json",
        "tools/manual/mkdocs.yml",
        "tools/manual/requirements.lock",
        "tools/manual/tests/test_manual.py",
        ".github/workflows/manual.yml",
    ):
        assert (ROOT / rel).is_file(), f"missing manual file: {rel}"
    gitignore = (ROOT / ".gitignore").read_text().splitlines()
    assert "__pycache__/" in gitignore, ".gitignore must ignore __pycache__/"


def test_manual_config_names_site_and_related_manuals() -> None:
    mkdocs = (ROOT / "tools/manual/mkdocs.yml").read_text()
    site_url = f"https://docs.livingprooflabs.com/{CONFIG['repository']}/"
    assert re.search(rf"^site_url: {re.escape(site_url)}$", mkdocs, re.MULTILINE), "wrong site_url"
    assert re.search(rf"^site_name: {re.escape(CONFIG['title'])}$", mkdocs, re.MULTILINE)
    assert CONFIG["kind"] in {"cli", "action"}
    assert len(CONFIG["related"]) >= 3, "manual.json must list the related manuals"
    for item in CONFIG["related"]:
        assert item["url"].startswith("https://docs.livingprooflabs.com/"), item


def test_manual_builds_in_verify_on_pull_requests_and_the_merge_queue() -> None:
    verify = (WORKFLOWS / "verify.yml").read_text()
    triggers = _block(verify, "on:", "")
    assert re.search(r"^  pull_request:", triggers, re.MULTILINE), (
        "verify.yml must run on pull_request"
    )
    assert re.search(r"^  merge_group:", triggers, re.MULTILINE), (
        "verify.yml must run on merge_group"
    )
    job = _job(WORKFLOWS / "verify.yml", "manual")
    assert "uses: ./.github/workflows/manual.yml" in job, "verify.yml must call manual.yml"
    gate = _job(WORKFLOWS / "verify.yml", "verification-gate")
    needs = re.search(r"^    needs: \[([^\]]*)\]", gate, re.MULTILINE)
    assert needs and "manual" in [n.strip() for n in needs[1].split(",")], "gate must need manual"
    required = re.search(r"^\s+required-jobs: (.*)$", gate, re.MULTILINE)
    assert required and "manual" in [n.strip() for n in required[1].split(",")], (
        "gate must require the manual job"
    )
    manual = (WORKFLOWS / "manual.yml").read_text()
    assert re.search(r"^  workflow_call:", _block(manual, "on:", ""), re.MULTILINE)
    steps = _job(WORKFLOWS / "manual.yml", "manual")
    shared = "Living-Proof-Labs/living-proof-labs.github.io/.github/actions/build-manual@"
    assert shared in steps, "manual.yml must use shared build-manual action"


def test_release_builds_the_manual_after_release_and_deploys_it() -> None:
    release = WORKFLOWS / "release.yml"
    build = re.search(r"^    needs: \[?([^\]\n]*)\]?$", _job(release, "build-manual"), re.MULTILINE)
    assert build and "release" in [n.strip() for n in build[1].split(",")], (
        "build-manual must need release"
    )
    deploy = re.search(r"^    needs: \[?([^\]\n]*)\]?$", _job(release, "deploy-docs"), re.MULTILINE)
    assert deploy and "build-manual" in [n.strip() for n in deploy[1].split(",")], (
        "deploy-docs must need build-manual"
    )


def _manual_publisher_pin(text: str, action: str) -> tuple[str, str]:
    origin = "Living-Proof-Labs/living-proof-labs.github.io/.github/actions/"
    pins = re.findall(
        rf"^[ \t]*(?:-[ \t]+)?uses:[ \t]+{re.escape(origin + action)}"
        r"@([0-9a-f]{40})[ \t]+#[ \t]+(v\d+\.\d+\.\d+)[ \t]*$",
        text,
        re.MULTILINE,
    )
    assert len(pins) == 1, f"expected a full shared publisher pin for {action}"
    return pins[0]


def test_manual_and_pr_preview_workflows_share_one_immutable_publisher_pin() -> None:
    manual_text = (WORKFLOWS / "manual.yml").read_text()
    pin = _manual_publisher_pin(manual_text, "build-manual")
    release_text = (WORKFLOWS / "release.yml").read_text()
    assert _manual_publisher_pin(release_text, "build-manual") == pin
    assert _manual_publisher_pin(release_text, "publish-pr-previews") == pin
    assert _manual_publisher_pin(release_text, "deploy-pages") == pin
    assert "artifact-name: github-pages-${{ github.run_attempt }}" in release_text
    assert "artifact_name: github-pages-${{ github.run_attempt }}" in release_text
    assert "upload-pages-artifact@" not in release_text
    assert not re.search(r"uses:\s+actions/deploy-pages@", release_text)
    assert "steps.assemble.outputs.published == 'true'" in release_text

    previews_text = (WORKFLOWS / "manual-previews.yml").read_text()
    assert _manual_publisher_pin(previews_text, "resolve-latest-release") == pin
    assert _manual_publisher_pin(previews_text, "build-manual") == pin
    assert _manual_publisher_pin(previews_text, "publish-pr-previews") == pin
    assert _manual_publisher_pin(previews_text, "deploy-pages") == pin
    assert "artifact-name: github-pages-${{ github.run_attempt }}" in previews_text
    assert "artifact_name: github-pages-${{ github.run_attempt }}" in previews_text
    assert "main-dir: artifacts/manual/html" in previews_text
    assert "release-workflow:" not in previews_text
    assert "upload-pages-artifact@" not in previews_text
    assert not re.search(r"uses:\s+actions/deploy-pages@", previews_text)
    assert "steps.assemble.outputs.published == 'true'" in previews_text


@pytest.mark.parametrize(
    ("id_payload", "name_payload", "expect_success"),
    [
        (b"release tar", b"release tar", True),
        (None, b"release tar", False),
        (b"release tar", None, False),
        (b"wrong tar", b"release tar", False),
        (b"release tar", b"wrong tar", False),
        (b"wrong tar", b"wrong tar", False),
    ],
)
def test_release_readback_checks_both_flat_downloads(
    tmp_path: Path, id_payload: bytes | None, name_payload: bytes | None, expect_success: bool
) -> None:
    deploy = _job(WORKFLOWS / "release.yml", "deploy-docs")
    # Execute the actual release guard, not a duplicate of its digest logic.
    guard = re.search(
        r"^      - name: Require matching ID and name readback of the exact tar\n"
        r".*?^        run: \|\n(.*?)(?=^      - name:)",
        deploy,
        re.MULTILINE | re.DOTALL,
    )
    assert guard, "missing exact tar readback guard"
    script = textwrap.dedent(guard[1])
    id_dir = tmp_path / "pages-id-first"
    name_dir = tmp_path / "pages-name-first"
    for directory, payload in ((id_dir, id_payload), (name_dir, name_payload)):
        directory.mkdir()
        if payload is not None:
            (directory / "artifact.tar").write_bytes(payload)
    result = subprocess.run(
        ["bash", "-c", script],
        env={
            **os.environ,
            "EXPECTED_TAR": hashlib.sha256(b"release tar").hexdigest(),
            "EXPECTED_NAME": "github-pages-v2.0.23-test",
            "ID_READBACK": str(id_dir),
            "NAME_READBACK": str(name_dir),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert (result.returncode == 0) == expect_success, result.stderr
