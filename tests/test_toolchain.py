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
    assert "Ready for Stages 1–3: yes" in res.stdout
    assert platform.machine() in res.stdout


def test_check_toolchain_reports_missing_fea_readiness(monkeypatch, capsys) -> None:
    import scripts.check_toolchain as ct

    orig_check = ct.check_python_package

    def _fake_pkg(mod: str, dist: str) -> str | None:
        if mod in ("gmsh", "meshio"):
            return None
        return orig_check(mod, dist)

    monkeypatch.setattr(ct, "check_python_package", _fake_pkg)
    monkeypatch.setattr(ct, "inspect_binary", lambda cmd, _args: ct.BinaryStatus(cmd, None, None, None))

    rc = ct.main([])
    out = capsys.readouterr().out
    assert rc == 0
    assert "Ready for Stages 1–3: yes / Stages 4–7 FEA: no – run pip install -e '.[all]'" in out

    rc_req = ct.main(["--require-fea"])
    captured = capsys.readouterr()
    assert rc_req == 1
    assert "Ready for Stages 1–3: yes / Stages 4–7 FEA: no – run pip install -e '.[all]'" in captured.out
    assert "Toolchain check FAILED (--require-fea)" in captured.err


def test_all_cli_scripts_have_python_311_guard() -> None:
    """N3: Every CLI script must guard Python 3.11+ before importing third-party packages like yaml."""
    script_files = list((REPO_ROOT / "scripts").glob("*.py")) + list(
        (REPO_ROOT / "templates" / "project_scaffold" / "scripts").glob("*.py")
    )
    assert script_files
    for script in script_files:
        text = script.read_text(encoding="utf-8")
        guard_idx = text.find("sys.version_info < (3, 11)")
        assert guard_idx != -1, f"Missing Python 3.11+ guard in {script}"
        assert ".venv" in text[guard_idx : guard_idx + 350], f"Missing .venv hint in guard of {script}"
        yaml_idx = text.find("import yaml")
        if yaml_idx != -1:
            assert guard_idx < yaml_idx, f"Python 3.11+ guard appears after `import yaml` in {script}"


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
    deps_joined = " ".join(data["project"]["dependencies"])
    assert "certifi" in deps_joined
