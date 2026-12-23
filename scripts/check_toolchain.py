"""Check native macOS Apple Silicon (ARM64) Python and open-source FEA toolchain readiness."""

from __future__ import annotations

import sys

if sys.version_info < (3, 11):
    sys.stderr.write(
        f"Error: Python 3.11+ is required (running {sys.version.split()[0]} via {sys.executable}).\n"
        "Activate your virtual environment first (e.g. `source .venv/bin/activate`).\n"
    )
    raise SystemExit(1)

import argparse
import importlib
import importlib.metadata
import platform
import shutil
import subprocess
from dataclasses import dataclass

CORE_PYTHON_PACKAGES = [
    ("pydantic", "pydantic"),
    ("numpy", "numpy"),
    ("scipy", "scipy"),
    ("yaml", "PyYAML"),
    ("matplotlib", "matplotlib"),
    ("pytest", "pytest"),
]

OPTIONAL_FEA_PACKAGES = [
    ("gmsh", "gmsh"),
    ("meshio", "meshio"),
]


@dataclass
class BinaryStatus:
    name: str
    path: str | None
    arch: str | None
    version: str | None


def inspect_binary(cmd: str, version_args: list[str]) -> BinaryStatus:
    """Locate an executable on PATH, check its Mach-O architecture, and read its version."""
    path = shutil.which(cmd)
    if not path:
        return BinaryStatus(name=cmd, path=None, arch=None, version=None)

    arch_out = subprocess.run(["file", path], capture_output=True, text=True).stdout.strip()
    arch = "arm64" if "arm64" in arch_out else ("x86_64" if "x86_64" in arch_out else arch_out)

    ver_res = subprocess.run([path, *version_args], capture_output=True, text=True)
    ver_line = (ver_res.stdout or ver_res.stderr or "").strip().splitlines()
    version = ver_line[0].strip() if ver_line else "unknown"
    return BinaryStatus(name=cmd, path=path, arch=arch, version=version)


def check_python_package(import_name: str, dist_name: str) -> str | None:
    """Return installed distribution version string if importable, else None."""
    try:
        importlib.import_module(import_name)
        return importlib.metadata.version(dist_name)
    except Exception:
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect macOS ARM64 EM design toolchain.")
    parser.add_argument(
        "--require-fea",
        action="store_true",
        help="Exit non-zero if Tier-1 FEA tools (gmsh, meshio, getdp) are missing.",
    )
    args = parser.parse_args(argv)

    os_name = platform.system()
    machine = platform.machine()
    py_ver = platform.python_version()
    print(f"Platform: {os_name} {platform.release()} ({machine}) | Python {py_ver}")

    missing_core: list[str] = []
    print("\nCore Python Stack:")
    for mod_name, dist_name in CORE_PYTHON_PACKAGES:
        ver = check_python_package(mod_name, dist_name)
        if ver:
            print(f"  [OK]   {dist_name:14s} {ver}")
        else:
            print(f"  [MISS] {dist_name:14s}")
            missing_core.append(dist_name)

    missing_fea: list[str] = []
    print("\nTier-1 2D FEA Python Packages (optional in repo, recommended for downstream FEA):")
    for mod_name, dist_name in OPTIONAL_FEA_PACKAGES:
        ver = check_python_package(mod_name, dist_name)
        if ver:
            print(f"  [OK]   {dist_name:14s} {ver}")
        else:
            print(f"  [INFO] {dist_name:14s} not installed (install: python3 -m pip install gmsh meshio)")
            missing_fea.append(dist_name)

    print("\nNative Solver Binaries:")
    getdp_status = inspect_binary("getdp", ["--version"])
    if getdp_status.path:
        print(f"  [OK]   getdp          {getdp_status.version} ({getdp_status.arch}) @ {getdp_status.path}")
    else:
        print(
            "  [INFO] getdp          not installed "
            "(install MacOSARM binary from https://getdp.info/bin/macOS/getdp-git-MacOSARMc.tgz)"
        )
        missing_fea.append("getdp")

    elmer_status = inspect_binary("ElmerSolver", ["--version"])
    if elmer_status.path:
        print(f"  [OK]   ElmerSolver    {elmer_status.version} ({elmer_status.arch}) @ {elmer_status.path}")
    else:
        print("  [INFO] ElmerSolver    not installed (Tier-2/3 3D solver; headless source build or container)")

    pymoo_ver = check_python_package("pymoo", "pymoo")
    print("\nTier-2 Optimization Package (informational):")
    if pymoo_ver:
        print(f"  [OK]   {'pymoo':14s} {pymoo_ver}")
    else:
        print("  [INFO] pymoo          not installed (install for Stage 7 NSGA-II Pareto: python3 -m pip install pymoo)")

    print("\nTier-2 CAD & Report Export Packages (informational):")
    ezdxf_ver = check_python_package("ezdxf", "ezdxf")
    if ezdxf_ver:
        print(f"  [OK]   {'ezdxf':14s} {ezdxf_ver} (R2010 DXF)")
    else:
        print("  [INFO] ezdxf          not installed (built-in pure-Python DXF R12 AC1009 fallback active)")
    reportlab_ver = check_python_package("reportlab", "reportlab")
    if reportlab_ver:
        print(f"  [OK]   {'reportlab':14s} {reportlab_ver} (PDF design report)")
    else:
        print("  [INFO] reportlab      not installed (Markdown + JSON + CSV deliverables remain active)")

    if missing_core or (sys.version_info < (3, 11)):
        print("\nReady for Stages 1–3: no / Stages 4–7 FEA: no")
        print("Toolchain check FAILED: core Python >=3.11 requirements missing.", file=sys.stderr)
        return 1

    if missing_fea:
        fea_hint = "pip install -e '.[all]'"
        if "getdp" in missing_fea:
            fea_hint += " and install getdp"
        print(f"\nReady for Stages 1–3: yes / Stages 4–7 FEA: no – run {fea_hint}")
        if args.require_fea:
            print(
                f"Toolchain check FAILED (--require-fea): missing {', '.join(missing_fea)}.",
                file=sys.stderr,
            )
            return 1
        return 0

    print("\nReady for Stages 1–3: yes / Stages 4–7 FEA: yes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
