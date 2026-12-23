"""Local fresh-clone & minimal-deps verification script (F2 + F3).

Exports tracked files via `git ls-files` into a temporary directory outside the
repository, optionally runs with a minimal-deps Python interpreter, verifies:
  1. Upstream pytest passes on the fresh clone.
  2. Scaffold pytest passes (skipping optional gmsh/ezdxf/reportlab tests if absent).
  3. README bootstrap command succeeds cleanly.
  4. Bootstrapped project's pytest passes.
Deletes the temporary directory on exit.
"""

from __future__ import annotations

import sys

if sys.version_info < (3, 11):
    sys.stderr.write(
        f"Error: Python 3.11+ is required (running {sys.version.split()[0]} via {sys.executable}).\n"
        "Activate your virtual environment first (e.g. `source .venv/bin/activate`).\n"
    )
    raise SystemExit(1)

import argparse
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

REQUIRED_REAL_DATA_TESTS = (
    "test_recoma35e_demag_csv_recoil_drop",
    "test_dowtherm_fluid_props_csv_cold_soak_and_htc",
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run(cmd: list[str], cwd: Path, label: str) -> None:
    print(f"\n=== {label} ===")
    print(f"$ {' '.join(cmd)}  (cwd={cwd})")
    proc = subprocess.run(cmd, cwd=cwd, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{label} failed with exit code {proc.returncode}")


def _export_tracked_tree(dest: Path, repo_root: Path = REPO_ROOT) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=repo_root)
    for rel_bytes in raw.split(b"\x00"):
        if not rel_bytes:
            continue
        rel = rel_bytes.decode("utf-8")
        src = repo_root / rel
        if not src.is_file():
            continue
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify fresh-clone bootstrap and pytest outside the repo.")
    parser.add_argument(
        "--python",
        type=str,
        default=sys.executable,
        help="Python executable to run pytest/bootstrap with (defaults to current interpreter).",
    )
    args = parser.parse_args(argv)
    py = args.python

    tmp_dir = Path(tempfile.mkdtemp(prefix="em_fresh_clone_"))
    try:
        repo_copy = tmp_dir / "repo"
        _export_tracked_tree(repo_copy)
        _run(["git", "init", "-q", "-b", "main"], repo_copy, "Init fresh-clone git repo")
        _run(["git", "add", "-A"], repo_copy, "Stage tracked files")
        _run(
            ["git", "-c", "user.name=FreshCheck", "-c", "user.email=check@local", "commit", "-qm", "fresh-clone"],
            repo_copy,
            "Commit fresh-clone snapshot",
        )

        _run([py, "-m", "pytest", "-rs", "-q"], repo_copy, "Upstream pytest (fresh clone)")
        _run([py, "-m", "pytest", "-rs", "-q"], repo_copy / "templates" / "project_scaffold", "Scaffold pytest (fresh clone)")

        ds_target = tmp_dir / "my-radial-pmsm"
        _run(
            [
                py,
                "scripts/init_project.py",
                "--target",
                str(ds_target),
                "--project-name",
                "My_Radial_PMSM",
                "--init-git",
            ],
            repo_copy,
            "README Day-1 bootstrap command (fresh clone)",
        )
        _run(
            [
                py,
                "scripts/init_project.py",
                "--target",
                str(ds_target),
                "--update-materials",
                "--materials",
                "vac_vacodur_49",
                "arnold_recoma_35e",
                "toray_t1000g",
                "dow_dowtherm_sr1_50pct",
            ],
            repo_copy,
            "README Gate 2 --update-materials command (fresh clone)",
        )
        junit_path = tmp_dir / "downstream_junit.xml"
        _run(
            [py, "-m", "pytest", "-rA", f"--junitxml={junit_path}"],
            ds_target,
            "Bootstrapped downstream pytest",
        )
        _verify_real_data_tests_passed(junit_path)
        print("\nFRESH-CLONE CHECK PASSED.")
        return 0
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _verify_real_data_tests_passed(junit_path: Path) -> None:
    """N8c: Assert real-data tests executed and PASSED (not skipped) in the bootstrapped project."""
    root = ET.parse(junit_path).getroot()
    outcomes: dict[str, str] = {}
    for tc in root.iter("testcase"):
        name = tc.attrib.get("name", "")
        if tc.find("skipped") is not None:
            outcomes[name] = "SKIPPED"
        elif tc.find("failure") is not None or tc.find("error") is not None:
            outcomes[name] = "FAILED"
        else:
            outcomes[name] = "PASSED"
    for req_test in REQUIRED_REAL_DATA_TESTS:
        status = outcomes.get(req_test, "MISSING")
        if status != "PASSED":
            raise RuntimeError(
                f"Required real-data test {req_test!r} did not pass in bootstrapped project (status={status})"
            )
    print(f"Verified required real-data tests PASSED: {', '.join(REQUIRED_REAL_DATA_TESTS)}")


if __name__ == "__main__":
    raise SystemExit(main())
