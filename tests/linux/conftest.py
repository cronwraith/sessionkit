"""Fixtures for the Linux port's tests (the `linux/` folder).

The port patches the family packages, whose source is not in this repo: it
lives in their PyPI sdists. `patched` unpacks and patches each one with
`linux/build-patched.sh --unpack-only`, once per run, and hands back the
trees. The sdists are kept in the port's own cache, so only the first run
fetches them; a run with no network and an empty cache skips those tests.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LINUX = ROOT / "linux"

linux_only = pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="what this checks only exists on Linux"
)


def need(*tools: str) -> None:
    """Skip the calling test unless every one of TOOLS is on PATH."""
    missing = [t for t in tools if shutil.which(t) is None]
    if missing:
        pytest.skip(f"not on PATH: {', '.join(missing)}")


@pytest.fixture(scope="session")
def patched(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """name -> the package's source tree with the Linux patches applied."""
    need("bash", "patch", "tar", "curl")
    work = tmp_path_factory.mktemp("patched")
    run = subprocess.run(
        ["bash", str(LINUX / "build-patched.sh"), "--unpack-only", "--work", str(work)],
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    if run.returncode != 0:
        if "could not fetch" in run.stderr:
            pytest.skip("the family sdists could not be fetched (no network, and none cached)")
        pytest.fail(f"build-patched.sh --unpack-only failed:\n{run.stderr}")
    trees = [Path(line) for line in run.stdout.splitlines() if line.strip()]
    return {tree.name.rsplit("-", 1)[0]: tree for tree in trees}


def run_python(tree: Path, code: str, *args: str, env: dict[str, str] | None = None,
               timeout: float = 60) -> subprocess.CompletedProcess:
    """Run CODE with TREE's `src` first on the import path, so the patched
    modules are the ones imported; their dependencies come from this venv."""
    full = {**os.environ, **(env or {})}
    full["PYTHONPATH"] = os.pathsep.join(
        [str(tree / "src"), *filter(None, [os.environ.get("PYTHONPATH")])]
    )
    return subprocess.run(
        [sys.executable, "-c", code, *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=full,
        check=False,
    )
