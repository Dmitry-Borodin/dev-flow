#!/usr/bin/env python3
"""Scan Git history and lint GitHub workflows on Linux x86-64."""

import hashlib
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RELEASES = "https://github.com"
TOOLS = (
    (
        "gitleaks",
        "gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz",
        "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb",
        [
            "git", "--no-banner", "--redact",
            "--log-opts=--all HEAD --diff-merges=first-parent", ".",
        ],
    ),
    (
        "actionlint",
        "rhysd/actionlint/releases/download/v1.7.12/actionlint_1.7.12_linux_amd64.tar.gz",
        "8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8",
        [],
    ),
    (
        "zizmor",
        "zizmorcore/zizmor/releases/download/v1.31.1/zizmor-x86_64-unknown-linux-gnu.tar.gz",
        "d185f726bdaf92df78273217dfdd24ebcd6b0ef48cf3ce776ff5762b6e138c99",
        ["--offline", "--strict-collection", "--no-progress", ".github"],
    ),
)


def main():
    shallow = subprocess.check_output(
        ["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT, text=True
    )
    if shallow.strip() == "true":
        raise SystemExit("Full Git history is required for the secret scan")

    failed = False
    with tempfile.TemporaryDirectory() as work:
        archive = Path(work) / "tool.tar.gz"
        for name, release, checksum, args in TOOLS:
            subprocess.run(
                [
                    "curl", "--fail", "--silent", "--show-error", "--location",
                    "--proto", "=https", "--retry", "3", "--output", archive,
                    f"{RELEASES}/{release}",
                ],
                check=True,
            )
            with archive.open("rb") as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != checksum:
                    raise SystemExit(f"SHA-256 mismatch for {name}")

            subprocess.run(["tar", "-xzf", archive, "-C", work, name], check=True)
            result = subprocess.run([Path(work) / name, *args], cwd=ROOT)
            print(f"{name}: exit {result.returncode}", flush=True)
            failed |= result.returncode != 0
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
