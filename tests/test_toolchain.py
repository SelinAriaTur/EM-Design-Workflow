"""Tests for the macOS ARM64 toolchain diagnostic CLI and project scaffold FEA extras."""

import platform
import subprocess
import sys
import tomllib
from pathlib import Path

from scripts.check_toolchain import check_python_package, main as check_toolchain_main

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_check_toolchain_cli_passes() -> None:
    res = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "check_toolchain.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr + res.stdout
    assert "Toolchain check PASSED." in res.stdout
    assert platform.machine() in res.stdout


def test_core_python_stack_installed() -> None:
    for mod, dist in [("pydantic", "pydantic"), ("numpy", "numpy"), ("scipy", "scipy"), ("yaml", "PyYAML")]:
        assert check_python_package(mod, dist) is not None


def test_tier1_fea_ready_when_installed() -> None:
    # Verify our configured workstation satisfies --require-fea cleanly with native arm64 tools
    if check_python_package("gmsh", "gmsh") and check_python_package("meshio", "meshio"):
        assert check_toolchain_main(["--require-fea"]) == 0


def test_scaffold_pyproject_declares_fea_extras() -> None:
    pyproject_path = REPO_ROOT / "templates" / "project_scaffold" / "pyproject.toml"
    data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    extras = data["project"]["optional-dependencies"]
    fea_joined = " ".join(extras["fea"])
    assert "gmsh" in fea_joined
    assert "meshio" in fea_joined
    cad_joined = " ".join(extras["cad"])
    assert "gmsh" in cad_joined
    assert "ezdxf" in cad_joined
    report_joined = " ".join(extras["report"])
    assert "reportlab" in report_joined
